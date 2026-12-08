"""Reserve unscored source candidates for later independent review; creates no labels."""
from collections import defaultdict
import hashlib,html,json
from pathlib import Path
from urllib.parse import quote
import fitz
from .prepare import ROOT,SOURCE,OUT,digest

def main():
    audit=ROOT/'finetuning/local/corpus-audit';dest=OUT.parent/'review-candidates-v1'
    if (dest/'manifest.json').exists():raise FileExistsError('Candidate reservation already frozen')
    manifest=json.loads((audit/'manifest.json').read_text());original=json.loads((SOURCE/'bundle.json').read_text());visual=json.loads((audit/'visual_reviews.json').read_text())
    forbidden={x['component_id'] for x in original['corpus']}|{x['leakage_component_id'] for x in manifest['documents'] if x['scope']=='benchmark'}
    reviewed={x['source_key'] for x in visual['reviewed_pages']};groups=defaultdict(list)
    for d in manifest['documents']:
        if d['scope']!='corpus' or d['flags'] or not 1<=d['pages']<=5 or d['words']<50 or d['leakage_component_id'] in forbidden or d['existing_split_memberships'] or d['source_key'] in reviewed or d['shares_exact_content_with_benchmark']:continue
        groups[str(Path(d['source_key']).parent)].append(d)
    for rows in groups.values():rows.sort(key=lambda d:hashlib.sha256(('review-reserve-v1:'+d['pdf_sha256']).encode()).hexdigest())
    selected=[];used=set();quotas={k:min(4,len(v)) for k,v in groups.items()}
    while sum(quotas.values())<12:
        changed=False
        for k in sorted(groups):
            if quotas[k]<len(groups[k]):quotas[k]+=1;changed=True
            if sum(quotas.values())==12:break
        if not changed:break
    for folder in sorted(groups):
        for d in groups[folder]:
            if d['leakage_component_id'] in used:continue
            if sum(x['folder']==folder for x in selected)>=quotas[folder]:break
            selected.append({**d,'folder':folder,'annotation_status':'unreviewed','collector_separation_status':'pending_source_review','prepared_source':str((audit/'prepared/corpus'/(d['doc_id']+'.json')).relative_to(ROOT))});used.add(d['leakage_component_id'])
    if len(selected)!=12:raise ValueError('Not enough eligible disjoint groups for the planned reservation')
    dest.mkdir(exist_ok=True);cards=[]
    for i,d in enumerate(selected):
        pdf=ROOT/'finetuning/local/source-candidates'/d['source_key']
        if digest(pdf)!=d['pdf_sha256']:raise ValueError('Candidate source changed')
        with fitz.open(pdf) as source:source[0].get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(dest/f'{i:02}.png')
        link='../source-candidates/'+quote(d['source_key']);cards.append(f'<article><a href="{link}"><img loading="lazy" src="{i:02}.png"></a><h2>{html.escape(d["source_key"])}</h2><p>{d["pages"]} pages; {d["words"]} OCR words; unreviewed</p></article>')
    result={'status':'reserved_unlabeled_candidates_not_a_qualified_test_set','selection':'Stable hash ordering, clean text-bearing <=5-page sources, known source components disjoint from all 24 teacher sources and benchmark; exclude archive split memberships and prior targeted visual reviews; collector aliases remain unverified. No model scores or reference labels used.','eligible_by_folder':{k:len(v) for k,v in groups.items()},'selected_by_folder':{k:sum(x['folder']==k for x in selected) for k in groups},'documents':selected,'source_audit_sha256':digest(audit/'manifest.json'),'excluded_teacher_bundle_sha256':digest(SOURCE/'bundle.json'),'model_predictions_generated':False,'labels_created':False,'future_use':'Exclude these source components/PDF hashes from all further prompt demonstrations and training until independent annotation and leakage checks qualify a frozen evaluation set.'}
    (dest/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));(OUT.parent/'reserved_review_sources.json').write_text(json.dumps({'manifest':'review-candidates-v1/manifest.json','pdf_sha256':[d['pdf_sha256'] for d in selected],'source_components':sorted(used),'status':result['status']},indent=2))
    (dest/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Reserved review candidates</title><style>body{font:16px system-ui;margin:30px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:24px}article{padding:16px;background:#f4f5f7}img{width:100%;max-height:500px;object-fit:contain}h2{font-size:16px;overflow-wrap:anywhere}</style><h1>Reserved, unlabeled source candidates</h1><p>Private source documents may contain person information. These are unreviewed candidates, not gold or a qualified test set. No model predictions have been generated. Click a preview for its PDF.</p><main>'+''.join(cards)+'</main>')
    (dest/'DRAFT_REVIEW_QUESTIONS.md').write_text('''# Draft review questions (not a final annotation specification)

No annotation service/project has been created. The owner should review these
questions before a human annotation cycle begins. Source IDs and PDF hashes are
in manifest.json; retain this reservation in future training/demo builders.

1. Is OCR faithful enough for the task? Mark usable, needs OCR review, or unusable;
   identify problematic pages without silently correcting canonical source words.
2. Which passages are original folklore, source translation, collection/performance
   context, or shared analysis? Select source word IDs; exact rectangles are secondary.
3. What genre and cultural/geographic origin are explicitly supported? Distinguish
   those from informant residence/background and collection place; preserve evidence.
4. Which informant/collector fields are supported, uncertain, shared by one person,
   or absent? Check repeated headers and footers; record attribution uncertainty.
5. Which names/addresses and other personal mentions should be masked in search,
   including third parties in the body? This mask can be broader than the existing
   person-role labels; the final masking rubric needs owner agreement.
6. What genuinely ambiguous cases require adjudication rather than forced labels?

These 12 PDFs are a review pool. Source-component checks passed, but collector
identity/aliases, annotation consistency and representativeness still require
review before any independent test claim. No labels or model outputs are present.
''')
    print(json.dumps({'reserved':len(selected),'eligible':result['eligible_by_folder'],'selected':result['selected_by_folder'],'pages':sum(d['pages'] for d in selected)}))
if __name__=='__main__':main()
