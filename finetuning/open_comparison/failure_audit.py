"""Audit merged-role errors using frozen word spans, preserving all source labels."""
import json
from collections import Counter
from pathlib import Path
from folklore_eval.common import manifest
from folklore_eval.references import load_references
from folklore_eval.evaluate import _word_label_memberships
from finetuning.distillation.audit_32b import direct_memberships, mapped, metrics, summarize, IDENTIFIERS


def main():
    root = Path('finetuning/local/distillation-v1')
    bundle = json.loads((root / 'bundle.json').read_text())
    refs, flags, _ = load_references(manifest(), {
        doc['doc_id']: doc['prepared'] for doc in bundle['benchmark']
    })
    documents = []
    rows = []
    confusion = Counter()
    omissions = Counter()
    false_labels = Counter()
    per_label = {}
    missed_cases = []
    for doc in bundle['benchmark']:
        did = doc['doc_id']
        alias = 'qwen3_32b_8k' if 'Vietnam' in did else 'qwen3_32b'
        folder = root / 'student' / alias / 'benchmark' / did
        spans = json.loads((folder / 'spans.json').read_text())['annotations']
        gold = mapped(_word_label_memberships(refs[did], doc['prepared']['pages']), True)
        pred = mapped(direct_memberships(spans), True)
        teacher = mapped(direct_memberships(json.loads(
            (root / 'teacher/benchmark/line' / did / 'spans.json').read_text()
        )['annotations']), True)
        words = {(page['page_num'], i): word['text']
                 for page in doc['prepared']['pages'] for i, word in enumerate(page['words'])}
        predicted_words = {(p, w) for p, w, _ in pred}
        wrong_role = {(p, w, label) for p, w, label in gold-pred if (p, w) in predicted_words}
        absent = (gold-pred)-wrong_role
        for p, w, label in wrong_role:
            for pp, ww, other in pred:
                if (p, w) == (pp, ww):
                    confusion[label, other] += 1
        omissions.update(label for _, _, label in absent)
        false_labels.update(label for _, _, label in pred-gold)
        for label in {label for _, _, label in gold | pred}:
            reference_set, predicted_set = per_label.setdefault(label, (set(), set()))
            reference_set.update((did, p, w) for p, w, l in gold if l == label)
            predicted_set.update((did, p, w) for p, w, l in pred if l == label)
        for region in refs[did]:
            target = mapped(_word_label_memberships([region], doc['prepared']['pages']), True)
            missing = target-pred
            if missing:
                missed_cases.append({
                    'doc_id': did, 'label': region['label'], 'page': region['page_num'],
                    'reference_words': len(target), 'missing_words': len(missing),
                    'teacher_missing_words': len(target-teacher),
                    'source_excerpt': ' '.join(words[p, w] for p, w, _ in sorted(missing))[:500],
                })
        rows.append((did, gold, pred))
        documents.append({'doc_id': did, **metrics(gold, pred),
                          'wrong_role_fn': len(wrong_role), 'unselected_fn': len(absent),
                          'teacher': metrics(gold, teacher),
                          'unique_predicted_words': len(predicted_words)})
    result = {
        'scope': 'Five previously used development PDFs. Original references preserved. Source excerpts private.',
        'aggregate': summarize(rows), 'documents': documents,
        'per_label': {label: metrics(a, b) for label, (a, b) in per_label.items()},
        'confusions_nonexclusive': [{'reference': a, 'predicted': b, 'count': n}
                                   for (a, b), n in confusion.most_common()],
        'unselected_by_label': dict(omissions), 'false_positive_by_label': dict(false_labels),
        'wrong_role_fn': sum(doc['wrong_role_fn'] for doc in documents),
        'unselected_fn': sum(doc['unselected_fn'] for doc in documents),
        'reference_flags': flags,
        'missed_regions': sorted(missed_cases, key=lambda row: -row['missing_words']),
    }
    result['macro_document_f1'] = sum(doc['f1'] for doc in documents) / len(documents)
    result['leave_one_document_out_sensitivity'] = []
    for removed in documents:
        remaining = [row for row in documents if row['doc_id'] != removed['doc_id']]
        tp = sum(row['tp'] for row in remaining)
        fp = sum(row['fp'] for row in remaining)
        fn = sum(row['fn'] for row in remaining)
        result['leave_one_document_out_sensitivity'].append({
            'removed': removed['doc_id'], 'f1': 2 * tp / (2 * tp + fp + fn)
        })
    output = Path('finetuning/local/open-model-comparison-v1/robust-audit')
    output.mkdir(exist_ok=True)
    (output / 'qwen_merged_errors.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k not in ['missed_regions', 'reference_flags']}, indent=2))


if __name__ == '__main__':
    main()
