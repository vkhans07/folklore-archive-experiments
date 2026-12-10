"""Create generated-label SFT candidates with source and collector grouping."""
from collections import defaultdict
import hashlib
import json
import re
from .prepare import OUT,save


def normalized_name(text):
    return ' '.join(re.findall(r'\w+',text.casefold()))


def names(predictions):
    generic={'myself','self','me','anonymous','unknown'}
    return {normalized_name(a['text']) for a in predictions['annotations']
            if a['label']=='collector_name' and normalized_name(a['text']) and normalized_name(a['text']) not in generic}


def main():
    bundle=json.loads((OUT/'bundle.json').read_text())
    if not json.loads((OUT/'benchmark_gate.json').read_text())['passed']:
        raise ValueError('Teacher quality gate failed')
    benchmark_collectors=set()
    for doc in bundle['benchmark']:
        p=OUT/'teacher/benchmark/line'/doc['doc_id']/'predictions.json'
        benchmark_collectors |= names(json.loads(p.read_text()))
    accepted=[]
    quarantine=[]
    for doc in bundle['corpus']:
        directory=OUT/'teacher/corpus/line'/doc['doc_id']
        if not (directory/'run.json').exists():
            quarantine.append({'doc_id':doc['doc_id'],'reason':'not_labeled_within_budget'})
            continue
        retry=OUT.parent/'distillation-expanded-retry-v1/teacher/corpus/line'/doc['doc_id']
        if (retry/'run.json').exists():
            retry_run=json.loads((retry/'run.json').read_text())
            if retry_run.get('structural_evidence_valid') and retry_run['pdf_sha256']==doc['pdf_sha256']:
                directory=retry
        normalized=OUT/'normalized_teacher'/doc['doc_id']
        if (normalized/'run.json').exists():
            recovery=json.loads((normalized/'run.json').read_text())
            if hashlib.sha256((directory/'response.txt').read_bytes()).hexdigest()!=recovery['raw_response_sha256']:
                raise ValueError('Normalized teacher source changed')
            directory=normalized
        run=json.loads((directory/'run.json').read_text())
        if not run.get('structural_evidence_valid') or not run.get('annotation_count'):
            quarantine.append({'doc_id':doc['doc_id'],'reason':run.get('error','empty_teacher_output')})
            continue
        prediction=json.loads((directory/'predictions.json').read_text())
        collectors=names(prediction)
        if collectors & benchmark_collectors:
            quarantine.append({'doc_id':doc['doc_id'],'reason':'teacher_extracted_collector_overlap_with_benchmark'})
            continue
        spans=json.loads((directory/'spans.json').read_text())
        def order(row):
            p,w=row['first_word_id'][1:].split('w')
            return int(p),int(w),row['last_word_id'],row['label']
        spans['annotations'].sort(key=order)
        accepted.append({'document':doc,'target':spans,'collector_names':sorted(collectors),
            'label_provenance':'model_generated_teacher','semantic_correctness_verified':False,
            'teacher_request_identity':run['identity'],'serialization_normalized':run.get('serialization_normalized',False)})
    parent=list(range(len(accepted)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    owners={}
    for i,item in enumerate(accepted):
        keys=['source:'+item['document']['component_id']]+['collector:'+n for n in item['collector_names']]
        for key in keys:
            if key in owners:parent[find(i)]=find(owners[key])
            else:owners[key]=i
    groups=defaultdict(list)
    for i,item in enumerate(accepted):groups[find(i)].append(item)
    ordered=sorted(groups.values(),key=lambda g:hashlib.sha256('\n'.join(sorted(x['document']['doc_id'] for x in g)).encode()).hexdigest())
    validation=[];train=[]
    validation_target=max(4,round(len(accepted)*.2))
    for group in ordered:
        if len(validation)<validation_target and len(validation)+len(group)<=validation_target+2:
            validation+=group
        else:train+=group
    if len(train)<10 or len(validation)<2:raise ValueError('Insufficient disjoint generated-label data')
    if {n for x in train for n in x['collector_names']} & {n for x in validation for n in x['collector_names']}:
        raise ValueError('Collector leakage')
    result={'train':train,'validation':validation,'quarantine':quarantine,
        'grouping':'audit source components plus exact-normalized teacher-extracted collector names; generic self labels ignored',
        'collector_grouping_limit':'Teacher names can be incomplete or aliased; no claim of fully adjudicated collector separation.',
        'benchmark_training_documents':0,'validation_reference_type':'generated_teacher_agreement_only',
        'bundle_sha256':hashlib.sha256((OUT/'bundle.json').read_bytes()).hexdigest(),
        'benchmark_gate_passed':True,'benchmark_gate_sha256':hashlib.sha256((OUT/'benchmark_gate.json').read_bytes()).hexdigest()}
    save(OUT/'student_dataset.json',result)
    print(json.dumps({'train_documents':len(train),'silver_validation_documents':len(validation),'quarantined':len(quarantine),'groups':len(groups)}))


if __name__=='__main__':
    main()
