"""TF-IDF controls on the exact same train/validation inputs as QLoRA."""
from collections import Counter
import json
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, classification_report
from .prepare import OUT


def main():
    data = json.loads((OUT / 'dataset.json').read_text())
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    train = vectorizer.fit_transform(r['text'] for r in data['train'])
    val = vectorizer.transform(r['text'] for r in data['validation'])
    result = {'input_source': data['input_source'], 'test_evaluated': False, 'metrics': {}}
    for field in data['schema']['required']:
        y_train = [r['target'][field] for r in data['train']]
        y_val = [r['target'][field] for r in data['validation']]
        classifier = LogisticRegression(max_iter=2000, random_state=0)
        classifier.fit(train, y_train)
        prediction = classifier.predict(val)
        majority = Counter(y_train).most_common(1)[0][0]
        result['metrics'][field] = {'accuracy': accuracy_score(y_val, prediction),
            'macro_f1_validation_labels': f1_score(y_val, prediction, labels=sorted(set(y_val)), average='macro', zero_division=0),
            'majority_accuracy': sum(y == majority for y in y_val) / len(y_val),
            'unseen_validation_labels': sorted(set(y_val) - set(y_train)),
            'per_class': classification_report(y_val, prediction, output_dict=True, zero_division=0)}
        (OUT / ('tfidf_' + field + '_predictions.json')).write_text(json.dumps([{'record_id': r['record_id'], 'target': y, 'prediction': p} for r, y, p in zip(data['validation'], y_val, prediction)], indent=2))
    (OUT / 'tfidf_metrics.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != 'per_class'} for k, v in result['metrics'].items()}, indent=2))


if __name__ == '__main__':
    main()
