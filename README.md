# Folklore archive experiments

Research code for extracting structured folklore records from scanned archives,
evaluating open and commercial language models, and distilling stronger models
into cheaper local ones. The immediate goal is reliable folklore content,
region/type metadata and person-information extraction at lower inference cost.

This repository contains **code, versioned prompts, schemas, tests and aggregate
research reports**. Source PDFs, Mongo exports, annotation rows, raw model
requests/responses and checkpoints are private local inputs/artifacts. A fresh
clone can run the tests; it cannot reproduce the real-data experiments without
separately authorized data and, for some experiments, API or GPU access.

## Current findings

All numbers below are development results, not held-out test estimates.

| Experiment | Result | Interpretation |
|---|---|---|
| Compact word-ID teacher protocol | 86.2% word-label F1; about 59% lower estimated API cost than coordinate output | Comparable quality in a paired five-document run |
| Qwen3-32B NF4, zero-shot | 65.5% word-label F1; all five outputs valid with sufficient answer budget | Strongest local Qwen condition tested |
| Qwen3-14B NF4, zero-shot | 53.7% word-label F1 | Fits on one L40S; below 32B |
| 32B + small person-field specialist | 81.1% merged-role F1; 93.8% annotated name/address recall | Post-hoc composition of saved predictions, pending independent validation |
| 32B content-first audit | 80.2% source-word role F1 after merging teller/collector analysis | Rescoring the same outputs, not additional training; teacher is 97.1% under this view |
| Small LayoutLM distilled student | 48.2% word-label F1 after 19 generated training documents | Reliable formatting, substantial remaining semantic errors |
| Qwen3-8B region distillation | 18.4% end-to-end word-label F1 | Regression from repetition/over-fragmentation and generation cutoffs |
| Separate cleaned-text classification pilot | Balanced coarse-genre accuracy 92%; fine-genre macro F1 41.9% | Validation agreement with unverified database labels; a different task |

The 14B/32B results use an 8,192-token answer-budget sensitivity check on the
longest source, combined with four completed 4,096-token control outputs. Both
fixed-budget and expanded-budget results are retained. Peak allocated GPU memory
was about 16 GiB for 14B and 28 GiB for 32B on separate L40S GPUs using NF4;
full-precision inference or training capacity has not been established by this.
See [experiment results and comparison limits](docs/experiments.md) and the
[December 7 completed experiments and next steps](reviews/progress_2026_12_07.md).

The latest audit prioritizes role assignment, original/translation distinctions,
collection context and person information over exact rectangles. Name/address
recall remains only 69.2% on annotated identifier words even after pooling both
person roles; narrative quality does not establish reliable PII filtering.

## Start here

Requires Python 3.9+ for local code. GPU experiments use a separate Python 3.12
Linux/CUDA environment; do not install that stack into your Mac environment.

```bash
git clone https://github.com/vkhans07/folklore-archive-experiments.git
cd folklore-archive-experiments
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
python -m unittest discover -s tests -v
python -m folklore_eval --help
```

These tests use synthetic fixtures, mocked providers and temporary directories.
They require no API keys, private archive files, downloads or GPUs. The current suite has 62 tests. GitHub Actions runs the same suite on Python 3.9
and 3.12. Installation itself downloads dependencies from package indexes.

For real inference, copy .env.example to .env and populate only the provider keys
you intend to use. Keep S3 credentials in a named AWS profile, not in repository
files. Models and generation settings are configurable; checked-in model IDs and
price tables describe the experiment configuration, not a promise of future
provider availability. See [setup and credentials](docs/setup.md).

## What each part does

| Path | Purpose |
|---|---|
| folklore_eval/ | PDF text-layer preparation, provider calls, strict validation, region scoring, reports |
| config/ | Source manifest, archive/region schemas, label definitions, versioned prompts and locks |
| finetuning/pipeline.py | Mongo-label normalization, grouped splits, data checks and baseline classification |
| finetuning/download_pdfs.py, source_audit.py, match_sources.py | Source retrieval and identity/content checks |
| finetuning/corpus_audit.py | PDF validity, OCR quality, duplicate components and compact-input audit |
| finetuning/local_models/ | Open-weight model download, inference, reasoning/precision ablations and evaluation |
| finetuning/classification/ | Qwen QLoRA pilots for three cleaned-text classification outputs |
| finetuning/distillation/ | Teacher labels, structural gate, grouped silver split, students and content-first audit |
| finetuning/prompt_pilot/ | Controlled prompt variants, coarse-student check, hybrid composition and reserved review pool |
| finetuning/rask/ | Isolated CUDA environment setup and smoke/reload verification |
| tests/ | Synthetic, credential-free regression tests |
| reviews/ | Dated aggregate findings and limitations |
| docs/ | End-to-end operating and reproduction guides |

The pipeline is:

```text
Private PDFs / Mongo export
    -> source and corpus audits -> prepared OCR words + source IDs
    -> API / open-weight predictions -> local reference scoring and error review
    -> gated teacher labels -> source-grouped silver training/validation split
    -> student training -> checkpoint reload -> local benchmark and audit
```

No predictor receives the benchmark reference annotations. Teacher-generated
labels are called silver labels, not human-verified gold. Full archive JSON SFT
remains blocked by missing corresponding PDFs and unverified target provenance;
the narrower region/classification pilots are separate completed artifacts.

## Documentation

- [Setup, dependencies, credentials and first commands](docs/setup.md)
- [Architecture and source/module map](docs/architecture.md)
- [Private data, provenance, grouped splits and publication boundaries](docs/data.md)
- [API evaluation, contracts, scoring and reference conventions](docs/evaluation.md)
- [GPU setup, staging, inference, QLoRA and distillation](docs/training.md)
- [Experiment index and results](docs/experiments.md)
- [Testing, troubleshooting and reproducibility checks](docs/testing.md)
- [Contribution and experiment-recording conventions](CONTRIBUTING.md)

Detailed component READMEs remain alongside [data preparation](finetuning/README.md),
[open models](finetuning/local_models/README.md),
[classification](finetuning/classification/README.md),
[distillation](finetuning/distillation/README.md), and
[GPU environment setup](finetuning/rask/README.md).

## Data and publication boundary

The current tree ignores JSONs/, outputs/, finetuning/local/, .env files,
credentials, checkpoints, model weights and host-specific verification dumps.
Removing previously tracked data from the current tree does not erase earlier
Git history. Keep source and output permissions separate from code access; this
repository does not grant redistribution rights to archive documents or model
weights. See [the data guide](docs/data.md) before reproducing or publishing
artifacts. There is no project-wide software license file yet; do not assume an
open-source grant solely because the repository is public.
