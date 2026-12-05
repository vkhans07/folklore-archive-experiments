"""One-epoch offline Qwen QLoRA classification experiment; never reads test data."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import time
from collections import Counter
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', WANDB_DISABLED='true', TOKENIZERS_PARALLELISM='false')
import torch
from datasets import Dataset
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, Trainer, TrainingArguments, set_seed
import transformers.tokenization_utils as compat
from transformers import PreTrainedTokenizerBase
if not hasattr(compat, 'PreTrainedTokenizerBase'):
    compat.PreTrainedTokenizerBase = PreTrainedTokenizerBase
from lmformatenforcer import JsonSchemaParser
from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2))


class Collator:
    def __init__(self, pad):
        self.pad = pad

    def __call__(self, rows):
        size = max(len(r['input_ids']) for r in rows)
        return {key: torch.tensor([r[key] + [fill] * (size - len(r[key])) for r in rows])
                for key, fill in [('input_ids', self.pad), ('attention_mask', 0), ('labels', -100)]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline-cache', type=Path)
    ap.add_argument('--balance-genre', action='store_true')
    ap.add_argument('--root', type=Path, required=True)
    args = ap.parse_args()
    root = args.root
    data_path = root / 'dataset.json'
    data = json.loads(data_path.read_text())
    manifest = json.loads((root.parent / 'local-models/resolved_models.json').read_text())
    entry = next(x for x in manifest['models'] if x['alias'] == 'qwen3_8b')
    if torch.cuda.device_count() != 1:
        raise RuntimeError('Choose exactly one GPU')
    torch.cuda.set_per_process_memory_fraction(0.45)
    set_seed(42)
    tokenizer = AutoTokenizer.from_pretrained(entry['snapshot_path'], local_files_only=True)
    def prompt(row):
        return tokenizer.apply_chat_template([{'role': 'system', 'content': data['system']}, {'role': 'user', 'content': row['text']}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    encoded = []
    for row in data['train']:
        prefix = tokenizer(prompt(row), add_special_tokens=False)['input_ids']
        answer = tokenizer(json.dumps(row['target'], ensure_ascii=False) + tokenizer.eos_token, add_special_tokens=False)['input_ids']
        ids = prefix + answer
        if len(ids) > 4096:
            raise ValueError('Training example exceeds cap; refusing truncation')
        encoded.append({'input_ids': ids, 'attention_mask': [1] * len(ids), 'labels': [-100] * len(prefix) + answer})
    report = {'base_model': entry['id'], 'revision': entry['revision'], 'dataset_sha256': hashlib.sha256(data_path.read_bytes()).hexdigest(), 'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'train': len(encoded), 'validation': len(data['validation']), 'test_evaluated': False, 'epochs': 1, 'seed': 42, 'learning_rate': 0.0002, 'lora_rank': 8, 'lora_alpha': 16, 'input_source': data['input_source'], 'labels_provenance': data['labels_provenance'], 'native_context': True, 'thinking': False, 'max_sequence_tokens': max(len(x['input_ids']) for x in encoded), 'max_gpu_fraction': 0.45, 'status': 'started', 'versions': {p: importlib.metadata.version(p) for p in ['torch', 'transformers', 'peft', 'bitsandbytes', 'lm-format-enforcer']}}
    save(root / 'report.json', report)
    print(json.dumps(report), flush=True)
    model = AutoModelForCausalLM.from_pretrained(entry['snapshot_path'], local_files_only=True, device_map={'': 0}, dtype=torch.bfloat16, attn_implementation='sdpa', quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16))
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    model = get_peft_model(model, LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, bias='none', task_type='CAUSAL_LM', target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']))
    report['trainable_parameters'], report['total_parameters'] = model.get_nb_trainable_parameters()
    def evaluate(stage):
        model.eval()
        model.config.use_cache = True
        results = []
        for index, row in enumerate(data['validation']):
            set_seed(42 + index)
            text = prompt(row)
            ids = tokenizer(text, add_special_tokens=False, return_tensors='pt').to('cuda')
            if ids['input_ids'].shape[1] > 4096:
                raise ValueError('Validation input exceeds cap; refusing truncation')
            prefix = build_transformers_prefix_allowed_tokens_fn(tokenizer, JsonSchemaParser(data['schema']))
            started = time.monotonic()
            with torch.inference_mode():
                generated = model.generate(**ids, max_new_tokens=128, max_time=30, do_sample=False, prefix_allowed_tokens_fn=prefix, pad_token_id=tokenizer.pad_token_id)
            output = tokenizer.decode(generated[0, ids['input_ids'].shape[1]:], skip_special_tokens=True)
            try:
                prediction = json.loads(output)
                from jsonschema import validate
                validate(prediction, data['schema'])
                valid = True
            except (ValueError, __import__('jsonschema').ValidationError):
                prediction, valid = {}, False
            results.append({'record_id': row['record_id'], 'prediction': prediction, 'target': row['target'], 'schema_valid': valid, 'response': output, 'latency_seconds': time.monotonic() - started})
            if (index + 1) % 10 == 0:
                print(f'{stage} validation {index + 1}/50', flush=True)
        save(root / (stage + '_predictions.json'), results)
        from sklearn.metrics import f1_score
        metrics = {'schema_valid': sum(r['schema_valid'] for r in results), 'n': len(results)}
        for key in data['schema']['required']:
            expected = [r['target'][key] for r in results]
            predicted = [r['prediction'].get(key, '__invalid__') for r in results]
            metrics[key] = {'accuracy': sum(a == b for a, b in zip(expected, predicted)) / len(results), 'macro_f1_validation_labels': f1_score(expected, predicted, labels=sorted(set(expected)), average='macro', zero_division=0)}
        return metrics
    if args.baseline_cache:
        cache_report = json.loads((args.baseline_cache.parent / 'report.json').read_text())
        cached = json.loads(args.baseline_cache.read_text())
        if cache_report['dataset_sha256'] != report['dataset_sha256'] or cache_report['revision'] != report['revision']:
            raise ValueError('Cached baseline provenance differs')
        if len(cached) != len(data['validation']):
            raise ValueError('Cached baseline coverage differs')
        from jsonschema import validate
        for old, current in zip(cached, data['validation']):
            if old['record_id'] != current['record_id'] or old['target'] != current['target']:
                raise ValueError('Cached baseline validation identity differs')
            validate(old['prediction'], data['schema'])
        report['baseline'] = cache_report['baseline']
        report['baseline_cache_sha256'] = hashlib.sha256(args.baseline_cache.read_bytes()).hexdigest()
        report['baseline_original_runner_sha256'] = cache_report['runner_sha256']
        save(root / 'baseline_predictions.json', cached)
    else:
        with model.disable_adapter():
            report['baseline'] = evaluate('baseline')
    save(root / 'report.json', report)
    model.config.use_cache = False
    model.train()
    set_seed(42)
    report['status'] = 'training'
    report['warmup_steps'] = 3
    save(root / 'report.json', report)
    trainer_class = Trainer
    report['sampling_policy'] = 'uniform_without_replacement'
    if args.balance_genre:
        counts = Counter(row['target']['genre'] for row in data['train'])
        weights = [1 / math.sqrt(counts[row['target']['genre']]) for row in data['train']]
        class BalancedTrainer(Trainer):
            def _get_train_sampler(self, train_dataset=None):
                return torch.utils.data.WeightedRandomSampler(weights, len(weights), replacement=True, generator=torch.Generator().manual_seed(42))
        trainer_class = BalancedTrainer
        report['sampling_policy'] = 'inverse_sqrt_train_genre_frequency_with_replacement'
        sampler = torch.utils.data.WeightedRandomSampler(weights, len(weights), replacement=True, generator=torch.Generator().manual_seed(42))
        indices = list(sampler)
        report['sampling_unique_train_records'] = len(set(indices))
        report['sampling_draws'] = len(indices)
    save(root / 'report.json', report)
    trainer = trainer_class(model=model, train_dataset=Dataset.from_list(encoded), data_collator=Collator(tokenizer.pad_token_id), args=TrainingArguments(output_dir=str(root / 'trainer'), per_device_train_batch_size=1, gradient_accumulation_steps=8, num_train_epochs=1, learning_rate=2e-4, bf16=True, activation_checkpointing=True, optim='paged_adamw_8bit', logging_steps=5, save_strategy='no', report_to=[], seed=42, dataloader_num_workers=0, max_grad_norm=1.0, warmup_steps=3))
    started = time.monotonic()
    trained = trainer.train()
    if not math.isfinite(trained.training_loss):
        raise RuntimeError('Non-finite loss')
    report['training_loss'] = trained.training_loss
    report['training_seconds'] = time.monotonic() - started
    model.save_pretrained(root / 'adapter')
    tokenizer.save_pretrained(root / 'adapter')
    report['status'] = 'evaluating_adapter'
    save(root / 'report.json', report)
    report['finetuned'] = evaluate('finetuned')
    report['status'] = 'completed'
    report['peak_allocated_gpu_mib'] = torch.cuda.max_memory_allocated() / 1024 ** 2
    save(root / 'report.json', report)
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
