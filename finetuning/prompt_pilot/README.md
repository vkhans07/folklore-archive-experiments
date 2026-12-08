# Content-first prompt pilot (December 7, 2026)

This is a bounded experiment before additional training or paid teacher labeling.
It compares revised zero-shot instructions with the same instructions plus two
training-only demonstrations. Qwen3-14B is used because existing shared-GPU jobs
leave comfortable headroom for its NF4 inference; the existing 32B result remains
a historical reference. Other GPU jobs are not interrupted.

Both conditions share a 19-role contract, merging teller and collector analysis.
Instructions target original/translation, collection context vs analysis/item,
profile/footer roles, repeated person information and genre/origin separation.
Exact boxes are not output. Source words are selected by IDs and validated.

Two full examples are selected from the existing 19-source teacher-labeled
training partition, maximizing predeclared weighted role coverage under a
7,500-token approximate budget and requiring different source folders. This uses
training label frequencies only, not benchmark/silver-validation targets. They
remain generated examples, not independently corrected gold. Selected sources
are checked against evaluation document IDs, PDF hashes, source components and
known silver-validation collector names. The original dataset builder already
excluded benchmark collector overlaps.

The matrix contains five repeatedly used development benchmark sources and four
separate generated-validation sources, each under both conditions (18 requests).
The former measures reference agreement; the latter measures generated-teacher
agreement, not independent accuracy. No archive test records are used. Do not
claim held-out generalization or use these results to establish production PII
filtering reliability.

## Prepare and run

With the original private artifacts and pinned tokenizer available, from the
workstation repository root:

    python -m finetuning.prompt_pilot.prepare

This freezes requests.json under ignored finetuning/local/prompt-pilot-v1/ and
refuses to overwrite it. The request bundle includes example targets only for
the selected training examples. It contains no evaluation reference targets.

Stage run.py as a standalone file in a new directory directly under the existing
Rask training root, together with requests.json and the same source-only protocol/
conversion/validation helpers used by region-distillation (see docs/training.md).
The parent must contain .venv/ and local-models/resolved_models.json.

    CUDA_VISIBLE_DEVICES=0 HF_HOME=/e1/home/vkhans/folklore-training/cache/huggingface \
      ../.venv/bin/python run.py --root "$PWD"

The frozen pilot uses the cached pinned 14B revision, NF4/BF16, native configured
context, thinking off, greedy decoding, 8,192 answer tokens, 600 seconds/request,
and a 45% process memory cap on one L40S. Exact token preflight occurs before
model loading. Request order alternates which condition goes first by document.
The process checks global free GPU memory before each request and stops its own
experiment if headroom falls below 3 GiB. This does not guarantee shared-host
scheduling isolation; latency is descriptive, not a controlled throughput test.

Results are preserved by condition/split/document, including raw failures. The
runner refuses an existing report, so retries require a new isolated directory.
No API keys, S3 credentials or benchmark references are copied to Rask. Offline
inference uses existing model files; no paid API labeling is performed.

## Score locally

Copy the server results/ directory back beneath the matching local pilot root:

    python -m finetuning.prompt_pilot.score

Primary scoring compares direct word-ID/role sets after the analysis merge,
counting invalid outputs as empty predictions. It additionally reports document-
macro F1, translation/item/context metrics and pooled names/addresses precision
and recall. Benchmark reference word membership still derives from existing
reference boxes. Silver-validation scoring uses generated source-ID targets.
Preserve source/request/runner hashes and report incomplete coverage explicitly.

The revised-vs-old prompt comparison changes multiple instructions. The revised
zero-shot vs revised two-shot comparison holds those instructions constant and
changes only the training demonstrations. Extra input length and source style
are part of the few-shot condition; one sample per request is not a statistical
reliability or significance estimate.

## Additional completed controls

prepare_minimal freezes prompt-minimal-v1/: it keeps the previous prompt wording
and changes only the two analysis definitions to the merged analysis role. Run
the same standalone runner on its requests.json and score with --root pointing
to that private directory. This separates a minimal label-vocabulary change from
the longer rule-rich prompt. It does not use demonstrations.

prepare_coarse_student derives layout-coarse-v1/ from the original silver split,
changing only analysis roles and exact resulting duplicate spans. Sources,
collector groups and train/validation membership are asserted unchanged. Stage
its bundle.json, student_dataset.json, layoutlm_model.json and the original
layout_student.py runner with the usual helpers. Training selects epoch/threshold
on the same four generated-validation sources and verifies a fresh checkpoint
reload. collect_coarse creates a common scoring view of the completed outputs.

    python -m finetuning.prompt_pilot.prepare_minimal
    python -m finetuning.prompt_pilot.prepare_coarse_student
    # Run the staged models; copy completed artifacts back locally.
    python -m finetuning.prompt_pilot.collect_coarse
    python -m finetuning.prompt_pilot.score --root finetuning/local/layout-coarse-v1

hybrid composes existing source-validated outputs without inference: 32B content
plus either the old fine-trained LayoutLM's name/address roles or all person
roles. The primary response is chosen by structural completion, never by its
reference score. Reports and dataset hashes are checked, retained spans keep
source IDs, and output analysis roles are merged. The composition preserves
other primary content, including potential overlapping labels; it is not a
complete search-redaction implementation or deployed service.

    python -m finetuning.prompt_pilot.hybrid
    python -m finetuning.prompt_pilot.score --root finetuning/local/hybrid-v1

This is a post-hoc development comparison, not independent evidence of
production privacy filtering. Component inference cost is not zero: the recorded
zero composition time excludes the already-completed model calls.

## Reserved review candidates

reserve_review selects 12 unscored candidates from the audited source pool,
excluding all original teacher sources, benchmark components, archive-split
memberships and previously targeted visual-review paths. Selection uses source
metadata and a stable hash, not model scores or new labels. It records a private
reservation manifest and PDF previews, plus draft review questions.

    python -m finetuning.prompt_pilot.reserve_review

The pool contains five Syria, five Taiwan and two Ukraine PDFs (23 pages): only
two Ukraine candidates satisfy all exclusions. These are **unlabeled candidates,
not a qualified test set**. Collector aliases, OCR fidelity, annotation agreement
and masking rules still require independent review. The draft is not an approved
annotation specification, and no annotation project or labeling job is created.

All future training/demo selection should consult
finetuning/local/reserved_review_sources.json and exclude those PDF hashes/source
components. Existing fixed v1 experiments are already disjoint; their frozen
bundles are not regenerated. Do not run candidates through prompt-tuning loops
and later describe them as untouched evaluation data.
