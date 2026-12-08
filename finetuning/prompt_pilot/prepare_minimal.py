"""Freeze an old-prompt/minimal-merge control; no new labels or examples."""
import json,re
from pathlib import Path
from .prepare import SOURCE,OUT,digest

def main():
    dest=OUT.parent/'prompt-minimal-v1';dest.mkdir(exist_ok=True)
    if (dest/'requests.json').exists():raise FileExistsError('Minimal control is already frozen')
    source=json.loads((SOURCE/'bundle.json').read_text());data=json.loads((OUT/'requests.json').read_text());system=source['span_system']
    system=re.sub(r'^- collector_annotation:.*$', '- analysis: '+data['labels']['analysis'],system,flags=re.M)
    system=re.sub(r'^- informant_explanation:.*\n?', '',system,flags=re.M)
    if '- collector_annotation:' in system or '- informant_explanation:' in system:raise ValueError('Old roles remain')
    data.update(system=system,demonstrations=[],conditions=['minimal_merged_zero'],demo_tokens_approximate=0,demo_selection='none; old prompt preserved except merging the two analysis definitions',parent_requests_sha256=digest(OUT/'requests.json'))
    (dest/'requests.json').write_text(json.dumps(data,ensure_ascii=False,indent=2));print(dest)
if __name__=='__main__':main()
