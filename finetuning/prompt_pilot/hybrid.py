"""Source-only composition of frozen generalist and person-specialist spans."""
import json
from .prepare import SOURCE,OUT,digest,project
from finetuning.distillation.audit_32b import IDENTIFIERS,PERSON
from finetuning.distillation.protocol import validate_spans

def combine(primary,specialist,roles):
    return project({'annotations':[dict(a) for a in primary if a['label'] not in roles]+[dict(a) for a in specialist if a['label'] in roles]})

def main():
    root=OUT.parent/'hybrid-v1'
    if (root/'requests.json').exists():raise FileExistsError('Hybrid already frozen; choose a new version')
    original=json.loads((SOURCE/'bundle.json').read_text());spec=json.loads((OUT/'requests.json').read_text());layout=SOURCE/'student/layoutlm';lr=json.loads((layout/'report.json').read_text())
    if lr['dataset_sha256']!=digest(SOURCE/'student_dataset.json') or not lr['checkpoint_reload_equal']:raise ValueError('Specialist provenance mismatch')
    root.mkdir(exist_ok=True)
    conditions={'primary_32b':None,'hybrid_names_addresses':IDENTIFIERS,'hybrid_person_fields':PERSON}
    provenance=[]
    for doc in original['benchmark']:
        did=doc['doc_id'];primary=SOURCE/'student/qwen3_32b/benchmark'/did;expanded=SOURCE/'student/qwen3_32b_8k/benchmark'/did
        if not json.loads((primary/'run.json').read_text())['structural_evidence_valid']:
            primary=expanded
        if not json.loads((primary/'run.json').read_text())['structural_evidence_valid']:raise ValueError('No valid generalist response')
        model_report=primary.parent.parent/'report.json'
        if json.loads(model_report.read_text())['bundle_sha256']!=digest(SOURCE/'bundle.json'):raise ValueError('Generalist source mismatch')
        p=json.loads((primary/'spans.json').read_text())['annotations'];s=json.loads((layout/'benchmark'/did/'spans.json').read_text())['annotations']
        validate_spans(json.dumps({'annotations':p}),doc['prepared'],original['labels']);validate_spans(json.dumps({'annotations':s}),doc['prepared'],original['labels'])
        for condition,roles in conditions.items():
            spans=combine(p,s,roles) if roles is not None else project({'annotations':p})
            _,converted=validate_spans(json.dumps(spans),doc['prepared'],spec['labels']);dest=root/'results'/condition/'benchmark'/did;dest.mkdir(parents=True,exist_ok=True)
            for name,value in [('spans.json',spans),('predictions.json',converted),('run.json',{'structural_evidence_valid':True,'annotations':len(spans['annotations']),'latency_seconds':0,'latency_note':'offline composition only; component inference costs excluded','condition':condition})]:
                (dest/name).write_text(json.dumps(value,ensure_ascii=False,indent=2))
        provenance.append({'doc_id':did,'primary':str(primary.relative_to(SOURCE)),'primary_spans_sha256':digest(primary/'spans.json'),'specialist_spans_sha256':digest(layout/'benchmark'/did/'spans.json')})
    requests={'documents':[{'split':'benchmark',**d} for d in original['benchmark']],'labels':spec['labels'],'conditions':list(conditions),'scope':'post-hoc development composition of existing saved responses; no inference or training; no reference labels read','label_source':'original teacher-generated fine-role student plus base 32B generalist; analysis merge applied','source_bundle_sha256':digest(SOURCE/'bundle.json'),'provenance':provenance}
    (root/'requests.json').write_text(json.dumps(requests,ensure_ascii=False,indent=2));print(root)
if __name__=='__main__':main()
