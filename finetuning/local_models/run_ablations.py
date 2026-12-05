"""Qwen native-context, sampled, thinking/precision/grammar/word-ID pilot."""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TOKENIZERS_PARALLELISM='false')
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, set_seed
# LMFE 0.11.3 imports this class from its pre-Transformers-5 location.
import transformers.tokenization_utils as tokenization_compat
from transformers import PreTrainedTokenizerBase
if not hasattr(tokenization_compat, 'PreTrainedTokenizerBase'):
    tokenization_compat.PreTrainedTokenizerBase = PreTrainedTokenizerBase
from lmformatenforcer import JsonSchemaParser
from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn


try:
    from .schema_compat import compatible_schema
except ImportError:
    from schema_compat import compatible_schema


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--precision', choices=['nf4', 'bf16'], required=True)
    ap.add_argument('--condition')
    ap.add_argument('--target', choices=['archive', 'regions'])
    ap.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    args = ap.parse_args()
    root = args.root
    bundle = json.loads((root / 'ablations-thinking/requests.json').read_text())
    entry = next(x for x in json.loads((root / 'resolved_models.json').read_text())['models'] if x['alias'] == 'qwen3_8b')
    tok = AutoTokenizer.from_pretrained(entry['snapshot_path'], local_files_only=True)
    opts = {}
    if args.precision == 'nf4':
        opts['quantization_config'] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(entry['snapshot_path'], local_files_only=True, dtype=torch.bfloat16, device_map={'': 0}, attn_implementation='sdpa', **opts).eval()
    conditions = [('A_off_nf4', False, False, bundle['tasks']), ('B_think_nf4', True, False, bundle['tasks'])] if args.precision == 'nf4' else [('C_think_bf16', True, False, bundle['tasks']), ('D_think_bf16_schema', True, True, bundle['tasks']), ('E_think_bf16_wordids', True, True, [bundle['word_id_task']])]
    eos = model.generation_config.eos_token_id
    eos_ids = eos if isinstance(eos, list) else [eos]
    close = tok.convert_tokens_to_ids('</think>')
    recipe = dict(do_sample=True, temperature=0.6, top_p=0.95, top_k=20, min_p=0.0, pad_token_id=tok.pad_token_id)
    for condition, thinking, constrained, tasks in conditions:
        if args.condition and args.condition != condition:
            continue
        for task in tasks:
            if args.target and args.target != task['target']:
                continue
            dest = root / 'ablations-thinking/results' / condition / task['target'] / Path(task['doc_id']).stem
            dest.mkdir(parents=True, exist_ok=True)
            if (dest / 'run.json').exists():
                continue
            record = {'condition': condition, 'target': task['target'], 'doc_id': task['doc_id'], 'precision': args.precision, 'thinking': thinking, 'constrained': constrained, 'seed': 42, 'sampling': recipe, 'revision': entry['revision'], 'native_context': True, 'representation': task.get('representation', 'raw_coordinates'), 'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'request_sha256': hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest(), 'reasoning_cap': 8192, 'answer_cap': 8192, 'stage_max_seconds': 300}
            print('START ' + condition + ' ' + task['target'], flush=True)
            start = time.monotonic()
            try:
                set_seed(42)
                prompt = tok.apply_chat_template([{'role': 'system', 'content': task['system']}, {'role': 'user', 'content': task['user']}], tokenize=False, add_generation_prompt=True, enable_thinking=thinking)
                ids = tok(prompt, add_special_tokens=False, return_tensors='pt')['input_ids'].to('cuda')
                record['input_tokens'] = ids.shape[1]
                if ids.shape[1] + 16384 > model.config.max_position_embeddings:
                    raise ValueError('Native context budget exceeded; refusing input truncation')
                torch.cuda.reset_peak_memory_stats()
                with torch.inference_mode():
                    if thinking:
                        thought = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), max_new_tokens=8192, max_time=300, eos_token_id=[*eos_ids, close], **recipe)
                        reason = thought[0, ids.shape[1]:]
                        record['reasoning_tokens'] = len(reason)
                        (dest / 'reasoning.txt').write_text(tok.decode(reason, skip_special_tokens=False))
                        if thought[0, -1].item() != close:
                            record['finish_reason'] = 'reasoning_budget_or_early_eos'
                            raise RuntimeError('Thinking did not reach natural closing token')
                        ids = thought
                    kwargs = {}
                    if constrained:
                        kwargs['prefix_allowed_tokens_fn'] = build_transformers_prefix_allowed_tokens_fn(tok, JsonSchemaParser(compatible_schema(task['schema'])))
                    answer = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), max_new_tokens=8192, max_time=300, **recipe, **kwargs)
                    output = answer[0, ids.shape[1]:]
                ended = output[-1].item() in eos_ids
                record.update(finish_reason='eos' if ended else 'answer_budget', truncated=not ended, output_tokens=len(output), request_completed=True)
                (dest / 'response.txt').write_text(tok.decode(output, skip_special_tokens=True))
            except Exception as exc:
                record.update(error=str(exc), request_completed=False, truncated=True)
            record['latency_seconds'] = round(time.monotonic() - start, 3)
            record['peak_allocated_gpu_mib'] = torch.cuda.max_memory_allocated() / 1024**2
            (dest / 'run.json').write_text(json.dumps(record, indent=2))
            print(json.dumps(record), flush=True)
            torch.cuda.empty_cache()


if __name__ == '__main__':
    main()
