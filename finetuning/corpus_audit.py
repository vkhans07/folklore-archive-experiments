"""Local PDF corpus audit. No model calls, label changes, or dataset split writes."""
from collections import Counter, defaultdict
import hashlib
import html
import importlib.metadata
import json
import math
from pathlib import Path
import re
import unicodedata
from urllib.parse import quote
import fitz
from PIL import Image
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'finetuning/local/source-candidates'
OUT = ROOT / 'finetuning/local/corpus-audit'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def normalized(text):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC', text).casefold()))


def box_valid(box):
    return all(math.isfinite(v) for v in box) and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1


def line_input(pages):
    result = []
    for page in pages:
        groups = []
        runs = Counter()
        last = None
        for word in page['words']:
            key = (word['block'], word['line'])
            if key != last:
                groups.append((key, runs[key], []))
                runs[key] += 1
                last = key
            groups[-1][2].append(word)
        lines = []
        for (block, line), run, words in groups:
            boxes = [w['bbox'] for w in words]
            bbox = [min(b[0] for b in boxes), min(b[1] for b in boxes),
                    max(b[2] for b in boxes), max(b[3] for b in boxes)]
            line_id = f"p{page['page_num']}b{block}l{line}" + (f'r{run}' if run else '')
            lines.append({'id': line_id, 'bbox': bbox,
                          'words': [[w['id'], w['text']] for w in words]})
        result.append({'page_num': page['page_num'], 'lines': lines})
    return {'pages': result}


def extract(path, scope, key):
    payload = path.read_bytes()
    digest = sha(payload)
    doc = fitz.open(path)
    pages, audit_pages = [], []
    for number, page in enumerate(doc):
        words = []
        for index, (x0, y0, x1, y1, text, block, line, word) in enumerate(page.get_text('words', sort=True)):
            box = fitz.Rect(x0, y0, x1, y1) * page.rotation_matrix
            coords = [round(box.x0/page.rect.width, 6), round(box.y0/page.rect.height, 6),
                      round(box.x1/page.rect.width, 6), round(box.y1/page.rect.height, 6)]
            words.append({'id': f'p{number}w{index}', 'text': text, 'bbox': coords,
                          'block': block, 'line': line, 'word': word})
        text = page.get_text(sort=True)
        norm = normalized(text)
        pix = page.get_pixmap(matrix=fitz.Matrix(1, 1), colorspace=fitz.csGRAY, alpha=False, annots=False)
        image = Image.frombytes('L', (pix.width, pix.height), pix.samples)
        central = image.crop((pix.width*.05, pix.height*.05, pix.width*.95, pix.height*.95))
        histogram = central.histogram()
        ink = sum(histogram[:245])/max(1, central.width*central.height)
        page_id = digest[:20] + f':p{number:04d}'
        record = {'page_id': page_id, 'page_num': number, 'rotation_deg': page.rotation,
                  'width_pt': page.rect.width, 'height_pt': page.rect.height, 'text': text, 'words': words}
        pages.append(record)
        chars = [c for c in text if not c.isspace()]
        unusual = sum(c == '\ufffd' or unicodedata.category(c) in ('Co', 'Cc') for c in chars)
        flags = []
        if not words:
            flags.append('no_text_layer')
        elif len(words) < 10:
            flags.append('sparse_text_review')
        if unusual / max(1,len(chars)) > .01:
            flags.append('unusual_unicode_review')
        invalid = sum(not box_valid(w['bbox']) for w in words)
        if invalid:
            flags.append('out_of_bounds_or_degenerate_word_boxes')
        if ink < .001:
            flags.append('possibly_blank_visual_review')
        audit_pages.append({'scope': scope, 'source_key': key, 'doc_id': digest[:20], 'page_id': page_id,
            'page_num': number, 'words': len(words), 'characters': len(text), 'rotation_deg': page.rotation,
            'invalid_word_boxes': invalid, 'top_quarter_words': sum(w['bbox'][1] < .25 for w in words),
            'replacement_or_private_characters': unusual, 'central_ink_fraction': round(ink,6),
            'render_sha256': sha(f'{pix.width}x{pix.height}:'.encode()+pix.samples),
            'normalized_text_sha256': sha(norm.encode()) if len(norm.split()) >= 10 else None,
            'flags': flags, '_normalized_text': norm})
    doc.close()
    prepared = {'doc_id': digest[:20], 'coordinate_system': 'displayed_page_top_left_normalized',
                'pdf_sha256': digest, 'pages': pages}
    record = {'scope': scope, 'source_key': key, 'doc_id': digest[:20], 'pdf_sha256': digest,
              'bytes': len(payload), 'pages': len(pages), 'words': sum(len(p['words']) for p in pages),
              'flags': sorted({flag for p in audit_pages for flag in p['flags']})}
    return record, prepared, audit_pages


def exact_groups(records, field):
    groups = defaultdict(list)
    for row in records:
        if row.get(field):
            groups[row[field]].append(row)
    return [values for values in groups.values() if len(values) > 1]


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2))


def main():
    from tokenizers import Tokenizer
    tokenizer_file = ROOT / 'finetuning/local/classification-pilot/adapter/tokenizer.json'
    tokenizer = Tokenizer.from_file(str(tokenizer_file))
    OUT.mkdir(parents=True, exist_ok=True)
    previous = json.loads((OUT/'manifest.json').read_text()) if (OUT/'manifest.json').exists() else {}
    cache_ok = previous.get('summary',{}).get('tokenizer_sha256') == sha(tokenizer_file.read_bytes())
    cached = {(d['scope'],d['source_key'],d['pdf_sha256']):d for d in previous.get('documents',[])} if cache_ok else {}
    visual = json.loads((OUT/'visual_reviews.json').read_text()) if (OUT/'visual_reviews.json').exists() else {'reviewed_pages':[],'same_item_pairs':[]}
    mongo = [json.loads(line) for line in Path('/Users/vkhans/Downloads/folklore_archive_498.jsonl').read_text().splitlines() if line.strip()]
    mongo_keys = Counter(r['filename'] for r in mongo)
    assignments = json.loads((ROOT/'finetuning/local/prepared/split_manifest.json').read_text())['assignment']
    source_splits = defaultdict(set)
    for row in mongo:
        source_splits[row['filename']].add(assignments[row['_id']['$oid']])
    inputs = [('corpus', str(p.relative_to(BASE)), p) for p in sorted(BASE.rglob('*.pdf'))]
    benchmark = json.loads((ROOT/'config/manifest.json').read_text())['documents']
    inputs += [('benchmark', d['doc_id'], ROOT/d['pdf']) for d in benchmark]
    documents, pages, failures = [], [], []
    for scope, key, path in inputs:
        try:
            record, prepared, page_records = extract(path, scope, key)
        except Exception as exc:
            failures.append({'scope': scope, 'source_key': key, 'error': type(exc).__name__ + ': ' + str(exc)})
            continue
        record['mongo_record_count'] = mongo_keys[key] if scope == 'corpus' else 0
        record['existing_split_memberships'] = sorted(source_splits[key]) if scope == 'corpus' else []
        coordinate = {'pages': [{k:v for k,v in p.items() if k != 'text'} for p in prepared['pages']]}
        compact = json.dumps(coordinate, ensure_ascii=False, separators=(',',':'))
        pretty = json.dumps(coordinate, ensure_ascii=False, indent=2)
        lines = json.dumps(line_input(prepared['pages']), ensure_ascii=False, separators=(',',':'))
        plain = '\n\n'.join(p['text'] for p in prepared['pages'])
        old = cached.get((scope,key,record['pdf_sha256']))
        record['content_tokens_qwen3'] = dict(old['content_tokens_qwen3']) if old else {
            name: len(tokenizer.encode(value, add_special_tokens=False).ids)
            for name, value in [('pretty_coordinates',pretty),('compact_coordinates',compact),('line_word_ids',lines),('plain_text',plain)]}
        prior_line_path = OUT/'line_inputs'/scope/(record['doc_id']+'.json')
        if old and (not prior_line_path.exists() or json.loads(prior_line_path.read_text()) != line_input(prepared['pages'])):
            record['content_tokens_qwen3']['line_word_ids'] = len(tokenizer.encode(lines, add_special_tokens=False).ids)
        record['compact_coordinate_tokens_over_32768'] = record['content_tokens_qwen3']['compact_coordinates'] > 32768
        write(OUT/'prepared'/scope/(record['doc_id']+'.json'), prepared)
        write(OUT/'line_inputs'/scope/(record['doc_id']+'.json'), line_input(prepared['pages']))
        documents.append(record)
        pages.extend(page_records)
    # Shared-page groups are conservative leakage components, not semantic deduplication decisions.
    parent = list(range(len(documents)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    def join(a,b):
        parent[find(a)] = find(b)
    by_doc = defaultdict(list)
    for i,d in enumerate(documents):
        by_doc[(d['scope'],d['source_key'])].append(i)
    for group in exact_groups(documents,'pdf_sha256'):
        indices = [by_doc[(d['scope'],d['source_key'])][0] for d in group]
        for i in indices[1:]:
            join(indices[0],i)
    duplicates = {}
    for field in ['render_sha256','normalized_text_sha256']:
        # Blank-looking scans are excluded from visual duplicate grouping.
        eligible = [p for p in pages if field != 'render_sha256' or p['central_ink_fraction'] >= .001]
        groups = exact_groups(eligible, field)
        duplicates[field] = [[{k:v for k,v in p.items() if k in ['scope','source_key','page_num','page_id']} for p in g] for g in groups]
        for g in groups:
            indices = [by_doc[(p['scope'],p['source_key'])][0] for p in g]
            for i in indices[1:]:
                join(indices[0],i)
    for pair in visual['same_item_pairs']:
        indices = []
        for side in ['a','b']:
            spec = pair[side]
            index = by_doc[('corpus',spec['source_key'])][0]
            if documents[index]['pdf_sha256'] != spec['pdf_sha256']:
                raise ValueError('Visual review source hash differs; re-review source')
            indices.append(index)
        join(*indices)
    components = defaultdict(list)
    for i,d in enumerate(documents):
        components[find(i)].append(d)
    for group in components.values():
        gid = sha('\n'.join(sorted(d['scope']+':'+d['source_key'] for d in group)).encode())[:16]
        for d in group:
            d['leakage_component_id'] = gid
            d['shares_exact_content_with_benchmark'] = d['scope']=='corpus' and any(x['scope']=='benchmark' for x in group)
    # High text similarity is only a review flag: common form/context text can mislead.
    eligible = [p for p in pages if p['words'] >= 30 and p['_normalized_text']]
    near = []
    if len(eligible) > 1:
        matrix = TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),sublinear_tf=True).fit_transform(p['_normalized_text'] for p in eligible)
        similarities = cosine_similarity(matrix)
        for i in range(len(eligible)):
            for j in range(i+1,len(eligible)):
                a,b = eligible[i],eligible[j]
                score = float(similarities[i,j])
                if score < .85 or a['normalized_text_sha256']==b['normalized_text_sha256']:
                    continue
                if min(a['words'],b['words'])/max(a['words'],b['words']) < .7:
                    continue
                near.append({'a':{k:a[k] for k in ['scope','source_key','page_num']},
                             'b':{k:b[k] for k in ['scope','source_key','page_num']},'cosine':score,'status':'review_only'})
    near.sort(key=lambda x:-x['cosine'])
    corpus = [d for d in documents if d['scope']=='corpus']
    corpus_pages = [p for p in pages if p['scope']=='corpus']
    folder_counts = {}
    for folder in sorted({str(Path(d['source_key']).parent) for d in corpus}):
        ds = [d for d in corpus if str(Path(d['source_key']).parent)==folder]
        folder_counts[folder] = {'documents':len(ds),'pages':sum(d['pages'] for d in ds)}
    totals = {name:sum(d['content_tokens_qwen3'][name] for d in corpus) for name in ['pretty_coordinates','compact_coordinates','line_word_ids','plain_text']}
    summary = {'documents':len(corpus),'pages':len(corpus_pages),'folders':folder_counts,'failures':failures,
        'documents_with_zero_words':sum(d['words']==0 for d in corpus),
        'pages_without_text':sum(p['words']==0 for p in corpus_pages),
        'page_flag_counts':dict(Counter(flag for p in corpus_pages for flag in p['flags'])),
        'pdf_byte_duplicate_groups':len(exact_groups(corpus,'pdf_sha256')),
        'exact_page_groups_including_benchmark':{k:len(v) for k,v in duplicates.items()},
        'corpus_documents_with_exact_benchmark_overlap':sum(d['shares_exact_content_with_benchmark'] for d in corpus),
        'near_page_pairs_review_only':len(near),
        'exact_mongo_source_paths':sum(d['mongo_record_count']>0 for d in corpus),
        'linked_mongo_records':sum(d['mongo_record_count'] for d in corpus),
        'corpus_leakage_components':len({d['leakage_component_id'] for d in corpus}),
        'assistant_visually_reviewed_pages':len(visual['reviewed_pages']),
        'visually_confirmed_same_item_pairs':len(visual['same_item_pairs']),
        'audit_runner_sha256':sha(Path(__file__).read_bytes()),
        'representation_version':2,
        'total_content_tokens_qwen3':totals,
        'token_reduction_from_compact_to_line_ids':1-totals['line_word_ids']/totals['compact_coordinates'],
        'compact_coordinate_documents_over_32768':sum(d['compact_coordinate_tokens_over_32768'] for d in corpus),
        'tokenizer_sha256':sha(tokenizer_file.read_bytes()),
        'versions':{m:importlib.metadata.version(m) for m in ['PyMuPDF','tokenizers','scikit-learn']},
        'note':'Counts exclude prompts, schemas, reasoning and outputs. Line IDs expose line boxes, not every word box; exact word geometry remains in prepared files. Plain text has no spatial IDs. No extraction-quality or monetary-cost claim.'}
    for p in pages:
        p.pop('_normalized_text',None)
    write(OUT/'manifest.json',{'documents':documents,'summary':summary,'source_files_changed':False,'new_splits_created':False})
    write(OUT/'pages.json',pages)
    write(OUT/'duplicates.json',duplicates)
    write(OUT/'near_duplicates.json',near)
    # A balanced review queue is not a random evaluation sample or a train/test split.
    selection = []
    for folder in folder_counts:
        ds = [d for d in corpus if str(Path(d['source_key']).parent)==folder and not d['shares_exact_content_with_benchmark']]
        ds.sort(key=lambda d:(-int(d['pages']>20),-bool(d['flags']),sha(d['source_key'].encode())))
        seen = set()
        for d in ds:
            if d['leakage_component_id'] in seen:
                continue
            seen.add(d['leakage_component_id'])
            selection.append({**d,'review_status':'unreviewed','selection_purpose':'stratified_audit_review_not_evaluation'})
            if len(seen)==10:
                break
    write(OUT/'review_queue.json',selection)
    cards = []
    for i,d in enumerate(selection):
        path=BASE/d['source_key']
        with fitz.open(path) as doc:
            image=OUT/'previews'/(d['doc_id']+'.png')
            image.parent.mkdir(exist_ok=True)
            doc[0].get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(image)
        pdf='../source-candidates/'+quote(d['source_key'])
        cards.append('<article><a href="'+pdf+'"><img loading="lazy" src="previews/'+d['doc_id']+'.png"></a><h3>'+html.escape(d['source_key'])+'</h3><p>'+str(d['pages'])+' pages; '+str(d['words'])+' words</p><p>'+html.escape(', '.join(d['flags']) or 'No automatic warning')+'</p></article>')
    focused = []
    for review in visual['reviewed_pages']:
        src='../source-candidates/'+quote(review['source_key'])+'#page='+str(review['page_num']+1)
        focused.append('<article><a href="'+src+'"><img loading="lazy" src="previews/'+review['preview']+'"></a><h3>'+html.escape(review['source_key'])+' page '+str(review['page_num']+1)+'</h3><p>'+html.escape(review['category'])+'</p><p>'+html.escape(review['recommended_action'])+'</p></article>')
    (OUT/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Folklore corpus audit review</title><style>body{font:16px system-ui;margin:30px;background:#f3f4f6}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px}article{background:white;padding:18px;border-radius:12px}img{width:100%;max-height:500px;object-fit:contain}h3{overflow-wrap:anywhere;font-size:14px}</style><h1>Folklore corpus: audit review queue</h1><p>30 documents sampled across source folders. Some PDFs contain multiple items. Extraction labels have not been generated or verified. This queue is not an evaluation split. Click a scan to open its source PDF.</p><main>'+''.join(cards)+'</main><h2>Targeted page-quality reviews</h2><p>Assistant visual assessments, not human-verified extraction labels.</p><main>'+''.join(focused)+'</main>')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
