"""Resume unfinished cases with a failure-only repetition guard, retaining EOS runs."""
import json
import argparse
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", default=["qwen3_8b", "mistral_nemo_12b"])
    parser.add_argument("--gpu", default="0")
    parser.add_argument("--strict-json-prefix-guard", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    bundle = json.loads((root / "requests.json").read_text())
    for alias in args.models:
        pending = []
        retained = []
        archived = []
        for task in bundle["tasks"]:
            path = root / "results-nf4" / alias / task["target"] / Path(task["doc_id"]).stem / "run.json"
            record = json.loads(path.read_text()) if path.exists() else {}
            guarded = root / "results-nf4-guarded" / alias / task["target"] / Path(task["doc_id"]).stem
            guard_record_path = guarded / "run.json"
            guard_record = json.loads(guard_record_path.read_text()) if guard_record_path.exists() else {}
            if guard_record.get("request_completed"):
                retained.append({"target": task["target"], "doc_id": task["doc_id"], "condition": "completed_guarded"})
                continue
            # Completion is an inference event, not a validation-quality filter.
            if record.get("request_completed") and record.get("finish_reason") == "eos":
                retained.append({"target": task["target"], "doc_id": task["doc_id"]})
            else:
                if guarded.exists():
                    destination = root / "guarded-prior-attempts" / alias / task["target"] / Path(task["doc_id"]).stem / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    guarded.rename(destination)
                    archived.append(str(destination))
                pending.append(task)
        request_path = root / (alias + "-pending-guarded.json")
        request_path.write_text(json.dumps({**bundle, "tasks": pending}, ensure_ascii=False, indent=2) + "\n")
        continuation = {"model": alias, "retained_completed": retained, "pending": len(pending), "archived_incomplete": archived}
        print(json.dumps(continuation), flush=True)
        with (root / "continuation-audit.jsonl").open("a") as audit:
            audit.write(json.dumps(continuation) + "\n")
        if not pending:
            continue
        with (root / (alias + "-guarded.log")).open("w") as log:
            command = [sys.executable, str(root / "run_benchmark.py"), "--model", alias,
                "--requests", str(request_path), "--out", str(root / "results-nf4-guarded"), "--repetition-guard"]
            if args.strict_json_prefix_guard:
                command.append("--strict-json-prefix-guard")
            result = subprocess.run(command,
                env=dict(os.environ, CUDA_VISIBLE_DEVICES=args.gpu), stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError("Guarded worker failed for " + alias)


if __name__ == "__main__":
    main()
