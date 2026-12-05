"""Strictly score ablations locally; reference labels never reach inference."""
import json
from pathlib import Path
from folklore_eval.common import OUTPUT, manifest, read_json
from folklore_eval.evaluate import score_document
from folklore_eval.references import load_references
from folklore_eval.validation import parse_archive_response, parse_response
from .prepare_ablations import ROOT, OUT, convert_spans


def main():
    bundle = read_json(OUT / 'requests.json')
    docs = manifest()
    prepared = {d['doc_id']: read_json(OUTPUT / 'inputs' / (Path(d['doc_id']).stem + '.json')) for d in docs}
    refs, _, _ = load_references(docs, prepared)
    labels = read_json(ROOT / 'config/labels_regions_v4.json')['labels']
    archive_schema = read_json(ROOT / 'config/archive.schema.json')
    rows = []
    for path in sorted((OUT / 'results').glob('*/*/*/run.json')):
        row = read_json(path)
        raw = (path.parent / 'response.txt').read_text() if (path.parent / 'response.txt').exists() else ''
        p = prepared[row['doc_id']]
        try:
            if row['representation'] == 'word_ids':
                from jsonschema import validate
                value = json.loads(raw)
                validate(value, bundle['word_id_task']['schema'])
                raw = json.dumps(convert_spans(value, p))
            if row['target'] == 'archive':
                parsed, errors, valid = parse_archive_response(raw, archive_schema, p['source_pdf'])
            else:
                parsed, errors, valid = parse_response(raw, labels, len(p['pages']))
        except Exception as exc:
            parsed, errors, valid = None, [str(exc)], False
        if row.get('truncated'):
            parsed = None
            errors.append('Generation truncated')
        row.update(schema_compliant=parsed is not None, validation_errors=errors, json_parsed=valid)
        if row['target'] == 'regions':
            row.update(score_document(refs[row['doc_id']], parsed['annotations'] if parsed else [], p['pages']))
        if parsed:
            (path.parent / 'predictions.json').write_text(json.dumps(parsed, indent=2))
        rows.append(row)
    (OUT / 'scores.json').write_text(json.dumps(rows, indent=2))
    for r in rows:
        print(r['condition'], r['target'], r['schema_compliant'], 'wordF1', round(r.get('word_label_f1', 0), 4), 'boxF1', round(r.get('box_f1', 0), 4), r['validation_errors'][:2])


if __name__ == '__main__':
    main()
