"""Score frozen local predictions and estimate generation costs on development PDFs."""
import json
from pathlib import Path
from folklore_eval.common import manifest
from folklore_eval.references import load_references
from folklore_eval.evaluate import _word_label_memberships
from finetuning.distillation.audit_32b import direct_memberships, mapped, summarize, IDENTIFIERS

ROOT = Path('finetuning/local/open-model-comparison-v1')
SOURCE = Path('finetuning/local/distillation-v1')
TEACHER_F1 = 0.971193
TEACHER_USD_PER_1000_PAGES = 19.978125


def main():
    bundle = json.loads((SOURCE / 'bundle.json').read_text())
    documents = bundle['benchmark']
    references, _, _ = load_references(
        manifest(), {doc['doc_id']: doc['prepared'] for doc in documents}
    )
    models = {
        alias: ROOT / alias for alias in [
            'deepseek_r1_14b', 'deepseek_r1_32b',
            'deepseek_r1_14b_reasoning', 'deepseek_r1_32b_reasoning',
        ]
    }
    models['historical_qwen3_32b'] = SOURCE / 'student' / 'qwen3_32b'
    results = {}
    pages = sum(len(doc['prepared']['pages']) for doc in documents)
    for alias, directory in models.items():
        if not (directory / 'report.json').exists():
            continue
        rows = []
        seconds = 0
        valid = 0
        for doc in documents:
            prediction = directory / 'benchmark' / doc['doc_id']
            if alias == 'historical_qwen3_32b' and 'Vietnam' in doc['doc_id']:
                prediction = SOURCE / 'student/qwen3_32b_8k/benchmark' / doc['doc_id']
            run = json.loads((prediction / 'run.json').read_text())
            seconds += run['latency_seconds']
            ok = run['structural_evidence_valid']
            valid += ok
            predicted = set()
            if ok:
                spans = json.loads((prediction / 'spans.json').read_text())
                predicted = mapped(direct_memberships(spans['annotations']), True)
            reference = mapped(_word_label_memberships(
                references[doc['doc_id']], doc['prepared']['pages']), True)
            rows.append((doc['doc_id'], reference, predicted))
        score = summarize(rows)
        cost = seconds / 3600 * 1000 / pages
        loss = (TEACHER_F1 - score['f1']) * 100
        savings = TEACHER_USD_PER_1000_PAGES - cost
        results[alias] = {
            'role': score,
            'identifier': summarize([
                (doc, {(p, w) for p, w, label in reference if label in IDENTIFIERS},
                 {(p, w) for p, w, label in predicted if label in IDENTIFIERS})
                for doc, reference, predicted in rows
            ]),
            'valid': valid, 'documents': len(rows), 'pages': pages, 'seconds': seconds,
            'usd_per_1000_pages_at_1_gpu_usd_hour': cost,
            'quality_loss_vs_teacher_pp': loss,
            'saved_usd_per_1000_pages_vs_historical_teacher': savings,
            'f1_pp_lost_per_dollar_saved_per_1000_pages': loss / savings if savings > 0 else None,
            'break_even_gpu_usd_hour_vs_teacher': TEACHER_USD_PER_1000_PAGES / cost,
        }
    (ROOT / 'scores.json').write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
