"""Reload the saved adapter and reproduce three stored validation predictions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TOKENIZERS_PARALLELISM='false')
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from peft import PeftModel, prepare_model_for_kbit_training
import transformers.tokenization_utils as compat
from transformers import PreTrainedTokenizerBase
if not hasattr(compat, 'PreTrainedTokenizerBase'):
    compat.PreTrainedTokenizerBase = PreTrainedTokenizerBase
from lmformatenforcer import JsonSchemaParser
from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
from safetensors.torch import load_file


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    args = ap.parse_args()
    root = args.root
    report = json.loads((root / 'report.json').read_text())
    if report['status'] != 'completed':
        raise ValueError('Training/evaluation has not completed')
    data = json.loads((root / 'dataset.json').read_text())
    saved = json.loads((root / 'finetuned_predictions.json').read_text())
    manifest = json.loads((root.parent / 'local-models/resolved_models.json').read_text())
    entry = next(x for x in manifest['models'] if x['alias'] == 'qwen3_8b')
    if entry['revision'] != report['revision']:
        raise ValueError('Pinned base revision differs')
    weights_path = root / 'adapter/adapter_model.safetensors'
    weights = load_file(weights_path)
    updated = sum(bool(torch.count_nonzero(value)) for key, value in weights.items() if 'lora_B' in key)
    if not updated:
        raise ValueError('All LoRA B matrices are still zero')
    del weights
    torch.cuda.set_per_process_memory_fraction(0.45)
    tokenizer = AutoTokenizer.from_pretrained(entry['snapshot_path'], local_files_only=True)
    base = AutoModelForCausalLM.from_pretrained(entry['snapshot_path'], local_files_only=True, device_map={'': 0}, dtype=torch.bfloat16, attn_implementation='sdpa', quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16))
    base = prepare_model_for_kbit_training(base, use_gradient_checkpointing=False)
    model = PeftModel.from_pretrained(base, root / 'adapter', is_trainable=False).eval()
    checks = []
    for i in [0, 24, 49]:
        row = data['validation'][i]
        prompt = tokenizer.apply_chat_template([{'role': 'system', 'content': data['system']}, {'role': 'user', 'content': row['text']}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        ids = tokenizer(prompt, add_special_tokens=False, return_tensors='pt').to('cuda')
        prefix = build_transformers_prefix_allowed_tokens_fn(tokenizer, JsonSchemaParser(data['schema']))
        with torch.inference_mode():
            generated = model.generate(**ids, max_new_tokens=128, max_time=30, do_sample=False, prefix_allowed_tokens_fn=prefix, pad_token_id=tokenizer.pad_token_id)
        text = tokenizer.decode(generated[0, ids['input_ids'].shape[1]:], skip_special_tokens=True)
        match = json.loads(text) == saved[i]['prediction']
        checks.append({'record_id': row['record_id'], 'prediction_reproduced': match, 'raw_response_identical': text == saved[i]['response']})
        if not match:
            raise ValueError('Reloaded adapter prediction differs')
    result = {'status': 'passed', 'nonzero_lora_B_matrices': updated, 'adapter_sha256': hashlib.sha256(weights_path.read_bytes()).hexdigest(), 'checks': checks, 'test_evaluated': False}
    (root / 'reload_verification.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
