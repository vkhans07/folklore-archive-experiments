"""Freeze source-selected challenge cases and score the trained adapter by mode."""
import argparse
import json
from pathlib import Path
from collections import defaultdict

from finetuning.corpus_audit import line_input
from finetuning.distillation.prepare import save
from finetuning.distillation import gemini_teacher
from .prepare import LOCAL, OUT
from .score import predictions, direct_memberships, mapped, summarize, metrics

SUITE = LOCAL / 'mode-suite-v1'
MODES = {
    'Bounded narrative or joke (predicted easier)': [
        '66e43ee43cc56f475462', 'ff7bbe8d7f94aa120689', '4960d379845287ad6098'],
    'Practice or language performance (predicted harder)': [
        '45747b1acdd85b289cc5', 'e2d9f7617158b2651fd8', 'de8925081d5d117b3247'],
}

def read(path):
    return json.loads(path.read_text())

def prepare():
    pool = read(OUT / 'bundle.json')
    exclusion = {r['doc_id']: r['reason'] for r in read(OUT / 'preparation.json')['excluded']}
    inventory = {d['doc_id']: d for d in read(LOCAL / 'corpus-audit/manifest.json')['documents'] if d['scope']=='corpus'}
    reserved = read(LOCAL / 'reserved_review_sources.json')
    blocked = set(reserved['source_components']) | {d['component_id'] for d in pool['corpus']}
    hashes = set(reserved['pdf_sha256']) | {d['pdf_sha256'] for d in pool['corpus'] + pool['benchmark']}
    docs = []
    for ids in MODES.values():
        for did in ids:
            d = inventory[did]
            component = d['leakage_component_id']
            if exclusion.get(did) != 'training_context_budget' or component in blocked or d['pdf_sha256'] in hashes:
                raise ValueError('Ineligible source ' + did)
            blocked.add(component)
            hashes.add(d['pdf_sha256'])
            prepared = read(LOCAL / 'corpus-audit/prepared/corpus' / (did+'.json'))
            docs.append(dict(doc_id=did, source_key=d['source_key'], component_id=component,
                             pdf_sha256=d['pdf_sha256'], prepared=prepared,
                             line_user=json.dumps(line_input(prepared['pages']), ensure_ascii=False,separators=(',',':'))))
    SUITE.mkdir(exist_ok=False)
    save(SUITE/'modes.json', MODES)
    save(SUITE/'bundle.json', {**pool,'benchmark':docs,'corpus':docs})
    save(SUITE/'student_dataset.json', {'validation':[]})
    for name in ['budget.json','teacher.lock','benchmark_gate.json']:
        (SUITE/name).symlink_to((OUT/name).resolve())

def score():
    bundle = read(SUITE/'bundle.json')
    groups = defaultdict(list)
    details = []
    for doc in bundle['benchmark']:
        did = doc['doc_id']
        directory = SUITE/'teacher/corpus/line'/did
        teacher = read(directory/'run.json')
        if not teacher.get('structural_evidence_valid'):
            raise ValueError('Missing valid teacher reference for '+did)
        ref = mapped(direct_memberships(read(directory/'spans.json')['annotations']),True)
        run, prediction = predictions(SUITE/'student/distilled32/benchmark'/did,doc,bundle['labels'])
        mode = next(name for name, ids in read(SUITE/'modes.json').items() if did in ids)
        groups[mode].append((did,ref,prediction))
        details.append(dict(doc_id=did,mode=mode,valid=run['structural_evidence_valid'],**metrics(ref,prediction)))
    save(SUITE/'scores.json',dict(per_document=details,by_mode={m:summarize(r) for m,r in groups.items()}))

if __name__=='__main__':
    import sys
    action=sys.argv.pop(1)
    if action=='teacher':
        gemini_teacher.OUT=SUITE
        gemini_teacher.main()
    elif action=='prepare':
        prepare()
    elif action=='score':
        score()
    else:
        raise SystemExit('Expected prepare, teacher or score')
