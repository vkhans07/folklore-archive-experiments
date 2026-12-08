"""Local-only paired scoring: benchmark references never leave the workstation."""
import argparse
from pathlib import Path
from collections import defaultdict
import json
from folklore_eval.common import manifest
from folklore_eval.references import load_references
from folklore_eval.evaluate import _word_label_memberships
from finetuning.distillation.audit_32b import direct_memberships,mapped,metrics,summarize,IDENTIFIERS
from .prepare import OUT,SOURCE,project

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=OUT);args=ap.parse_args();root=args.root
    bundle=json.loads((root/'requests.json').read_text());dataset=json.loads((SOURCE/'student_dataset.json').read_text())
    refs,flags,_=load_references(manifest(),{d['doc_id']:d['prepared'] for d in bundle['documents'] if d['split']=='benchmark'})
    silver={x['document']['doc_id']:direct_memberships(project(x['target'])['annotations']) for x in dataset['validation']}
    result={'status':'incomplete','note':'Existing benchmark references are development data; silver validation is generated teacher agreement only. Condition construction/provenance is recorded in requests.json. This scorer makes no model calls.','conditions':{},'reference_review_flags':flags}
    for condition in bundle['conditions']:
        rows_by_split=defaultdict(list);perdoc=[];valid=defaultdict(int);timings=defaultdict(float);perlabel=defaultdict(lambda:[set(),set()])
        for doc in bundle['documents']:
            path=root/'results'/condition/doc['split']/doc['doc_id']
            if not (path/'run.json').exists():continue
            run=json.loads((path/'run.json').read_text());ok=run['structural_evidence_valid'];pred=direct_memberships(json.loads((path/'spans.json').read_text())['annotations']) if ok else set()
            gold=mapped(_word_label_memberships(refs[doc['doc_id']],doc['prepared']['pages']),True) if doc['split']=='benchmark' else silver[doc['doc_id']]
            rows_by_split[doc['split']].append((doc['doc_id'],gold,pred));valid[doc['split']]+=ok;timings[doc['split']]+=run['latency_seconds']
            count=run.get('annotations',run.get('annotation_count'))
            if count is None and (path/'response.txt').exists():
                try:count=len(json.loads((path/'response.txt').read_text())['annotations'])
                except (ValueError,KeyError,TypeError):pass
            perdoc.append({'doc_id':doc['doc_id'],'split':doc['split'],'valid':ok,'generated_annotation_count':count,'reached_annotation_limit':count==256,**metrics(gold,pred)})
            if doc['split']=='benchmark':
                for l in bundle['labels']:
                    perlabel[l][0].update((doc['doc_id'],p,w) for p,w,ll in gold if ll==l);perlabel[l][1].update((doc['doc_id'],p,w) for p,w,ll in pred if ll==l)
        split_scores={}
        for split,rows in rows_by_split.items():
            expected=sum(d['split']==split for d in bundle['documents'])
            split_scores[split]={'documents':len(rows),'expected_documents':expected,'complete':len(rows)==expected,'valid':valid[split],**summarize(rows),'macro_document_f1':sum(metrics(a,b)['f1'] for _,a,b in rows)/len(rows),'names_addresses_union':summarize([(d,{(p,w) for p,w,l in a if l in IDENTIFIERS},{(p,w) for p,w,l in b if l in IDENTIFIERS}) for d,a,b in rows]),'summed_latency_seconds':timings[split]}
        result['conditions'][condition]={'splits':split_scores,'per_document':perdoc,'benchmark_per_label':{l:metrics(a,b) for l,(a,b) in perlabel.items()}}
    if all(len(result['conditions'][condition]['per_document'])==len(bundle['documents']) for condition in bundle['conditions']):result['status']='completed'
    (root/'scores.json').write_text(json.dumps(result,indent=2));print(json.dumps({c:v['splits'] for c,v in result['conditions'].items()},indent=2))
if __name__=='__main__':main()
