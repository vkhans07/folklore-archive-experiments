"""Local, content-first error audit of frozen 32B outputs; no model calls."""
from collections import Counter,defaultdict
import hashlib,json
from pathlib import Path
import fitz
from folklore_eval.common import ROOT,manifest,read_json
from folklore_eval.references import load_references
from folklore_eval.evaluate import _word_label_memberships,score_document
from folklore_eval.matching import prf,iou
from .prepare import OUT,save
from .protocol import validate_spans

ANALYSIS={'informant_explanation','collector_annotation'}
IDENTIFIERS={'informant_name','collector_name','informant_address','collector_address'}
PERSON={f'{role}_{field}' for role in ['informant','collector'] for field in ['name','address','age','gender','occupation','ethnicity','languages','region']}
AUDIT=OUT/'audit-32b'

def collapse(label):return 'analysis' if label in ANALYSIS else label

def direct_memberships(spans):
    result=set()
    for row in spans:
        p,i=map(int,row['first_word_id'][1:].split('w'))
        q,j=map(int,row['last_word_id'][1:].split('w'))
        if p!=q or i>j:raise ValueError('Invalid span')
        result.update((p,w,row['label']) for w in range(i,j+1))
    return result

def mapped(values,coarse=False):
    return {(p,w,collapse(label) if coarse else label) for p,w,label in values}

def metrics(reference,predicted):
    tp=len(reference&predicted);fp=len(predicted-reference);fn=len(reference-predicted)
    p,r,f=prf(tp,len(predicted),len(reference))
    return {'tp':tp,'fp':fp,'fn':fn,'precision':p,'recall':r,'f1':f}

def decomposition(reference,predicted):
    refwords={(p,w) for p,w,_ in reference};predwords={(p,w) for p,w,_ in predicted}
    return {'missed_word_label_pairs_no_prediction_on_word':sum((p,w) not in predwords for p,w,l in reference-predicted),
            'missed_word_label_pairs_word_retrieved_with_other_role':sum((p,w) in predwords for p,w,l in reference-predicted),
            'extra_word_label_pairs_on_reference_covered_words':sum((p,w) in refwords for p,w,l in predicted-reference),
            'extra_word_label_pairs_outside_reference_coverage':sum((p,w) not in refwords for p,w,l in predicted-reference)}

def summarize(rows):
    a=set();b=set()
    for d,r,p in rows:
        a.update((d,*x) for x in r);b.update((d,*x) for x in p)
    return metrics(a,b)

def main():
    AUDIT.mkdir(exist_ok=True)
    bundle=read_json(OUT/'bundle.json');docs=bundle['benchmark'];prepared={d['doc_id']:d['prepared'] for d in docs}
    refs,flags,provenance=load_references(manifest(),prepared)
    model_rows=[];teacher_rows=[];document_rows=[];per_label=defaultdict(lambda:[set(),set()]);confusions=Counter();cases=[];viewer=[];inflations=[];all_refs=[]
    source_paths={d['doc_id']:ROOT/d['pdf'] for d in manifest()}
    counts=Counter();file_hashes=[]
    for doc in docs:
        did=doc['doc_id'];pages=doc['prepared']['pages']
        model='qwen3_32b_8k' if 'Vietnam' in did else 'qwen3_32b'
        directory=OUT/'student'/model/'benchmark'/did
        if not read_json(directory/'run.json')['structural_evidence_valid']:raise ValueError('Audit requires completed valid outputs')
        spans=read_json(directory/'spans.json')['annotations'];pred=read_json(directory/'predictions.json')['annotations']
        _,regenerated=validate_spans(json.dumps({'annotations':spans}),doc['prepared'],bundle['labels'])
        if regenerated['annotations']!=pred:raise ValueError('Saved predictions differ from source-derived spans')
        for name in ['run.json','spans.json','predictions.json']:
            path=directory/name;file_hashes.append({'path':str(path.relative_to(OUT)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
        a=_word_label_memberships(refs[did],pages);b=direct_memberships(spans);boxed=_word_label_memberships(pred,pages)
        teacher=read_json(OUT/'teacher/benchmark/line'/did/'spans.json')['annotations'];t=direct_memberships(teacher)
        model_rows.append((did,a,b));teacher_rows.append((did,a,t))
        row={'doc_id':did,'model_artifact':model,'reference_regions':len(refs[did]),'predicted_regions':len(pred),'fine':metrics(a,b),'analysis_merged':metrics(mapped(a,True),mapped(b,True)),'label_agnostic':metrics({(p,w) for p,w,_ in a},{(p,w) for p,w,_ in b}),'box_projected_fine':metrics(a,boxed),'error_partition':decomposition(a,b),'box_projection_extra_memberships':len(boxed-b),'box_projection_lost_memberships':len(b-boxed)}
        document_rows.append(row);counts.update(row['error_partition']);counts['references']+=len(refs[did]);counts['predictions']+=len(pred)
        byword=defaultdict(set)
        for p,w,l in b:byword[p,w].add(l)
        words_by_page={p['page_num']:p['words'] for p in pages}
        for p,w,l in a-b:
            for other in byword.get((p,w),set())-{l}:confusions[l,other]+=1
        for l in bundle['labels']:
            per_label[l][0].update((did,p,w) for p,w,ll in a if ll==l)
            per_label[l][1].update((did,p,w) for p,w,ll in b if ll==l)
        for i,ref in enumerate(refs[did]):
            rw={(p,w) for p,w,_ in _word_label_memberships([ref],pages)}
            fine={(p,w) for p,w,l in b if l==ref['label']};coarse={(p,w) for p,w,l in b if collapse(l)==collapse(ref['label'])}
            predicted_roles=Counter(l for p,w,l in b if (p,w) in rw)
            overlapping=[]
            for j,pr in enumerate(pred):
                sw={(p,w) for p,w,_ in direct_memberships([spans[j]])}
                overlap=len(rw&sw)
                if overlap:overlapping.append({'index':j,'label':pr['label'],'overlap_words':overlap,'text':pr['text'],'span':spans[j]})
            rr={'doc_id':did,'reference_index':i,'annotation_id':ref['annotation_id'],'page_num':ref['page_num'],'label':ref['label'],'text':ref['text'],'reference_word_count':len(rw),'fine_role_coverage':len(rw&fine)/len(rw) if rw else None,'merged_role_coverage':len(rw&coarse)/len(rw) if rw else None,'any_role_coverage':len(rw&set(byword))/len(rw) if rw else None,'predicted_role_counts':dict(predicted_roles),'overlapping_predictions':sorted(overlapping,key=lambda x:-x['overlap_words'])}
            all_refs.append(rr)
        for i,(span,pr) in enumerate(zip(spans,pred)):
            exact=direct_memberships([span]);box=_word_label_memberships([pr],pages);added=box-exact
            if added:
                inflations.append({'doc_id':did,'prediction_index':i,'label':pr['label'],'selected_words':len(exact),'added_words':len(added),'text':pr['text'],'added_source_words':[words_by_page[p][w]['text'] for p,w,_ in sorted(added)],'bbox':pr['bbox']})
        source=fitz.open(source_paths[did]);images=[]
        for pn,page in enumerate(source):
            filename=f'{len(viewer)}-{pn}.png';page.get_pixmap(matrix=fitz.Matrix(max(1.4,1200/page.rect.width),max(1.4,1200/page.rect.width))).save(AUDIT/filename);images.append(filename)
        viewer.append({'doc_id':did,'images':images,'references':refs[did],'predictions':pred,'spans':spans,'words':pages})
    summaries={}
    for name,rows in [('qwen32',model_rows),('teacher',teacher_rows)]:
        summaries[name]={'fine_direct_word_ids':summarize(rows),'analysis_merged':summarize([(d,mapped(a,True),mapped(b,True)) for d,a,b in rows]),'label_agnostic':summarize([(d,{(p,w) for p,w,_ in a},{(p,w) for p,w,_ in b}) for d,a,b in rows])}
        for title,group in [('names_addresses_proxy',IDENTIFIERS),('person_information_union',PERSON),('analysis_union',ANALYSIS),('item_translation_union',{'folklore_item','folklore_translation'}),('genre_origin_language_union',{'folklore_genre','folklore_origin','folklore_language'})]:
            summaries[name][title]=summarize([(d,{(p,w) for p,w,l in a if l in group},{(p,w) for p,w,l in b if l in group}) for d,a,b in rows])
        summaries[name]['macro_document_fine_f1']=sum(metrics(a,b)['f1'] for _,a,b in rows)/len(rows)
        summaries[name]['macro_document_analysis_merged_f1']=sum(metrics(mapped(a,True),mapped(b,True))['f1'] for _,a,b in rows)/len(rows)
    perlabel={l:metrics(a,b) for l,(a,b) in per_label.items()}
    all_words_rows=[(d['doc_id'],{(p,w) for p,w,l in _word_label_memberships(refs[d['doc_id']],d['prepared']['pages'])},{(p['page_num'],i) for p in d['prepared']['pages'] for i in range(len(p['words']))}) for d in docs]
    result={'label_agnostic_all_input_words_baseline':summarize(all_words_rows),'scope':'Five already-used development sources; 32B final usable outputs; no new inference or reference edits. Ref word membership derives from reference boxes; predicted membership uses selected IDs, ignoring exact box boundaries.','analysis_merge':sorted(ANALYSIS),'summaries':summaries,'documents':document_rows,'per_label':perlabel,'error_partition':dict(counts),'top_confusions':[{'reference':a,'predicted':b,'word_label_pairs':c} for (a,b),c in confusions.most_common()], 'reference_regions':all_refs,'projection_inflation':sorted(inflations,key=lambda x:-x['added_words']),'reference_review_flags':flags,'input_hashes':file_hashes,'reference_exports':provenance['source_exports'],'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    for threshold in [.5,.8,.95]:
        result[f'reference_regions_coverage_at_least_{threshold}']={kind:sum(r[kind] is not None and r[kind]>=threshold for r in all_refs) for kind in ['fine_role_coverage','merged_role_coverage','any_role_coverage']}
    save(AUDIT/'audit.json',result);save(AUDIT/'viewer_data.json',viewer)
    write_viewer(viewer)
    print(json.dumps({'summaries':summaries,'partition':dict(counts),'confusions':result['top_confusions'][:10],'per_label':perlabel},indent=2))

def write_viewer(data):
    payload=json.dumps(data,ensure_ascii=False).replace('<','\\u003c')
    template='''<!doctype html><meta charset="utf-8"><title>32B content audit</title><style>body{font:15px system-ui;margin:24px;color:#17202a;background:#f5f6f8}header{position:sticky;top:0;background:#f5f6f8;padding:12px;z-index:2}select{margin:5px;padding:6px;max-width:85vw}.panes{display:grid;grid-template-columns:1fr 1fr;gap:16px}.page{position:relative;background:white}.page img{width:100%;display:block}.page svg{position:absolute;inset:0;width:100%;height:100%}table{border-collapse:collapse;width:100%;background:white}td,th{padding:9px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}td:last-child{white-space:pre-wrap}h2{font-size:17px}button{padding:5px} .note{color:#555}</style><header><h1>Qwen3-32B: content and role audit</h1><p class="note">Green: reference. Red: prediction. Exact boxes are secondary; use the tables to inspect source text and roles. Person data is private. Existing references may need adjudication.</p><select id="doc"></select><select id="page"></select><select id="label"><option value="">All labels</option></select><label><input type="checkbox" id="merged">Merge teller/collector analysis</label><label><input type="checkbox" id="boxes">Show boxes</label></header><div class="panes"><section><h2>Reference regions</h2><div class="page" id="left"></div><table id="refs"></table></section><section><h2>Predicted source spans</h2><div class="page" id="right"></div><table id="preds"></table></section></div><script>const data=PAYLOAD;
const $=x=>document.getElementById(x);const merged=l=>$('merged').checked&&['collector_annotation','informant_explanation'].includes(l)?'analysis':l;
for(let i=0;i<data.length;i++)$('doc').add(new Option(data[i].doc_id,i));
function changeDoc(){const d=data[+$('doc').value];$('page').replaceChildren();d.images.forEach((_,i)=>$('page').add(new Option('Page '+(i+1),i)));changeLabels();}
function changeLabels(){let labels=[...new Set(data.flatMap(d=>[...d.references,...d.predictions].map(r=>merged(r.label))))].sort();$('label').replaceChildren(new Option('All labels',''));labels.forEach(l=>$('label').add(new Option(l,l)));draw();}
function pane(id,tableId,rows,color,d,pn){const host=$(id);host.replaceChildren();const img=document.createElement('img');img.src=d.images[pn];host.append(img);const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 1000 1000');svg.setAttribute('preserveAspectRatio','none');host.append(svg);const table=$(tableId);table.replaceChildren();rows.forEach((r,i)=>{if(r.page_num!==pn||($('label').value&&merged(r.label)!==$('label').value))return;const tr=document.createElement('tr');[String(i),merged(r.label),r.text].forEach(s=>{const td=document.createElement('td');td.textContent=s;tr.append(td)});table.append(tr);if($('boxes').checked){const rect=document.createElementNS(svg.namespaceURI,'rect');const [a,b,c,e]=r.bbox;for(const[k,v]of Object.entries({x:a*1000,y:b*1000,width:(c-a)*1000,height:(e-b)*1000,fill:'none',stroke:color,'stroke-width':1.4}))rect.setAttribute(k,v);const title=document.createElementNS(svg.namespaceURI,'title');title.textContent=i+' '+merged(r.label)+' '+r.text;rect.append(title);svg.append(rect);}});}
function draw(){const d=data[+$('doc').value],pn=+$('page').value;pane('left','refs',d.references,'#07834a',d,pn);pane('right','preds',d.predictions,'#cc2637',d,pn);}
$('doc').onchange=changeDoc;$('page').onchange=draw;$('label').onchange=draw;$('merged').onchange=changeLabels;$('boxes').onchange=draw;changeDoc();</script>'''
    (AUDIT/'index.html').write_text(template.replace('PAYLOAD',payload))

if __name__=='__main__':main()
