"""Bounded two-GPU Kimi load and generation check using native Transformers."""
import json
import os
import time
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

root = Path('/e1/home/vkhans/folklore-training')
output = root / 'open-model-comparison-v1'
entry = json.loads((output / 'kimi_linear_48b.json').read_text())
for device in range(2):
    torch.cuda.set_per_process_memory_fraction(.68, device)
    if torch.cuda.mem_get_info(device)[0] < 32 * 1024**3:
        raise RuntimeError('Insufficient shared GPU headroom for this preflight')
started = time.monotonic()
model = AutoModelForCausalLM.from_pretrained(
    entry['snapshot_path'], local_files_only=True, trust_remote_code=False,
    dtype=torch.bfloat16, device_map='auto',
    max_memory={0: '27GiB', 1: '27GiB', 'cpu': '100GiB'},

)
report = {'model': entry, 'quantization': 'BF16 with CPU offload', 'load_seconds': time.monotonic() - started,
          'device_map': {k: str(v) for k, v in model.hf_device_map.items()}}
(output / 'kimi-two-gpu-load.json').write_text(json.dumps(report, indent=2))
tokenizer = AutoTokenizer.from_pretrained(entry['snapshot_path'], local_files_only=True)
inputs = tokenizer.apply_chat_template(
    [{'role': 'user', 'content': 'Return exactly this JSON object: {"ready":true}'}],
    tokenize=True, add_generation_prompt=True, return_tensors='pt', return_dict=True,
).to(model.get_input_embeddings().weight.device)
started = time.monotonic()
with torch.inference_mode():
    generated = model.generate(**inputs, max_new_tokens=64, max_time=60, do_sample=False)
report.update(generation_seconds=time.monotonic()-started,
              response=tokenizer.decode(generated[0, inputs['input_ids'].shape[1]:], skip_special_tokens=True))
(output / 'kimi-two-gpu-preflight.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report), flush=True)
