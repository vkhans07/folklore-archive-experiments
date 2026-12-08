# Architecture and module map

The repository has three distinct tasks. Archive extraction produces a nested
record containing people, folklore and analysis. Region labeling assigns roles
to source text. Cleaned-text classification predicts only fine genre, language
of origin and coarse folder genre. Their schemas, labels, references and metrics
are not interchangeable.

## Local evaluator

| Module | Responsibility |
|---|---|
| folklore_eval/common.py | Repository paths, canonical JSON, hashes and source manifest |
| prepare.py | Existing PDF text layer, word boxes, page geometry and source identity |
| settings.py | Checked-in configuration plus shell/.env overrides |
| provider.py | Provider-specific requests, retries and error normalization |
| predict.py | Target/prompt resolution, frozen identities, caching, request and response artifacts |
| validation.py | Strict JSON/target validation; no silent repairs |
| references.py | Local export deduplication, active-row projection and reference review flags |
| matching.py | Text matching, IoU, one-to-one assignment and precision/recall/F1 |
| evaluate.py | Region metrics, archive compliance, reference integrity and overlays |
| report.py | Aggregate counts, latency/usage and versioned price estimates |
| cli.py, __main__.py | Command-line entry points |

config/manifest.json maps stable document IDs to private paths. Prompt text,
labels, schemas and locks are versioned together. Only evaluation reads reference
exports; predictor requests must never include reference answers or expected
counts. See [evaluation.md](evaluation.md) for the contracts and caveats.

## Data preparation and audits

finetuning/pipeline.py reads a private 498-record Mongo export, normalizes a
fixed taxonomy, groups related sources/collectors/texts before splitting, and
produces data reports and TF-IDF baselines. thesaurus.json and
label_overrides.json define explicit normalization decisions.

download_pdfs.py retrieves exact S3 keys. source_audit.py checks inventory/source
coverage and manifest-like objects. match_sources.py searches for plausible
renamed matches; it does not silently substitute sources. corpus_audit.py checks
real PDF parsing, text extraction, geometry and duplicate components, and builds
review queues/compact input views. benchmark_input_audit.py compares input sizes
on the frozen benchmark. Source fidelity and label provenance remain separate
questions.

## Model experiments

finetuning/local_models/ freezes reference-free inference bundles and runs
publisher-pinned models on Rask. It includes bounded failure guards, native
context/thinking/precision ablations and schema compatibility checks. Failures
are retained rather than repaired into successful results.

finetuning/classification/ prepares the grouped train/validation records, runs
base and QLoRA models, compares TF-IDF controls, analyzes results and verifies
checkpoint reload. Its three classification fields do not reconstruct a full
archive record or recover missing PDF headers.

finetuning/distillation/ implements the current region pipeline:

1. prepare freezes benchmark and corpus inputs, without reference answers.
2. gemini_teacher generates paired teacher checks, enforces a budget ledger and
   requires a development gate before corpus labeling; teacher is its entry point.
3. protocol validates source spans and derives text/boxes. Word IDs must exist,
   be ordered and remain on one page. Identical duplicate spans are rejected.
4. build_dataset quarantines invalid labels and groups source/collector identity
   before producing train and generated-validation examples.
5. student trains/evaluates Qwen adapters; layout_student uses a small multilabel
   LayoutLM head. download/launch scripts handle explicit model fetches and GPU
   occupancy checks. verify checks adapter reload.
6. score reads private references locally; larger_summary preserves fixed-budget
   vs expanded-budget comparisons; error_analysis/audit_32b diagnose content roles.
7. review and audit_32b create private source-linked review artifacts.

GPU scripts are deliberately staged as a small standalone directory, not run by
copying the entire private workstation checkout. The shared validation/conversion
helpers needed there are source-only modules. [training.md](training.md) lists
staging requirements and exact working directories.

## Execution and artifact boundaries

CPU workstation: credentials, source access, reference scoring, audit/review.
GPU host: pinned weights, reference-free inputs, training/inference, checkpoints.
GitHub: code, contracts, synthetic tests and sanitized aggregate reports.

Dataset/model/runner hashes identify experiments, not just folder names. Private
artifacts preserve raw outputs, unsuccessful attempts, source linkage and usage.
Offline inference and disabled telemetry reduce accidental transfers but do not
substitute for reviewing the files staged to a server.


## Controlled follow-up and component composition

finetuning/prompt_pilot/ freezes revised zero/two-shot and minimal-merge controls,
compares a native coarse-label student against the fine-trained model after
projection, and composes generalist content with specialist person spans. Its
common scorer reads references only on the workstation. It records complete vs
partial matrix coverage and schema-limit diagnostics without repairing failed
outputs. Reserve-review preparation creates only an unlabeled candidate manifest,
previews and draft questions; it does not create a final annotation project.

The December 7 results support retaining fine internal evidence and projecting
analysis labels downstream. Composition is an offline research prototype with
source identity checks, not an already deployed inference/redaction service.
