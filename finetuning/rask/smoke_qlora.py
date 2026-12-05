"""Offline CUDA / NF4 / PEFT / Trainer smoke test with random local weights.

No archive data, pretrained model downloads, model hub login, or tracking upload.
Success validates training machinery, not the quality or memory needs of an 8B model.
"""
import argparse
import gc
import importlib.metadata
import json
import math
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["WANDB_DISABLED"] = "true"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import bitsandbytes as bnb
import torch
from datasets import Dataset
from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training
from transformers import (
    AutoModelForCausalLM, BitsAndBytesConfig, LlamaConfig, LlamaForCausalLM,
    Trainer, TrainingArguments, default_data_collator, set_seed,
)
from trl import SFTConfig, SFTTrainer  # Verify the real SFT entry points import.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--gpu", type=int, default=0, help="Visible GPU index; only this GPU is used")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable")
    if torch.cuda.device_count() != 1 or args.gpu != 0:
        raise RuntimeError("Select exactly one GPU with CUDA_VISIBLE_DEVICES, e.g. CUDA_VISIBLE_DEVICES=0")
    torch.cuda.set_device(args.gpu)
    if not torch.cuda.is_bf16_supported():
        raise RuntimeError("Selected GPU does not support BF16")
    set_seed(42)
    base_dir = args.out / "random-base"
    config = LlamaConfig(vocab_size=128, hidden_size=128, intermediate_size=256,
                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                         max_position_embeddings=256, bos_token_id=1, eos_token_id=2,
                         pad_token_id=0, use_cache=False)
    base = LlamaForCausalLM(config)
    base.save_pretrained(base_dir)
    del base
    quantization = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                     bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)

    def load_base():
        return AutoModelForCausalLM.from_pretrained(
            base_dir, local_files_only=True, quantization_config=quantization,
            device_map={"": args.gpu}, dtype=torch.bfloat16,
        )

    model = load_base()
    quantized_layers = sum(isinstance(module, bnb.nn.Linear4bit) for module in model.modules())
    if not quantized_layers:
        raise RuntimeError("Model did not load with 4-bit linear layers")
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    model = get_peft_model(model, LoraConfig(
        r=4, lora_alpha=8, lora_dropout=0.0, bias="none", task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    ))
    trainable, total = model.get_nb_trainable_parameters()
    if not 0 < trainable < total:
        raise RuntimeError("LoRA trainable parameter selection failed")
    if any(param.requires_grad for name, param in model.named_parameters() if "lora_" not in name):
        raise RuntimeError("Base model parameters were not frozen")
    before = {name: param.detach().cpu().clone() for name, param in model.named_parameters() if param.requires_grad}
    ids = torch.randint(3, 128, (16, 32)).tolist()
    dataset = Dataset.from_dict({"input_ids": ids, "attention_mask": [[1] * 32 for _ in ids], "labels": ids})
    trainer = Trainer(
        model=model, train_dataset=dataset, data_collator=default_data_collator,
        args=TrainingArguments(
            output_dir=str(args.out / "trainer"), per_device_train_batch_size=2,
            max_steps=3, learning_rate=1e-3, bf16=True, activation_checkpointing=True,
            optim="paged_adamw_8bit", logging_steps=1, save_strategy="no",
            report_to=[], seed=42, dataloader_num_workers=0,
        ),
    )
    trained = trainer.train()
    torch.cuda.synchronize()
    if not math.isfinite(trained.training_loss):
        raise RuntimeError("Non-finite training loss")
    changed = sum(not torch.equal(before[name], param.detach().cpu()) for name, param in model.named_parameters() if name in before)
    if not changed:
        raise RuntimeError("Training did not update any adapters")
    adapter_dir = args.out / "adapter"
    model.save_pretrained(adapter_dir)
    sample = torch.tensor([ids[0]], device=f"cuda:{args.gpu}")
    model.eval()
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
        reference = model(sample).logits.detach().float().cpu()
    peak_mb = torch.cuda.max_memory_allocated() / 1024 ** 2
    del trainer, model, before
    gc.collect()
    torch.cuda.empty_cache()
    reload_base = prepare_model_for_kbit_training(load_base(), use_gradient_checkpointing=False)
    reloaded = PeftModel.from_pretrained(reload_base, adapter_dir, is_trainable=False)
    reloaded.eval()
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
        restored = reloaded(sample).logits.detach().float().cpu()
        generated = reloaded.generate(sample, max_new_tokens=4, do_sample=False, pad_token_id=0)
    # Both paths use k-bit preparation so embedding/lm_head dtypes agree.
    max_error = (reference - restored).abs().max().item()
    if not torch.allclose(reference, restored, atol=1e-5, rtol=1e-4):
        raise RuntimeError(f"Adapter reload changed logits: max absolute error {max_error}")
    report = {
        "status": "passed", "utc_time": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(), "cuda_runtime": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(args.gpu), "visible_gpu_count": torch.cuda.device_count(),
        "bf16_supported": True, "nf4_linear_layers": quantized_layers,
        "trainable_parameters": trainable, "total_parameters": total,
        "updated_adapter_tensors": changed, "steps": trained.global_step,
        "training_loss": trained.training_loss, "peak_allocated_gpu_mib": peak_mb,
        "adapter_reload_max_logit_error": max_error, "generated_tokens": generated.shape[1] - sample.shape[1],
        "synthetic_only": True, "pretrained_downloads": False, "tracking_enabled": False,
        "versions": {name: importlib.metadata.version(name) for name in [
            "torch", "transformers", "peft", "accelerate", "bitsandbytes", "datasets", "trl", "safetensors"
        ]},
        "driver_gpus": subprocess.check_output([
            "nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"
        ], text=True).splitlines(),
    }
    (args.out / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
