"""Freeze inference inputs without reference annotations; source corpus selection uses no gold labels."""
import hashlib
import json
from pathlib import Path
from tokenizers import Tokenizer
from folklore_eval.predict import prompt_data,prompt_fingerprint,prompt_lock_file
from finetuning.corpus_audit import line_input

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'finetuning/local/distillation-v1'


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2))


def main():
    from .protocol import span_prompt
    prompt,labels=prompt_data('regions','regions_v4')
    lock=json.loads((ROOT/'config'/prompt_lock_file('regions','regions_v4')).read_text())
    if any(lock.get(k)!=v for k,v in prompt_fingerprint('regions','regions_v4').items()):
        raise ValueError('Frozen benchmark prompt changed')
    span_system=span_prompt(prompt)
    base=ROOT/'finetuning/local/corpus-audit'
    manifest=json.loads((base/'manifest.json').read_text())
    frozen=json.loads((ROOT/'finetuning/local/open_models/requests.json').read_text())
    benchmark=[]
    for task in frozen['tasks']:
        if task['target']!='regions':continue
        if task['system']!=prompt:raise ValueError('Frozen request prompt differs')
        original=json.loads(task['user'])
        prepared={**original,'pages':[{**p,'words':[{**w,'id':f'p{p["page_num"]}w{i}'} for i,w in enumerate(p['words'])]} for p in original['pages']]}
        compact={**original,'pages':line_input(prepared['pages'])['pages']}
        benchmark.append({'doc_id':task['doc_id'],'source_key':task['source_pdf'],'prepared':prepared,
            'line_user':json.dumps(compact,ensure_ascii=False,separators=(',',':')),
            'raw_user':task['user'],'pdf_sha256':task['pdf_sha256']})
    docs=[d for d in manifest['documents'] if d['scope']=='corpus']
    forbidden={d['leakage_component_id'] for d in docs if d['pages']>5 or d['shares_exact_content_with_benchmark']}
    tokenizer=Tokenizer.from_file(str(ROOT/'finetuning/local/classification-pilot/adapter/tokenizer.json'))
    corpus=[]
    for folder in sorted({str(Path(d['source_key']).parent) for d in docs}):
        selected=0
        candidates=[d for d in docs if str(Path(d['source_key']).parent)==folder and not d['flags'] and d['leakage_component_id'] not in forbidden and d['words']>=50]
        candidates.sort(key=lambda d:hashlib.sha256(('distillation-v1:'+d['source_key']).encode()).hexdigest())
        for d in candidates:
            prepared=json.loads((base/'prepared/corpus'/(d['doc_id']+'.json')).read_text())
            user=json.dumps(line_input(prepared['pages']),ensure_ascii=False,separators=(',',':'))
            n=len(tokenizer.encode(span_system+'\n'+user,add_special_tokens=False).ids)
            if n>10000:continue
            corpus.append({'doc_id':d['doc_id'],'source_key':d['source_key'],'folder':folder,'prepared':prepared,'line_user':user,
                           'pdf_sha256':d['pdf_sha256'],'component_id':d['leakage_component_id'],'input_tokens_qwen_estimate':n})
            selected+=1
            if selected==8:break
    if len(corpus)!=24:raise ValueError('Expected 8 eligible documents per folder')
    save(OUT/'bundle.json',{'benchmark':benchmark,'corpus':corpus,'raw_system':prompt,'span_system':span_system,
        'labels':labels,'reference_annotations_included':False,'corpus_selection':'8 per folder, clean text/geometry, <=5 pages, <=10000 Qwen prompt tokens; exclude large-bundle component and benchmark overlaps',
        'teacher_model':'gemini-3.8-flash','teacher_provider':'gemini_api','teacher_thinking_level':'medium','teacher_max_output_tokens':32768,'teacher_budget_usd':10,'price_per_million':{'input':.75,'output_including_thinking':3.75},
        'price_source':'https://ai.google.dev/gemini-api/docs/pricing','price_valid_through':'2026-12-31'})
    print(json.dumps({'benchmark':len(benchmark),'corpus':len(corpus),'max_corpus_input_tokens':max(d['input_tokens_qwen_estimate'] for d in corpus)}))


if __name__=='__main__':
    main()
