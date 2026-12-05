"""Offline self-hosted inference. Never receives reference annotation exports."""
import argparse
import gc
import hashlib
import importlib.metadata
import json
import os
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["WANDB_DISABLED"] = "true"

import torch
from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, StoppingCriteria, StoppingCriteriaList, set_seed
try:
    from .degeneration import repetitive_tail, repeated_annotation_objects, invalid_object_prefix
except ImportError:
    from degeneration import repetitive_tail, repeated_annotation_objects, invalid_object_prefix


class RepetitionGuard(StoppingCriteria):
    def __init__(self, prompt_length, tokenizer, strict_prefix=False):
        self.prompt_length = prompt_length
        self.tokenizer = tokenizer
        self.strict_prefix = strict_prefix
        self.prefix_checked = False
        self.reason = None
        self.triggered = False

    def __call__(self, input_ids, scores, **kwargs):
        generated = input_ids.shape[1] - self.prompt_length
        if self.strict_prefix and not self.prefix_checked:
            prefix = self.tokenizer.decode(input_ids[0, self.prompt_length:].tolist(), skip_special_tokens=True)
            if prefix.lstrip(" \t\r\n"):
                self.prefix_checked = True
                if invalid_object_prefix(prefix):
                    self.triggered = True
                    self.reason = "non_json_prefix"
        if not self.triggered and generated >= 512 and generated % 32 == 0:
            tail = input_ids[0, -min(generated, 4096):].tolist()
            self.triggered = repetitive_tail(tail)
            if not self.triggered and generated % 128 == 0:
                self.triggered = repeated_annotation_objects(self.tokenizer.decode(tail, skip_special_tokens=True))
            if self.triggered:
                self.reason = "repetition_guard"
        return torch.full((input_ids.shape[0],), self.triggered, device=input_ids.device, dtype=torch.bool)


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def render(tokenizer, task, entry):
    messages = [{"role": "system", "content": task["system"]}, {"role": "user", "content": task["user"]}]
    options = {"enable_thinking": entry["enable_thinking"]} if "enable_thinking" in entry else {}
    return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, **options)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--max-seconds", type=int, default=900)
    parser.add_argument("--repetition-guard", action="store_true")
    parser.add_argument("--strict-json-prefix-guard", action="store_true")
    args = parser.parse_args()
    runner_sha256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    guard_sha256 = hashlib.sha256(Path(__file__).with_name("degeneration.py").read_bytes()).hexdigest()
    manifest = json.loads((args.root / "resolved_models.json").read_text())
    entry = next(m for m in manifest["models"] if m["alias"] == args.model)
    requests = json.loads(args.requests.read_text())
    tasks = sorted(requests["tasks"], key=lambda t: (len(t["user"]), t["target"]))
    tokenizer_options = {"fix_mistral_regex": True} if entry["id"].startswith("mistralai/") else {}
    tokenizer = AutoTokenizer.from_pretrained(entry["snapshot_path"], local_files_only=True, trust_remote_code=False, **tokenizer_options)
    preflight = []
    for task in tasks:
        text = render(tokenizer, task, entry)
        tokens = tokenizer(text, add_special_tokens=False)["input_ids"]
        limit = entry["context_limit"]
        if len(tokens) >= limit:
            raise ValueError(f"Full input exceeds context; refusing truncation: {task['doc_id']}")
        preflight.append({"doc_id": task["doc_id"], "target": task["target"], "input_tokens": len(tokens),
                          "effective_output_cap": min(requests["max_new_tokens"], limit - len(tokens))})
    save(args.out / entry["alias"] / "preflight.json", {"model": entry, "tasks": preflight})
    print(json.dumps({"model": entry["alias"], "preflight": preflight}), flush=True)
    if args.preflight:
        return
    if torch.cuda.device_count() != 1:
        raise RuntimeError("Select one GPU through CUDA_VISIBLE_DEVICES")
    if not entry["weights_downloaded"]:
        raise ValueError("Download the pinned weights first")
    set_seed(42)
    config = AutoConfig.from_pretrained(entry["snapshot_path"], local_files_only=True, trust_remote_code=False)
    if entry.get("long_context_rope"):
        config.rope_parameters = {**config.rope_parameters, **entry["long_context_rope"]}
        config.max_position_embeddings = entry["context_limit"]
    load_started = time.monotonic()
    model = AutoModelForCausalLM.from_pretrained(
        entry["snapshot_path"], config=config, local_files_only=True, trust_remote_code=False,
        device_map={"": 0}, dtype=torch.bfloat16, attn_implementation="sdpa",
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16),
    ).eval()
    load_seconds = time.monotonic() - load_started
    for task, size in zip(tasks, preflight):
        directory = args.out / entry["alias"] / task["target"] / Path(task["doc_id"]).stem
        record_path = directory / "run.json"
        identity = hashlib.sha256(json.dumps({"task": task, "entry": entry, "runner_sha256": runner_sha256, "guard_sha256": guard_sha256,
            "output_cap": size["effective_output_cap"], "max_seconds": args.max_seconds, "repetition_guard": args.repetition_guard,
            "strict_json_prefix_guard": args.strict_json_prefix_guard}, sort_keys=True).encode()).hexdigest()
        if record_path.exists():
            prior = json.loads(record_path.read_text())
            if prior.get("identity") != identity:
                raise ValueError("Run identity changed; choose a fresh output directory")
            if prior.get("request_completed"):
                print("RESUMED " + str(directory), flush=True)
                continue
        directory.mkdir(parents=True, exist_ok=True)
        save(directory / "request.json", task)
        record = {k: v for k, v in task.items() if k not in ("system", "user")}
        record.update({"identity": identity, "model_alias": entry["alias"], "requested_model": entry["id"],
            "revision": entry["revision"], "provider": "self_hosted_transformers", "condition": "zero_shot",
            "quantization": "NF4_double_quant", "compute_dtype": "bfloat16", "attention": "sdpa",
            "load_seconds": load_seconds, "request_completed": False, "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "input_tokens": size["input_tokens"], "max_new_tokens": size["effective_output_cap"],
            "max_seconds": args.max_seconds, "seed": 42, "do_sample": False,
            "repetition_guard": args.repetition_guard,
            "strict_json_prefix_guard": args.strict_json_prefix_guard,
            "repetition_guard_version": 2 if args.repetition_guard else None,
            "runner_sha256": runner_sha256, "guard_sha256": guard_sha256,
            "chat_template_sha256": hashlib.sha256(str(tokenizer.chat_template).encode()).hexdigest(),
            "tokenizer_options": tokenizer_options, "context_limit": entry["context_limit"],
            "long_context_rope": entry.get("long_context_rope"),
            "versions": {p: importlib.metadata.version(p) for p in ["torch", "transformers", "bitsandbytes"]},
            "gpu": torch.cuda.get_device_name(0)})
        save(record_path, record)
        print("START " + str(directory), flush=True)
        started = time.monotonic()
        try:
            rendered = render(tokenizer, task, entry)
            encoded = tokenizer(rendered, return_tensors="pt", add_special_tokens=False).to("cuda:0")
            guard = RepetitionGuard(encoded["input_ids"].shape[1], tokenizer, args.strict_json_prefix_guard)
            torch.cuda.reset_peak_memory_stats()
            with torch.inference_mode():
                output = model.generate(**encoded, do_sample=False, num_beams=1,
                    max_new_tokens=size["effective_output_cap"], max_time=args.max_seconds,
                    stopping_criteria=StoppingCriteriaList([guard]) if args.repetition_guard or args.strict_json_prefix_guard else None,
                    pad_token_id=tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id)
            torch.cuda.synchronize()
            continuation = output[0, encoded["input_ids"].shape[1]:]
            text = tokenizer.decode(continuation, skip_special_tokens=True)
            (directory / "response.txt").write_text(text)
            eos = model.generation_config.eos_token_id
            eos_ids = eos if isinstance(eos, list) else [eos]
            ended = bool(len(continuation) and continuation[-1].item() in eos_ids)
            elapsed = time.monotonic() - started
            finish = "eos" if ended else guard.reason if guard.triggered else "max_tokens" if len(continuation) >= size["effective_output_cap"] else "time_limit"
            record.update({"request_completed": True, "output_tokens": len(continuation),
                "latency_seconds": round(elapsed, 3), "finish_reason": finish, "truncated": not ended,
                "peak_allocated_gpu_mib": torch.cuda.max_memory_allocated() / 1024 ** 2})
            del output, continuation, encoded
        except Exception as exc:
            record.update({"error_type": type(exc).__name__, "error_message": str(exc),
                           "latency_seconds": round(time.monotonic() - started, 3), "truncated": False})
            (directory / "error.txt").write_text(traceback.format_exc())
        save(record_path, record)
        print(json.dumps({k: record.get(k) for k in ["model_alias", "target", "doc_id", "request_completed", "finish_reason", "output_tokens", "latency_seconds", "error_message"]}), flush=True)
        gc.collect()
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
