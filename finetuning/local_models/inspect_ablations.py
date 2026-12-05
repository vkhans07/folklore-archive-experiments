"""Print run metadata only (never document text or model reasoning)."""
import json
from pathlib import Path
root = Path(__file__).resolve().parent / 'ablations-thinking'
for p in sorted((root / 'results').glob('*/*/*/run.json')):
    r = json.loads(p.read_text())
    print(json.dumps({k: r.get(k) for k in ['condition', 'target', 'finish_reason', 'reasoning_tokens', 'output_tokens', 'latency_seconds', 'error']}))
for log in ['nf4.log', 'bf16.log']:
    lines = (root / log).read_text().splitlines()
    starts = [x for x in lines if x.startswith('START ')]
    print(log, starts[-1:] or lines[-1:])
