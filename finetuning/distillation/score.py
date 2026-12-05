"""Local-only reference scoring; this module is never sent to the teacher or student."""
import json
from pathlib import Path
from folklore_eval.common import ROOT,read_json,manifest
from folklore_eval.references import load_references
from folklore_eval.evaluate import score_document
from folklore_eval.matching import prf
from .prepare import OUT,save


def aggregate(rows):
    result={'documents':len(rows),'valid':sum(r['valid'] for r in rows)}
    if not rows:
        return {**result, **{kind+'_'+metric:None for kind in ['word_label','box','text'] for metric in ['precision','recall','f1']}}
    for kind in ['word_label','box','text']:
        tp,fp,fn=[sum(r[kind+'_'+field] for r in rows) for field in ['tp','fp','fn']]
        p,r,f=prf(tp,tp+fp,tp+fn)
        result.update({kind+'_precision':p,kind+'_recall':r,kind+'_f1':f})
    return result


def main():
    bundle=read_json(OUT/'bundle.json')
    prepared={d['doc_id']:d['prepared'] for d in bundle['benchmark']}
    refs,_,audit=load_references(manifest(),prepared)
    integrity=read_json(ROOT/'config/integrity.json')
    for doc_id,annotations in refs.items():
        if len(annotations)!=integrity['expected_counts'][doc_id]:raise ValueError('Reference count changed')
    rows=[]
    for condition in ['raw','line']:
        for doc in bundle['benchmark']:
            directory=OUT/'teacher/benchmark'/condition/doc['doc_id']
            if not (directory/'run.json').exists():continue
            run=read_json(directory/'run.json')
            if 'latency_seconds' not in run:continue
            valid=run.get('structural_evidence_valid',False)
            predictions=read_json(directory/'predictions.json')['annotations'] if valid else []
            row={'condition':condition,'doc_id':doc['doc_id'],'valid':valid,**score_document(refs[doc['doc_id']],predictions,doc['prepared']['pages'])}
            rows.append(row)
    summaries={c:aggregate([r for r in rows if r['condition']==c]) for c in ['raw','line']}
    save(OUT/'teacher_benchmark_scores.json',{'summary':summaries,'per_document':rows,'reference_regions':sum(map(len,refs.values()))})
    if all(s['documents']==5 for s in summaries.values()):
        line,raw=summaries['line'],summaries['raw']
        gate={'passed':line['valid']==5 and line['word_label_f1']>=.75 and line['word_label_f1']>=raw['word_label_f1']-.05,
              'minimum_word_label_f1':.75,'maximum_absolute_drop_from_control':.05,'summary':summaries,
              'note':'Development gate, not a held-out generalization claim; teacher labels remain generated.'}
        save(OUT/'benchmark_gate.json',gate)
    students={}
    base=OUT/'student'
    for model in ['base','distilled','layoutlm','qwen3_14b','qwen3_32b','qwen3_14b_8k','qwen3_32b_8k']:
        selected=[]
        for doc in bundle['benchmark']:
            directory=base/model/'benchmark'/doc['doc_id']
            if not (directory/'run.json').exists():continue
            run=read_json(directory/'run.json')
            valid=run.get('structural_evidence_valid',False)
            predictions=read_json(directory/'predictions.json')['annotations'] if valid else []
            selected.append({'model':model,'doc_id':doc['doc_id'],'valid':valid,**score_document(refs[doc['doc_id']],predictions,doc['prepared']['pages'])})
        if selected:students[model]={'summary':aggregate(selected),'per_document':selected}
    save(OUT/'student_benchmark_scores.json',students)
    dataset_path=OUT/'student_dataset.json'
    if dataset_path.exists():
        dataset=read_json(dataset_path)
        from .protocol import validate_spans
        for model in ['distilled','layoutlm']:
            agreement=[]
            for item in dataset['validation']:
                doc=item['document']
                directory=OUT/'student'/model/'silver_validation'/doc['doc_id']
                if not (directory/'run.json').exists():continue
                run=read_json(directory/'run.json')
                _,teacher=validate_spans(json.dumps(item['target']),doc['prepared'],bundle['labels'])
                valid=run.get('structural_evidence_valid',False)
                predictions=read_json(directory/'predictions.json')['annotations'] if valid else []
                agreement.append({'doc_id':doc['doc_id'],'valid':valid,**score_document(teacher['annotations'],predictions,doc['prepared']['pages'])})
            filename='silver_validation_agreement.json' if model=='distilled' else 'layoutlm_silver_validation_agreement.json'
            save(OUT/filename,{'model':model,'reference_type':'generated_teacher_labels_not_independent_gold','summary':aggregate(agreement),'per_document':agreement})
    print(json.dumps({'teacher':summaries,'student':{m:r['summary'] for m,r in students.items()}},indent=2))


if __name__=='__main__':
    main()
