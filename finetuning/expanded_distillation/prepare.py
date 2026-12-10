"""Expand the frozen teacher pool while preserving held-out source reservations."""
import hashlib
import json
from pathlib import Path
from tokenizers import Tokenizer
from finetuning.corpus_audit import line_input
from finetuning.distillation.prepare import save

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / 'finetuning/local'
OUT = LOCAL / 'distillation-expanded-v1'


def main():
    if (OUT / 'bundle.json').exists():
        raise FileExistsError('Expanded bundle already frozen')
    source = LOCAL / 'distillation-v1'
    bundle = json.loads((source / 'bundle.json').read_text())
    manifest = json.loads((LOCAL / 'corpus-audit/manifest.json').read_text())
    reserved = json.loads((LOCAL / 'reserved_review_sources.json').read_text())
    tokenizer = Tokenizer.from_file(str(LOCAL / 'classification-pilot/adapter/tokenizer.json'))
    documents = [doc for doc in manifest['documents'] if doc['scope'] == 'corpus']
    forbidden = {doc['leakage_component_id'] for doc in documents
                 if doc['pages'] > 5 or doc['shares_exact_content_with_benchmark']}
    excluded = []
    candidates = []
    seen = set()
    for doc in sorted(documents, key=lambda row: row['source_key']):
        component = doc['leakage_component_id']
        reason = None
        if component in reserved['source_components'] or doc['pdf_sha256'] in reserved['pdf_sha256']:
            reason = 'reserved_review'
        elif component in forbidden:
            reason = 'benchmark_overlap_or_large_bundle_component'
        elif doc['flags'] or doc['words'] < 50:
            reason = 'source_quality'
        elif doc['pdf_sha256'] in seen:
            reason = 'duplicate_pdf'
        if reason:
            excluded.append({'doc_id': doc['doc_id'], 'reason': reason})
            continue
        prepared = json.loads((LOCAL / 'corpus-audit/prepared/corpus' / (doc['doc_id'] + '.json')).read_text())
        user = json.dumps(line_input(prepared['pages']), ensure_ascii=False, separators=(',', ':'))
        count = len(tokenizer.encode(bundle['span_system'] + '\n' + user, add_special_tokens=False).ids)
        if count > 10000:
            excluded.append({'doc_id': doc['doc_id'], 'reason': 'training_context_budget'})
            continue
        seen.add(doc['pdf_sha256'])
        candidates.append({'doc_id': doc['doc_id'], 'source_key': doc['source_key'],
                           'folder': str(Path(doc['source_key']).parent), 'prepared': prepared,
                           'line_user': user, 'pdf_sha256': doc['pdf_sha256'],
                           'component_id': component, 'input_tokens_qwen_estimate': count})
    # Round-robin source folders, shortest first within each folder, to stretch the budget.
    folders = sorted({doc['folder'] for doc in candidates})
    queues = [[doc for doc in sorted(candidates, key=lambda row: (row['input_tokens_qwen_estimate'], row['doc_id']))
               if doc['folder'] == folder] for folder in folders]
    ordered = []
    while any(queues):
        for queue in queues:
            if queue:
                ordered.append(queue.pop(0))
    bundle.update(corpus=ordered, corpus_selection='All eligible accessible sources; round-robin folders, shortest first; reserved review, benchmark overlap, large bundle, duplicate and source-quality exclusions')
    save(OUT / 'bundle.json', bundle)
    save(OUT / 'preparation.json', {'eligible': len(ordered), 'excluded': excluded,
                                  'source_bundle_sha256': hashlib.sha256((source/'bundle.json').read_bytes()).hexdigest(),
                                  'teacher_cap_usd_cumulative': json.loads((source/'budget.json').read_text())['cap_usd']})
    save(OUT / 'benchmark_gate.json', json.loads((source/'benchmark_gate.json').read_text()))
    (OUT / 'budget.json').symlink_to(source / 'budget.json')
    (OUT / 'teacher.lock').symlink_to(source / 'teacher.lock')
    (OUT / 'teacher/benchmark').parent.mkdir(parents=True, exist_ok=True)
    (OUT / 'teacher/benchmark').symlink_to(source / 'teacher/benchmark', target_is_directory=True)
    reused = 0
    for doc in ordered:
        previous = source / 'teacher/corpus/line' / doc['doc_id']
        if previous.exists():
            destination = OUT / 'teacher/corpus/line' / doc['doc_id']
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.symlink_to(previous, target_is_directory=True)
            reused += 1
    print(json.dumps({'eligible': len(ordered), 'reused_teacher_outputs': reused, 'excluded': len(excluded)}))


if __name__ == '__main__':
    main()
