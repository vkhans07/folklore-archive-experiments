"""Expose completed coarse-student outputs to the common local scorer."""
import json,shutil
from .prepare import OUT,digest

def main():
    root=OUT.parent/'layout-coarse-v1';source=root/'student/layoutlm';data=json.loads((root/'student_dataset.json').read_text());bundle=json.loads((root/'bundle.json').read_text());report=json.loads((source/'report.json').read_text())
    if report['dataset_sha256']!=digest(root/'student_dataset.json') or not report['checkpoint_reload_equal']:raise ValueError('Checkpoint/data verification failed')
    docs=[{'split':'benchmark',**d} for d in bundle['benchmark']]+[{'split':'silver_validation',**x['document']} for x in data['validation']]
    for doc in docs:
        src=source/doc['split']/doc['doc_id'];dest=root/'results/coarse_layout_student'/doc['split']/doc['doc_id'];dest.mkdir(parents=True,exist_ok=True)
        for name in ['run.json','spans.json','predictions.json']:shutil.copy2(src/name,dest/name)
    (root/'requests.json').write_text(json.dumps({'documents':docs,'conditions':['coarse_layout_student'],'labels':bundle['labels'],'scope':'same 19 training / 4 generated validation sources and 10-epoch training recipe; analysis roles merged; independent checkpoint reload verified'},ensure_ascii=False,indent=2))
    print(root)
if __name__=='__main__':main()
