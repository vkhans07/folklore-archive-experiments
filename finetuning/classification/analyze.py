"""Recompute paired metrics and class-level changes from saved predictions."""
from collections import Counter
import argparse
import hashlib
import json
import math
from sklearn.metrics import classification_report, f1_score
from jsonschema import validate
from .prepare import OUT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=__import__('pathlib').Path, default=OUT)
    root = parser.parse_args().out
    data = json.loads((root / 'dataset.json').read_text())
    report = json.loads((root / 'report.json').read_text())
    if report['dataset_sha256'] != hashlib.sha256((root / 'dataset.json').read_bytes()).hexdigest():
        raise ValueError('Dataset hash differs')
    stages = {s: json.loads((root / (s + '_predictions.json')).read_text()) for s in ['baseline', 'finetuned']}
    analysis = {'n': len(data['validation']), 'test_evaluated': False, 'fields': {}}
    for stage, rows in stages.items():
        if len(rows) != len(data['validation']):
            raise ValueError('Prediction coverage differs')
        for prediction, gold in zip(rows, data['validation']):
            if prediction['record_id'] != gold['record_id'] or prediction['target'] != gold['target']:
                raise ValueError('Prediction identity differs')
            validate(prediction['prediction'], data['schema'])
    for field in data['schema']['required']:
        expected = [r['target'][field] for r in data['validation']]
        predictions = {s: [r['prediction'][field] for r in rows] for s, rows in stages.items()}
        result = {'training_class_support': dict(Counter(r['target'][field] for r in data['train'])), 'validation_class_support': dict(Counter(expected))}
        correct = {}
        for stage, predicted in predictions.items():
            correct[stage] = [a == b for a,b in zip(expected,predicted)]
            accuracy = sum(correct[stage]) / len(expected)
            f1 = f1_score(expected, predicted, labels=sorted(set(expected)), average='macro', zero_division=0)
            if not math.isclose(accuracy, report[stage][field]['accuracy']) or not math.isclose(f1, report[stage][field]['macro_f1_validation_labels']):
                raise ValueError('Saved report metric differs from recomputed metric')
            result[stage] = {'accuracy': accuracy, 'macro_f1_validation_labels': f1, 'predicted_counts': dict(Counter(predicted)), 'per_class': classification_report(expected,predicted,labels=sorted(set(expected)),output_dict=True,zero_division=0)}
        result['paired'] = dict(Counter(('correct' if b else 'wrong') + '_to_' + ('correct' if a else 'wrong') for b,a in zip(correct['baseline'],correct['finetuned'])))
        analysis['fields'][field] = result
    (root / 'paired_analysis.json').write_text(json.dumps(analysis,indent=2))
    print(json.dumps({f: {'paired': r['paired'], 'baseline_predictions': r['baseline']['predicted_counts'], 'finetuned_predictions': r['finetuned']['predicted_counts']} for f,r in analysis['fields'].items()},indent=2))


if __name__ == '__main__':
    main()
