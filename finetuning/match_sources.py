"""Find renamed source candidates by OCR overlap; never assign aliases automatically."""
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata
import fitz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from .pipeline import HERE, load_records, write_json


def tokens(text):
    return re.findall(r'\w+', unicodedata.normalize('NFKC', text).casefold())


def shingles(words):
    return {tuple(words[i:i+6]) for i in range(max(0, len(words)-5))}


def main():
    base = HERE / 'local/source-candidates'
    sources = []
    invalid = []
    for path in sorted(base.rglob('*.pdf')):
        try:
            with fitz.open(path) as pdf:
                text = '\n'.join(p.get_text() for p in pdf)
                pages = len(pdf)
            if text.strip():
                ts = tokens(text)
                sources.append({'key': str(path.relative_to(base)), 'text': text, 'tokens': ts, 'counts': Counter(ts), 'shingles': shingles(ts), 'pages': pages})
            else:
                invalid.append({'key': str(path.relative_to(base)), 'reason': 'no_text_layer'})
        except Exception as exc:
            invalid.append({'key': str(path.relative_to(base)), 'reason': type(exc).__name__})
    rows = load_records(Path('/Users/vkhans/Downloads/folklore_archive_498.jsonl'))
    vectorizer = TfidfVectorizer(analyzer='char_wb', ngram_range=(3,5), sublinear_tf=True)
    matrix = vectorizer.fit_transform(s['text'] for s in sources)
    scores = cosine_similarity(vectorizer.transform(r['cleaned_full_text'] for r in rows), matrix)
    results = []
    for row, sims in zip(rows, scores):
        ts = tokens(row['cleaned_full_text'])
        count = Counter(ts)
        grams = shingles(ts)
        candidates = []
        for index in sims.argsort()[-3:][::-1]:
            source = sources[index]
            candidates.append({'key': source['key'], 'cosine': float(sims[index]),
                'word_recall': sum((count & source['counts']).values()) / max(1,len(ts)),
                'sixgram_recall': len(grams & source['shingles']) / max(1,len(grams)), 'pages': source['pages']})
        results.append({'mongo_filename': row['filename'], 'cleaned_word_count': len(ts), 'candidates': candidates})
    report = {'text_layer_sources': len(sources), 'invalid_or_empty': invalid, 'records': results,
        'policy': 'Candidate retrieval only. No filenames changed, no training examples emitted. Review source identity and split grouping before accepting aliases.'}
    write_json(HERE / 'local/source-audit/content_matches.json', report)
    strong = [r for r in results if r['candidates'][0]['sixgram_recall'] >= 0.5 and r['candidates'][0]['word_recall'] >= 0.8]
    renamed = [r for r in strong if r['mongo_filename'] != r['candidates'][0]['key']]
    print(json.dumps({'sources': len(sources), 'no_text_or_invalid': len(invalid), 'strong_candidates': len(strong), 'strong_renamed_candidates': len(renamed), 'renamed_examples': renamed[:5]}, indent=2))


if __name__ == '__main__':
    main()
