"""Run at most one model per GPU, recording failures without losing other models."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def worker(gpu, aliases):
    outcomes = []
    for alias in aliases:
        env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(gpu))
        log_path = ROOT / (alias + ".log")
        print(f"START model={alias} gpu={gpu}", flush=True)
        with log_path.open("a") as log:
            result = subprocess.run([sys.executable, str(ROOT / "run_benchmark.py"),
                "--requests", str(ROOT / "requests.json"), "--out", str(ROOT / "results-nf4"), "--model", alias],
                env=env, stdout=log, stderr=subprocess.STDOUT)
        outcome = {"model": alias, "gpu": gpu, "exit_code": result.returncode, "log": str(log_path)}
        outcomes.append(outcome)
        (ROOT / (alias + ".status.json")).write_text(json.dumps(outcome, indent=2) + "\n")
        print(json.dumps(outcome), flush=True)
    return outcomes


def main():
    # These workers run inference processes, not agent tasks.
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(worker, 0, ["phi4_mini_3_8b", "mistral_nemo_12b"]),
                   executor.submit(worker, 1, ["qwen3_8b"])]
        outcomes = sum((future.result() for future in futures), [])
    (ROOT / "launch_status.json").write_text(json.dumps(outcomes, indent=2) + "\n")
    if any(row["exit_code"] for row in outcomes):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
