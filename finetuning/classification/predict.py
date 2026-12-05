"""Classify a new text file using a saved pilot adapter and pinned local base."""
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
from jsonschema import validate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--adapter', type=Path, required=True)
    parser.add_argument('--base-snapshot', type=Path, required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    spec = json.loads((args.adapter / 'task_spec.json').read_text())
    if args.base_snapshot.resolve().name != spec['revision']:
        raise ValueError('Supply the pinned model snapshot listed in task_spec.json')
    if torch.cuda.device_count() != 1:
        raise RuntimeError('Select one GPU through CUDA_VISIBLE_DEVICES')
    torch.cuda.set_per_process_memory_fraction(0.45)
    tokenizer = AutoTokenizer.from_pretrained(args.base_snapshot, local_files_only=True)
    prompt = tokenizer.apply_chat_template([{'role': 'system', 'content': spec['system']}, {'role': 'user', 'content': args.input.read_text()}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    encoded = tokenizer(prompt, add_special_tokens=False, return_tensors='pt').to('cuda')
    if encoded['input_ids'].shape[1] > 4096:
        raise ValueError('Input exceeds pilot context limit; refusing truncation')
    base = AutoModelForCausalLM.from_pretrained(args.base_snapshot, local_files_only=True, device_map={'': 0}, dtype=torch.bfloat16, attn_implementation='sdpa', quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16))
    base = prepare_model_for_kbit_training(base, use_gradient_checkpointing=False)
    model = PeftModel.from_pretrained(base, args.adapter, is_trainable=False).eval()
    prefix = build_transformers_prefix_allowed_tokens_fn(tokenizer, JsonSchemaParser(spec['schema']))
    with torch.inference_mode():
        output = model.generate(**encoded, max_new_tokens=128, max_time=30, do_sample=False, prefix_allowed_tokens_fn=prefix, pad_token_id=tokenizer.pad_token_id)
    raw = tokenizer.decode(output[0, encoded['input_ids'].shape[1]:], skip_special_tokens=True)
    prediction = json.loads(raw)
    validate(prediction, spec['schema'])
    result = {'prediction': prediction, 'base_model': spec['base_model'], 'revision': spec['revision'], 'adapter_sha256': hashlib.sha256((args.adapter / 'adapter_model.safetensors').read_bytes()).hexdigest()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print('Saved ' + str(args.output))


if __name__ == '__main__':
    main()
