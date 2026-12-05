"""Measure smaller inputs against frozen benchmark source values, without inference."""
import hashlib
import json
from pathlib import Path
from tokenizers import Tokenizer
from .corpus_audit import ROOT, OUT, line_input


def main():
    root = ROOT/'finetuning/local'
    tokenizer = Tokenizer.from_file(str(root/'classification-pilot/adapter/tokenizer.json'))
    path = root/'open_models/requests.json'
    tasks = json.loads(path.read_text())['tasks']
    rows = []
    count = lambda text: len(tokenizer.encode(text,add_special_tokens=False).ids)
    for task in tasks:
        if task['target'] != 'regions':
            continue
        original = json.loads(task['user'])
        if hashlib.sha256(task['user'].encode()).hexdigest() != task['input_sha256']:
            raise ValueError('Frozen benchmark input hash differs')
        pages = [{**p,'words':[{**w,'id':f'p{p["page_num"]}w{i}'} for i,w in enumerate(p['words'])]} for p in original['pages']]
        line = {**original,'pages':line_input(pages)['pages']}
        original_words = [w['text'] for p in original['pages'] for w in p['words']]
        line_words = [w[1] for p in line['pages'] for l in p['lines'] for w in l['words']]
        if original_words != line_words:
            raise ValueError('Word content or order changed')
        raw = json.dumps(line,ensure_ascii=False,separators=(',',':'))
        row = {'doc_id':task['doc_id'],'original_compact_input_tokens':count(task['user']),
               'line_ids_tokens':count(raw),'source_words':len(original_words),
               'word_content_and_order_preserved':True,'non_page_metadata_preserved':True,
               'reduction':1-count(raw)/count(task['user'])}
        rows.append(row)
        (OUT/'benchmark_line_inputs').mkdir(exist_ok=True)
        (OUT/'benchmark_line_inputs'/(Path(task['doc_id']).stem+'.json')).write_text(json.dumps(line,ensure_ascii=False,indent=2))
    (OUT/'benchmark_input_costs.json').write_text(json.dumps(rows,indent=2))
    print(json.dumps(rows,indent=2))


if __name__ == '__main__':
    main()
