"""Normalize keyword-map serialization only, preserving raw teacher responses."""
import hashlib
import json
import re
from .prepare import OUT
from finetuning.distillation.prepare import save
from finetuning.distillation.protocol import validate_spans


def main():
    bundle = json.loads((OUT / 'bundle.json').read_text())
    recovered = []
    for doc in bundle['corpus']:
        source = OUT / 'teacher/corpus/line' / doc['doc_id']
        if not (source / 'run.json').exists():
            continue
        run = json.loads((source / 'run.json').read_text())
        if run.get('error_type') != 'JSONDecodeError':
            continue
        raw = (source / 'response.txt').read_text()
        if not raw.startswith('{:annotations '):
            continue
        normalized = re.sub(r':(annotations|label|first_word_id|last_word_id)\s+', r'"\1":', raw)
        try:
            spans, predictions = validate_spans(normalized, doc['prepared'], bundle['labels'])
        except (ValueError, TypeError):
            continue
        destination = OUT / 'normalized_teacher' / doc['doc_id']
        save(destination / 'spans.json', spans)
        save(destination / 'predictions.json', predictions)
        save(destination / 'run.json', {
            **run, 'structural_evidence_valid': True,
            'annotation_count': len(spans['annotations']),
            'serialization_normalized': True,
            'normalization': 'EDN-style known keyword keys converted to JSON object keys only',
            'raw_response_sha256': hashlib.sha256(raw.encode()).hexdigest(),
            'original_structural_evidence_valid': False,
        })
        recovered.append(doc['doc_id'])
    save(OUT / 'serialization_recovery.json', {'recovered': recovered, 'new_model_calls': 0})
    print(json.dumps({'recovered': len(recovered), 'new_model_calls': 0}))


if __name__ == '__main__':
    main()
