"""Freeze the existing benchmark inputs/prompts into an inference-only bundle."""
import argparse
import json
from pathlib import Path

from folklore_eval.common import OUTPUT, ROOT, file_sha, manifest, read_json, sha, write_json
from folklore_eval.predict import prompt_data, prompt_fingerprint, prompt_lock_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "finetuning/local/open_models/requests.json")
    args = parser.parse_args()
    tasks = []
    for target, version in (("archive", "archive_v3"), ("regions", "regions_v4")):
        prompt, _ = prompt_data(target, version)
        fingerprint = prompt_fingerprint(target, version)
        lock = read_json(ROOT / "config" / prompt_lock_file(target, version))
        if any(lock.get(k) != v for k, v in fingerprint.items()):
            raise ValueError("Frozen prompt mismatch")
        for doc in manifest():
            input_path = OUTPUT / "inputs" / (Path(doc["doc_id"]).stem + ".json")
            prepared = read_json(input_path)
            if prepared["pdf_sha256"] != file_sha(ROOT / doc["pdf"]):
                raise ValueError("Prepared PDF hash mismatch")
            original = input_path.read_text()
            user = json.dumps(prepared, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if json.loads(user) != json.loads(original):
                raise ValueError("Lossless compaction changed input content")
            tasks.append({"target": target, "prompt_version": version, "doc_id": doc["doc_id"],
                          "source_pdf": doc["pdf"], "page_count": len(prepared["pages"]),
                          "system": prompt, "user": user, "input_sha256": sha(user),
                          "original_input_sha256": sha(original), "input_serialization": "lossless_compact_json",
                          "pdf_sha256": prepared["pdf_sha256"], **fingerprint})
    write_json(args.out, {"condition": "zero_shot", "tasks": tasks,
                         "reference_annotations_included": False,
                         "max_new_tokens": 16384,
                         "note": "Same full prepared input values and frozen prompts; only JSON whitespace compacted. 16k output cap vs current paid-run default 65k. No input truncation or JSON repair."})
    print(json.dumps({"tasks": len(tasks), "out": str(args.out), "sha256": file_sha(args.out)}))


if __name__ == "__main__":
    main()
