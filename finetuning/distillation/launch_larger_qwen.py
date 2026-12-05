"""Launch one offline inference job per available GPU after its download completes."""
import json,os,subprocess,time
from pathlib import Path
root=Path(__file__).resolve().parent
launched={}
for attempt in range(120):
 entries=json.loads((root.parent/'local-models/resolved_models.json').read_text())['models']
 for gpu,size in [(0,14),(1,32)]:
  alias=f'qwen3_{size}b'
  if alias in launched or not any(e['alias']==alias and e.get('weights_downloaded') for e in entries):continue
  used=int(subprocess.check_output(['nvidia-smi',f'--id={gpu}','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())
  if used>100:raise RuntimeError(f'GPU {gpu} is occupied; refusing to launch')
  env={**os.environ,'CUDA_VISIBLE_DEVICES':str(gpu),'HF_HOME':str(root.parent/'cache/huggingface')}
  cmd=[str(root.parent/'.venv/bin/python'),str(root/'student.py'),'--root',str(root),'--mode','base','--model',alias,'--output-name',alias,'--max-seconds','600']
  with (root/f'{alias}.log').open('w') as log:
   p=subprocess.Popen(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  launched[alias]={'pid':p.pid,'gpu':gpu,'command':cmd};(root/'larger_launches.json').write_text(json.dumps(launched,indent=2));print(alias,p.pid,flush=True)
 if len(launched)==2:break
 time.sleep(30)
else:raise TimeoutError('Model downloads did not finish within one hour')
