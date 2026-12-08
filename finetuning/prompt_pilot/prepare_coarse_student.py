"""Merge only analysis roles in the frozen silver split; preserve every source/group."""
import copy,json
from .prepare import OUT,SOURCE,digest,project,MERGE
from finetuning.distillation.protocol import validate_spans

def main():
    dest=OUT.parent/'layout-coarse-v1'
    if (dest/'student_dataset.json').exists():raise FileExistsError('Coarse student data is already frozen')
    dest.mkdir(exist_ok=True);base=json.loads((SOURCE/'bundle.json').read_text());old=json.loads((SOURCE/'student_dataset.json').read_text());spec=json.loads((OUT/'requests.json').read_text())
    bundle={'labels':spec['labels'],'benchmark':base['benchmark'],'parent_bundle_sha256':digest(SOURCE/'bundle.json'),'references_included':False}
    (dest/'bundle.json').write_text(json.dumps(bundle,ensure_ascii=False,indent=2));data=copy.deepcopy(old)
    for split in ['train','validation']:
        for item in data[split]:
            item['target']=project(item['target']);validate_spans(json.dumps(item['target']),item['document']['prepared'],bundle['labels'])
        if [x['document']['doc_id'] for x in data[split]]!=[x['document']['doc_id'] for x in old[split]]:raise ValueError('Split identity changed')
    data.update(parent_dataset_sha256=digest(SOURCE/'student_dataset.json'),parent_bundle_sha256=old['bundle_sha256'],bundle_sha256=digest(dest/'bundle.json'),transformation='merge informant_explanation and collector_annotation to analysis; deduplicate exact identical resulting spans; unchanged sources/partitions/grouping')
    (dest/'student_dataset.json').write_text(json.dumps(data,ensure_ascii=False,indent=2));(dest/'layoutlm_model.json').write_bytes((SOURCE/'layoutlm_model.json').read_bytes());print(dest)
if __name__=='__main__':main()
