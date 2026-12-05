"""Small layout-aware multilabel student; selection uses generated validation only."""
import os,json,time,hashlib,random
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false')
import numpy as np
import torch
from transformers import AutoModel,AutoTokenizer
from protocol import validate_spans
root=Path(__file__).resolve().parent
out=root/'student/layoutlm';out.mkdir(parents=True,exist_ok=True)
bundle=json.loads((root/'bundle.json').read_text());data=json.loads((root/'student_dataset.json').read_text())
entry=json.loads((root/'layoutlm_model.json').read_text());labels=list(bundle['labels']);n=len(labels)
random.seed(42);np.random.seed(42);torch.manual_seed(42)
torch.set_num_threads(4)
tok=AutoTokenizer.from_pretrained(entry['snapshot_path'],local_files_only=True,use_fast=True)
def save(path,x):
 path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(x,ensure_ascii=False,indent=2))
def encode(doc,target=None):
 rows=[]
 for page in doc['prepared']['pages']:
  words=page['words'];pn=page['page_num'];y=np.zeros((len(words),n*2),dtype='float32')
  for a in (target or {}).get('annotations',[]):
   p,i=map(int,a['first_word_id'][1:].split('w'));q,j=map(int,a['last_word_id'][1:].split('w'))
   if p==pn:
    k=labels.index(a['label']);y[i:j+1,k]=1;y[i,n+k]=1
  enc=tok([w['text'] for w in words],is_split_into_words=True,max_length=512,truncation=True,stride=96,return_overflowing_tokens=True,padding='max_length')
  covered=set()
  for z,ids in enumerate(enc['input_ids']):
   wi=enc.word_ids(z);first=[v is not None and (i==0 or wi[i-1]!=v) for i,v in enumerate(wi)]
   covered.update(v for v in wi if v is not None)
   boxes=[[max(0,min(1000,round(v*1000))) for v in words[w]['bbox']] if w is not None else [0]*4 for w in wi]
   rows.append({'input_ids':torch.tensor(ids),'attention_mask':torch.tensor(enc['attention_mask'][z]),'bbox':torch.tensor(boxes),'targets':torch.tensor(np.array([y[w] if w is not None else np.zeros(n*2) for w in wi]),dtype=torch.float32),'mask':torch.tensor(first),'wi':wi,'page':pn})
  if covered!=set(range(len(words))):raise ValueError('Uncovered source words')
 return rows
train=[r for x in data['train'] for r in encode(x['document'],x['target'])]
val=[(x,encode(x['document'])) for x in data['validation']]
class Student(torch.nn.Module):
 def __init__(self):
  super().__init__();self.encoder=AutoModel.from_pretrained(entry['snapshot_path'],local_files_only=True);self.head=torch.nn.Linear(self.encoder.config.hidden_size,n*2)
 def forward(self,b):return self.head(self.encoder(**{k:b[k] for k in ['input_ids','attention_mask','bbox']}).last_hidden_state)
model=Student().cuda()
opt=torch.optim.AdamW([{'params':model.encoder.parameters(),'lr':2e-5},{'params':model.head.parameters(),'lr':1e-3}],weight_decay=.01)
pos=sum((r['targets'][r['mask']].sum(0) for r in train));total=sum(int(r['mask'].sum()) for r in train)
weight=torch.sqrt((total-pos)/(pos+1)).clamp(1,10).cuda()
def probabilities(rows,doc):
 scores={p['page_num']:np.zeros((len(p['words']),n*2)) for p in doc['prepared']['pages']};counts={p:np.zeros(len(v)) for p,v in scores.items()}
 model.eval()
 with torch.no_grad():
  for r in rows:
   b={k:r[k].unsqueeze(0).cuda() for k in ['input_ids','attention_mask','bbox']}
   pred=model(b).sigmoid()[0].cpu().numpy()
   for i,w in enumerate(r['wi']):
    if r['mask'][i]:scores[r['page']][w]+=pred[i];counts[r['page']][w]+=1
 return {p:v/np.maximum(counts[p][:,None],1) for p,v in scores.items()}
def spans(doc,scores,threshold):
 anns=[]
 for p in doc['prepared']['pages']:
  pn=p['page_num'];words=p['words'];s=scores[pn]
  for k,label in enumerate(labels):
   start=None
   for i in range(len(words)+1):
    active=i<len(words) and s[i,k]>=threshold
    split=active and start is not None and (s[i,n+k]>=.5 or words[i]['block']!=words[i-1]['block'])
    if start is not None and (not active or split):
     anns.append({'label':label,'first_word_id':f'p{pn}w{start}','last_word_id':f'p{pn}w{i-1}'});start=None
    if active and start is None:start=i
 return {'annotations':anns}
def agreement(pred,target,doc):
 def memberships(a):
  result=set()
  for r in a['annotations']:
   p,i=map(int,r['first_word_id'][1:].split('w'));_,j=map(int,r['last_word_id'][1:].split('w'))
   result.update((p,w,r['label']) for w in range(i,j+1))
  return result
 a,b=memberships(pred),memberships(target);return len(a&b),len(a),len(b)
best=-1;history=[];beg=time.monotonic()
for epoch in range(1,11):
 model.train();random.shuffle(train);losses=[]
 for r in train:
  b={k:r[k].unsqueeze(0).cuda() for k in ['input_ids','attention_mask','bbox']};target=r['targets'].cuda();mask=r['mask'].cuda()
  opt.zero_grad();logits=model(b)[0];loss=torch.nn.functional.binary_cross_entropy_with_logits(logits[mask],target[mask],pos_weight=weight)
  if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
  loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1);opt.step();losses.append(loss.item())
 probs=[probabilities(rows,x['document']) for x,rows in val]
 candidates=[]
 for t in [.3,.4,.5,.6,.7]:
  counts=np.sum([agreement(spans(x['document'],s,t),x['target'],x['document']) for (x,_),s in zip(val,probs)],axis=0);f=2*counts[0]/max(1,counts[1]+counts[2]);candidates.append((float(f),t))
 f,t=max(candidates);row={'epoch':epoch,'loss':float(np.mean(losses)),'generated_validation_word_id_f1':f,'threshold':t};history.append(row);print(json.dumps(row),flush=True)
 if f>best:
  best=f;chosen=dict(row);torch.save(model.state_dict(),out/'checkpoint.pt')
model.load_state_dict(torch.load(out/'checkpoint.pt',weights_only=True));model.eval()
# Verify a fresh model reload produces identical logits on a fixed source window.
r=train[0];b={k:r[k].unsqueeze(0).cuda() for k in ['input_ids','attention_mask','bbox']}
with torch.no_grad():expected=model(b).cpu()
fresh=Student().cuda();fresh.load_state_dict(torch.load(out/'checkpoint.pt',weights_only=True));fresh.eval()
with torch.no_grad():actual=fresh(b).cpu()
if not torch.equal(expected,actual):raise ValueError('Reload logits differ')
del fresh
for split,docs in [('benchmark',bundle['benchmark']),('silver_validation',[x['document'] for x in data['validation']])]:
 for doc in docs:
  started=time.monotonic();a=spans(doc,probabilities(encode(doc),doc),chosen['threshold']);_,converted=validate_spans(json.dumps(a),doc['prepared'],bundle['labels']);d=out/split/doc['doc_id'];save(d/'spans.json',a);save(d/'predictions.json',converted);save(d/'run.json',{'structural_evidence_valid':True,'annotation_count':len(a['annotations']),'latency_seconds':time.monotonic()-started})
save(out/'report.json',{'model':entry,'train_documents':len(data['train']),'train_windows':len(train),'silver_validation_documents':len(val),'selected':chosen,'history':history,'checkpoint_reload_equal':True,'seconds':time.monotonic()-beg,'parameters':sum(p.numel() for p in model.parameters()),'source_coverage_verified':True,'benchmark_used_for_selection':False,'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'dataset_sha256':hashlib.sha256((root/'student_dataset.json').read_bytes()).hexdigest()})
print('COMPLETE',flush=True)
