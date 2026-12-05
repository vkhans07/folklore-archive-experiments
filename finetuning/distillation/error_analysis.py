"""Local-only diagnosis against existing development references."""
from collections import Counter
import json
from folklore_eval.common import read_json,manifest
from folklore_eval.references import load_references
from folklore_eval.evaluate import _word_label_memberships
from folklore_eval.matching import prf
from .prepare import OUT,save

def main():
 bundle=read_json(OUT/'bundle.json');data=read_json(OUT/'student_dataset.json')
 refs,_,_=load_references(manifest(),{d['doc_id']:d['prepared'] for d in bundle['benchmark']})
 train=Counter(a['label'] for x in data['train'] for a in x['target']['annotations'])
 result={'training_regions_per_label':dict(train),'models':{}}
 for model in ['base','distilled','layoutlm']:
  counts={label:Counter() for label in bundle['labels']};conf=Counter()
  for doc in bundle['benchmark']:
   directory=OUT/'student'/model/'benchmark'/doc['doc_id'];run=read_json(directory/'run.json')
   pred=read_json(directory/'predictions.json')['annotations'] if run['structural_evidence_valid'] else []
   a=_word_label_memberships(refs[doc['doc_id']],doc['prepared']['pages']);b=_word_label_memberships(pred,doc['prepared']['pages'])
   for _,_,label in a&b:counts[label]['tp']+=1
   for p,w,label in a-b:
    counts[label]['fn']+=1
    for pp,ww,l in b-a:
     if (p,w)==(pp,ww):conf[(label,l)]+=1
   for _,_,label in b-a:counts[label]['fp']+=1
  per_label={}
  for label,c in counts.items():
   p,r,f=prf(c['tp'],c['tp']+c['fp'],c['tp']+c['fn']);per_label[label]={**dict(c),'precision':p,'recall':r,'f1':f}
  result['models'][model]={'per_label':per_label,'top_confusions':[{'reference':a,'predicted':b,'word_count':c} for (a,b),c in conf.most_common(10)]}
 save(OUT/'error_analysis.json',result)
 print(json.dumps(result['models']['layoutlm']['top_confusions'],indent=2))
if __name__=='__main__':main()
