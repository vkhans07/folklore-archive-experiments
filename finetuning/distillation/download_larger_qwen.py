"""Resolve and download publisher safetensors; no archive data leaves Rask."""
import os,json
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='0',HF_HUB_DISABLE_TELEMETRY='1')
from huggingface_hub import HfApi,snapshot_download
root=Path(__file__).resolve().parent
manifest=root.parent/'local-models/resolved_models.json'
resolved=json.loads(manifest.read_text())
for size in [14,32]:
 alias=f'qwen3_{size}b';prior=next((x for x in resolved['models'] if x['alias']==alias),None)
 info=HfApi().model_info(f'Qwen/Qwen3-{size}B',revision=prior['revision'] if prior else None)
 path=snapshot_download(info.id,revision=info.sha,allow_patterns=['*.json','*.safetensors','*.model','LICENSE*'],max_workers=4)
 row={'alias':alias,'id':info.id,'revision':info.sha,'snapshot_path':path,'weights_downloaded':True}
 resolved['models']=[x for x in resolved['models'] if x['alias']!=alias]+[row]
 manifest.write_text(json.dumps(resolved,indent=2));print(json.dumps(row),flush=True)
