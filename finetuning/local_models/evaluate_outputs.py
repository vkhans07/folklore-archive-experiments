"""Score self-hosted outputs with the existing strict validators and region scorer."""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from folklore_eval.common import OUTPUT, ROOT, file_sha, manifest, read_json, sha, write_json
from folklore_eval.evaluate import render_overlays, score_document
from folklore_eval.matching import prf
from folklore_eval.predict import prompt_data, prompt_fingerprint
from folklore_eval.references import load_references
from folklore_eval.validation import parse_archive_response, parse_response


def aggregate(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[(row["model_alias"], row["target"], row.get("requested_model"))].append(row)
    summaries = []
    for (alias, target, model), group in sorted(groups.items()):
        completed = [r for r in group if r.get("request_completed")]
        result = {"model_alias": alias, "requested_model": model, "target": target,
                  "documents": len(group), "completed": len(completed),
                  "json_parsed": sum(r.get("json_parsed", False) for r in group),
                  "schema_compliant": sum(r.get("schema_compliant", False) for r in group),
                  "truncated": sum(r.get("truncated", False) for r in group),
                  "finish_reasons": dict(Counter(r.get("finish_reason", "unknown") for r in group)),
                  "failure_reasons": dict(Counter(r.get("failure_reason", "none") for r in group)),
                  "guarded_run_count": sum(bool(r.get("repetition_guard")) for r in group),
                  "total_latency_seconds": sum(r.get("latency_seconds") or 0 for r in group),
                  "source": group[0]["source"], "phase": group[0].get("phase", "evaluation")}
        if target == "regions" and completed:
            for prefix in ("word_label", "box", "text"):
                tp, fp, fn = (sum(r.get(prefix + "_" + field, 0) for r in completed) for field in ("tp", "fp", "fn"))
                precision, recall, f1 = prf(tp, tp + fp, tp + fn)
                result.update({prefix + "_precision": precision, prefix + "_recall": recall, prefix + "_f1": f1})
            tp = sum(r.get("box_tp", 0) for r in completed)
            pred = sum(r.get("prediction_count", 0) for r in completed)
            ref = sum(r.get("reference_count", 0) for r in completed)
            result["strict_box_f1_without_containment_exemptions"] = prf(tp, pred, ref)[2]
            result["reference_regions"] = ref
        summaries.append(result)
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=ROOT / "finetuning/local/open_models/results-nf4")
    parser.add_argument("--out", type=Path, default=ROOT / "finetuning/local/open_models/evaluation")
    parser.add_argument("--guarded-runs", type=Path, default=ROOT / "finetuning/local/open_models/results-nf4-guarded")
    parser.add_argument("--overlays", action="store_true")
    args = parser.parse_args()
    models = read_json(Path(__file__).with_name("models.json"))["models"]
    model_by_alias = {m["alias"]: m for m in models}
    docs = manifest()
    prepared = {d["doc_id"]: read_json(OUTPUT / "inputs" / (Path(d["doc_id"]).stem + ".json")) for d in docs}
    refs, flags, audit = load_references(docs, prepared)
    integrity = read_json(ROOT / "config/integrity.json")
    for doc in docs:
        if len(refs[doc["doc_id"]]) != integrity["expected_counts"][doc["doc_id"]]:
            raise ValueError("Reference integrity mismatch")
    rows = []
    format_diagnostics = []
    selected_paths = {tuple(p.relative_to(args.runs).parts[:3]): p for p in args.runs.glob("*/*/*/run.json")}
    superseded = []
    for path in args.guarded_runs.glob("*/*/*/run.json"):
        key = tuple(path.relative_to(args.guarded_runs).parts[:3])
        if key in selected_paths:
            superseded.append({"model": key[0], "target": key[1], "document": key[2],
                               "initial_run": str(selected_paths[key]), "final_guarded_run": str(path)})
        selected_paths[key] = path
    for path in sorted(selected_paths.values()):
        run = read_json(path)
        expected_model = model_by_alias[run["model_alias"]]
        if run["requested_model"] != expected_model["id"] or run["revision"] != expected_model["revision"]:
            raise ValueError("Output model identity differs from the pinned experiment")
        target, doc_id = run["target"], run["doc_id"]
        version = "archive_v3" if target == "archive" else "regions_v4"
        _, contract = prompt_data(target, version)
        fingerprint = prompt_fingerprint(target, version)
        if any(run.get(k) != v for k, v in fingerprint.items()):
            raise ValueError("Local output prompt fingerprint differs")
        input_file = OUTPUT / "inputs" / (Path(doc_id).stem + ".json")
        compact = json.dumps(prepared[doc_id], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if run["original_input_sha256"] != file_sha(input_file) or run["input_sha256"] != sha(compact):
            raise ValueError("Local input differs from benchmark")
        raw = (path.parent / "response.txt").read_text() if (path.parent / "response.txt").exists() else ""
        if target == "archive":
            parsed, errors, valid_json = parse_archive_response(raw, contract, prepared[doc_id]["source_pdf"])
        else:
            parsed, errors, valid_json = parse_response(raw, contract, len(prepared[doc_id]["pages"]))
        if run.get("truncated"):
            parsed = None
            errors.append("Generation truncated: " + str(run.get("finish_reason")))
        fences = list(re.finditer(r"```(?:json)?\s*\n(.*?)\n```", raw, flags=re.DOTALL | re.IGNORECASE))
        fence = fences[0] if len(fences) == 1 and raw.count("```") == 2 else None
        if fence and not run.get("truncated"):
            inner = fence.group(1)
            if target == "archive":
                unwrapped, inner_errors, inner_json = parse_archive_response(inner, contract, prepared[doc_id]["source_pdf"])
            else:
                unwrapped, inner_errors, inner_json = parse_response(inner, contract, len(prepared[doc_id]["pages"]))
            diagnostic = {"model_alias": run["model_alias"], "target": target, "doc_id": doc_id,
                          "wrapper": "single_markdown_fenced_block", "schema_valid_without_fence": unwrapped is not None,
                          "surrounding_prose_chars": len(raw[:fence.start()].strip()) + len(raw[fence.end():].strip()),
                          "remaining_errors": inner_errors, "included_in_primary_scores": False}
            if target == "regions" and unwrapped is not None:
                diagnostic["region_metrics_without_fence"] = score_document(refs[doc_id], unwrapped["annotations"], prepared[doc_id]["pages"])
            format_diagnostics.append(diagnostic)
        row = {**run, "source": "self_hosted_nf4_guarded" if run.get("repetition_guard") else "self_hosted_nf4", "run_path": str(path), "json_parsed": valid_json,
               "schema_compliant": parsed is not None, "validation_errors": errors}
        row["failure_reason"] = (run.get("error_type", "incomplete") if not run.get("request_completed") else
                                 run.get("finish_reason", "truncated") if run.get("truncated") else
                                 "invalid_json" if not valid_json else "invalid_schema" if parsed is None else "none")
        if target == "regions" and run.get("request_completed"):
            row.update(score_document(refs[doc_id], parsed["annotations"] if parsed else [], prepared[doc_id]["pages"]))
            if args.overlays:
                doc = next(d for d in docs if d["doc_id"] == doc_id)
                render_overlays(doc, refs[doc_id], parsed["annotations"] if parsed else [],
                                args.out / "overlays" / run["model_alias"] / Path(doc_id).stem)
        write_json(path.parent / "validation.json", {"json_parsed": valid_json, "schema_compliant": parsed is not None, "errors": errors})
        if parsed is not None:
            write_json(path.parent / ("predictions.json" if target == "regions" else "archive.json"), parsed)
        rows.append(row)
    # Re-score existing region API runs without modifying their saved artifacts.
    public = {}
    for path in (OUTPUT / "runs/regions_v4").glob("*/*/*/*/run.json"):
        run = read_json(path)
        fingerprint = prompt_fingerprint("regions", "regions_v4")
        if any(run.get(k) != v for k, v in fingerprint.items()) or run.get("doc_id") not in prepared:
            continue
        key = run["model_alias"], run["doc_id"]
        priority = (run.get("phase") == "evaluation", path.stat().st_mtime)
        if key not in public or priority > public[key][0]:
            public[key] = priority, path, run
    public_rows = []
    for _, path, run in public.values():
        doc_id = run["doc_id"]
        pred_path = path.parent / "predictions.json"
        preds = read_json(pred_path)["annotations"] if run.get("schema_compliant") and pred_path.exists() else []
        row = {**run, "source": "existing_api_run", "run_path": str(path)}
        if run.get("request_completed"):
            row.update(score_document(refs[doc_id], preds, prepared[doc_id]["pages"]))
        public_rows.append(row)
    archive_public = {}
    for path in (OUTPUT / "runs/archive").glob("*/*/*/*/run.json"):
        run = read_json(path)
        fingerprint = prompt_fingerprint("archive", "archive_v3")
        if any(run.get(k) != v for k, v in fingerprint.items()) or run.get("doc_id") not in prepared:
            continue
        key = run["model_alias"], run["doc_id"]
        priority = (run.get("phase") == "evaluation", path.stat().st_mtime)
        if key not in archive_public or priority > archive_public[key][0]:
            archive_public[key] = priority, path, run
    for _, path, run in archive_public.values():
        public_rows.append({**run, "source": "existing_api_run", "run_path": str(path)})
    summaries = aggregate(rows)
    public_summaries = aggregate(public_rows)
    expected = {(m["alias"], target, d["doc_id"]) for m in models for target in ("archive", "regions") for d in docs}
    recorded = {(r["model_alias"], r["target"], r["doc_id"]) for r in rows}
    coverage = {"expected_runs": len(expected), "recorded_runs": len(rows),
                "completed_generations": sum(r.get("request_completed", False) for r in rows),
                "eos_generations": sum(r.get("finish_reason") == "eos" for r in rows),
                "cutoff_generations": sum(bool(r.get("truncated")) for r in rows),
                "valid_schema_outputs": sum(bool(r.get("schema_compliant")) for r in rows),
                "missing_runs": [list(key) for key in sorted(expected - recorded)]}
    write_json(args.out / "coverage.json", coverage)
    write_json(args.out / "superseded_attempts.json", superseded)
    write_json(args.out / "per_document.json", rows)
    write_json(args.out / "summary.json", summaries)
    write_json(args.out / "existing_api_comparison.json", public_summaries)
    write_json(args.out / "reference_audit.json", audit)
    write_json(args.out / "format_diagnostics.json", format_diagnostics)
    lines = ["# Self-hosted open-model benchmark", "", "Same five PDF text/geometry input values and frozen archive-v3/regions-v4 prompts; zero-shot.",
             "Input JSON whitespace is losslessly compacted for all local models; existing API inputs were pretty-printed.",
             "", "All self-hosted models use NF4 quantization, BF16 compute and greedy decoding. Qwen thinking is disabled.",
             "16,384 output-token cap; some existing API runs allowed 65,536. No input truncation, JSON repair or constrained decoding.",
             "A conservative exact-repetition runtime guard is used for Phi and unfinished Qwen/Mistral cases. Guard stops count as failed/truncated outputs. Completed initial EOS responses are retained regardless of validation quality; superseded attempts remain saved separately.",
             "Final unfinished Mistral cases also stop on a non-object JSON prefix: appending tokens cannot repair a non-whitespace prefix other than `{`. Such cases count as definite format failures, not successful extractions.",
             "Archive outputs have schema compliance only: no human archive-field reference set exists for these five PDFs.",
             "Region scores use the current existing scorer, including its containment exemptions; strict box F1 is also saved in JSON.",
             "These development PDFs have already informed prompt development; scores are not held-out generalization estimates.",
             "Coverage: %s/%s run records, %s completed generations." % (len(rows), len(expected), coverage["completed_generations"]),
             "Completed means generation returned, including failed cutoffs; %s reached EOS and %s were cut off. Only %s outputs passed the full schema." % (
                 coverage["eos_generations"], coverage["cutoff_generations"], coverage["valid_schema_outputs"]),
             "Latency totals include selected final generations only, excluding model loading, downloads and superseded attempts.",
             "", "| Model | Task | Completed | Valid schema | Word-label F1 | Box F1 | Seconds |", "|---|---|---:|---:|---:|---:|---:|"]
    for row in summaries:
        lines.append("| %s | %s | %s/%s | %s/%s | %s | %s | %.1f |" % (
            row["model_alias"], row["target"], row["completed"], row["documents"], row["schema_compliant"], row["documents"],
            "%.1f%%" % (row["word_label_f1"] * 100) if "word_label_f1" in row else "—",
            "%.1f%%" % (row["box_f1"] * 100) if "box_f1" in row else "—", row["total_latency_seconds"]))
    lines += ["", "## Existing API baselines (same region scorer; saved archive schema status)", "",
              "| Model | Task | Completed | Valid schema | Word-label F1 | Box F1 |", "|---|---|---:|---:|---:|---:|"]
    for row in public_summaries:
        lines.append("| %s | %s | %s/%s | %s/%s | %s | %s |" % (
            row["requested_model"] + " [" + row["model_alias"] + "]", row["target"], row["completed"], row["documents"], row["schema_compliant"], row["documents"],
            "%.1f%%" % (row["word_label_f1"] * 100) if "word_label_f1" in row else "—",
            "%.1f%%" % (row["box_f1"] * 100) if "box_f1" in row else "—"))
    lines += ["", "## Format-only diagnostics (excluded from primary scores)", "",
              "Responses with exactly one Markdown-fenced JSON block: %s. Of those, %s satisfy the contract after extracting that block (including discarding surrounding prose, if any)." % (
                  len(format_diagnostics), sum(d["schema_valid_without_fence"] for d in format_diagnostics)),
              "See format_diagnostics.json for separate diagnostics; the raw-response primary scores above remain unchanged."]
    (args.out / "report.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
