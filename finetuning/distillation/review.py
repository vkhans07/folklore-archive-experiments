"""Build a private, browsable review of generated teacher labels."""
import html
import json
from urllib.parse import quote
from folklore_eval.evaluate import render_overlays
from .prepare import OUT,ROOT


def main():
    bundle=json.loads((OUT/'bundle.json').read_text())
    output=OUT/'review'
    output.mkdir(exist_ok=True)
    cards=[]
    for doc in bundle['corpus']:
        directory=OUT/'teacher/corpus/line'/doc['doc_id']
        if not (directory/'run.json').exists():continue
        run=json.loads((directory/'run.json').read_text())
        if not run.get('structural_evidence_valid'):continue
        predictions=json.loads((directory/'predictions.json').read_text())['annotations']
        destination=output/doc['doc_id']
        if not (destination/'page_00.png').exists():
            render_overlays({'pdf':'finetuning/local/source-candidates/'+doc['source_key']},[],predictions,destination)
        source='../../source-candidates/'+quote(doc['source_key'])
        images=''.join('<a href="'+source+'#page='+str(i+1)+'"><img loading="lazy" src="'+doc['doc_id']+'/page_'+str(i).zfill(2)+'.png"></a>' for i,_ in enumerate(doc['prepared']['pages']))
        labels=', '.join(sorted({p['label'] for p in predictions}))
        cards.append('<article><h2>'+html.escape(doc['source_key'])+'</h2><p>'+str(len(predictions))+' generated regions; semantics unverified.</p><p>'+html.escape(labels)+'</p><div class="pages">'+images+'</div></article>')
    (output/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Generated teacher-label review</title><style>body{font:16px system-ui;margin:30px;background:#f4f5f7}article{background:white;padding:20px;margin:20px 0;border-radius:12px}h2{font-size:17px;overflow-wrap:anywhere}.pages{display:flex;gap:15px;overflow:auto}img{height:650px;max-width:90vw;object-fit:contain}</style><h1>Teacher-generated source-region labels</h1><p>Red overlays are generated labels, not human gold. Text and coordinates come from selected source words. Source linkage does not establish that the label is correct. Click a page to open its PDF.</p>'+''.join(cards))
    print('Rendered teacher review documents:',len(cards))


if __name__=='__main__':
    main()
