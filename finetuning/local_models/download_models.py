"""Download publisher weights without sending benchmark text to any service."""
import argparse
import json
import os
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "0"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
from huggingface_hub import HfApi, snapshot_download


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--weights", action="store_true")
    parser.add_argument("--model")
    args = parser.parse_args()
    config = json.loads((args.root / "models.json").read_text())
    manifest_path = args.root / "resolved_models.json"
    resolved = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"models": []}
    by_alias = {m["alias"]: m for m in resolved["models"]}
    for entry in config["models"]:
        if args.model and entry["alias"] != args.model:
            continue
        prior = by_alias.get(entry["alias"])
        if prior and prior["id"] != entry["id"]:
            raise ValueError("Model ID changed; use a fresh manifest")
        info = HfApi().model_info(entry["id"], revision=prior["revision"] if prior else entry.get("revision"), files_metadata=True)
        if info.gated:
            raise ValueError("Model requires gated access: " + entry["id"])
        patterns = ["*.json", "*.model", "*.tiktoken", "*.md", "LICENSE*"]
        if args.weights:
            patterns.append("*.safetensors")
        snapshot = snapshot_download(entry["id"], revision=info.sha, allow_patterns=patterns, max_workers=4)
        row = {**entry, "revision": info.sha, "snapshot_path": snapshot,
               "weights_downloaded": args.weights or (prior or {}).get("weights_downloaded", False),
               "safetensor_bytes": sum((f.size or 0) for f in info.siblings if f.rfilename.endswith(".safetensors"))}
        by_alias[entry["alias"]] = row
        resolved["models"] = list(by_alias.values())
        manifest_path.write_text(json.dumps(resolved, indent=2) + "\n")
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
