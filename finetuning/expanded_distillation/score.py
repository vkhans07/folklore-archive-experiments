"""Score expanded-student predictions locally against development and silver labels."""
import json
from pathlib import Path
from folklore_eval.common import manifest
from folklore_eval.references import load_references
from folklore_eval.evaluate import _word_label_memberships
from finetuning.distillation.audit_32b import direct_memberships, mapped, summarize, metrics, IDENTIFIERS
from finetuning.distillation.protocol import validate_spans
from .prepare import OUT


def predictions(directory, document, labels):
    run = json.loads((directory / 'run.json').read_text())
    selected = set()
    if run['structural_evidence_valid']:
        spans = json.loads((directory / 'spans.json').read_text())
        validate_spans(json.dumps(spans), document['prepared'], labels)
        selected = mapped(direct_memberships(spans['annotations']), True)
    return run, selected


def main():
    bundle = json.loads((OUT / 'bundle.json').read_text())
    data = json.loads((OUT / 'student_dataset.json').read_text())
    references, _, _ = load_references(manifest(), {
        doc['doc_id']: doc['prepared'] for doc in bundle['benchmark']
    })
    directory = OUT / 'student/distilled32'
    rows = []
    identifiers = []
    per_document = []
    for doc in bundle['benchmark']:
        did = doc['doc_id']
        run, selected = predictions(directory / 'benchmark' / did, doc, bundle['labels'])
        reference = mapped(_word_label_memberships(
            references[did], doc['prepared']['pages']), True)
        rows.append((did, reference, selected))
        identifiers.append((
            did,
            {(p, w) for p, w, label in reference if label in IDENTIFIERS},
            {(p, w) for p, w, label in selected if label in IDENTIFIERS},
        ))
        per_document.append({**run, 'role': metrics(reference, selected)})
    silver = []
    silver_valid = 0
    for item in data['validation']:
        doc = item['document']
        run, selected = predictions(
            directory / 'silver_validation' / doc['doc_id'], doc, bundle['labels'])
        reference = mapped(direct_memberships(item['target']['annotations']), True)
        silver.append((doc['doc_id'], reference, selected))
        silver_valid += run['structural_evidence_valid']
    result = {
        'benchmark': summarize(rows),
        'benchmark_valid': sum(row['structural_evidence_valid'] for row in per_document),
        'macro_document_f1': sum(row['role']['f1'] for row in per_document) / len(per_document),
        'names_addresses': summarize(identifiers), 'per_document': per_document,
        'silver_validation': summarize(silver), 'silver_valid': silver_valid,
        'silver_completed': len(silver), 'silver_expected': len(data['validation']),
        'note': 'Previously used development benchmark and generated-label validation. Independent review candidates remain unscored.',
    }
    (OUT / 'student32_scores.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
