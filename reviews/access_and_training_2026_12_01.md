# Archive access and first QLoRA classification pilot

**December 4 update:** connectivity returned. The original run had completed its
base evaluation but stopped before training on an unsupported `warmup_ratio`
argument. The corrected isolated run completed training and validation, and its
adapter passed independent reload and CLI checks. See
[completed results](qlora_classification_2026_12_04.md). The pending-status sections
below preserve the December 1 observation rather than describing current status.

## Verified access and source recovery

The local AWS profile `folklore` successfully reads bucket `folklorearchive` at
`https://s3-ewh.ist.berkeley.edu:443` with signing region `us-west-1`.
The endpoint is Berkeley S3-compatible storage. The earlier default AWS 403 did
not establish that these credentials were invalid. Credentials remain local;
no key values were printed, added to source files or copied to Rask.

The current-object inventory contains 3,671 objects totaling 53,013,294 bytes.
Of 496 distinct source paths in 498 Mongo records, only 11 match exactly.
All 11 downloaded PDFs validate, contain text layers, and total 17 pages.
All are in the Ukrainian poetry/rhymes collection; 8 records belong to the frozen
training split and 3 to validation. No test records have recovered source PDFs.

| Missing Mongo source folder | Distinct missing paths |
|---|---:|
| Taiwan folkspeech 1 of 2 | 178 |
| Taiwan proverbs T5 | 4 |
| Taiwan death/funeral superstitions | 82 |
| Taiwan cosmic/seasons/colors/numbers superstitions | 75 |
| Tanzania Kurya-Kine | 11 |
| Thailand miscellaneous | 52 |
| Thailand myths | 2 |
| Turkey songs | 8 |
| Uganda miscellaneous | 17 |
| Uganda curses | 11 |
| Ukraine human body/medicine superstitions | 45 |
| **Total** | **485** |

Six root object names correspond to source folders but contain XML scan-batch
manifests despite their `.pdf` suffix and `application/pdf` content type.
They reference TIFF image paths, not embedded pages. None of those image paths
occurs in the current-key listing. The missing Taiwan folkspeech prefix also
returned no versions/delete markers; the supplied account lists only this bucket.
Do not treat these manifests as source PDFs or fabricate filename aliases.

The next request to the owner can be precise: supply the actual item PDFs or
TIFF images referenced by the 485 missing keys, including the Taiwan folders,
not just the XML scan manifests. A private exact-key list is saved locally.
An attempted download of the bucket's other item-PDF folders was interrupted by
network loss, so content-based recovery under different names is not ruled out.

## Header hypothesis

The sample full PDF contains the expected contributor/collector, location and
date information omitted from cleaned text. Its rendered page was inspected.
Across the 11 recovered records, literal support changes as follows:

| Field | Previously missing, now exact | Previously partial, now exact |
|---|---:|---:|
| Collector name | 8 | 1 |
| Contributor name | 4 | 3 |
| City | 8 | 0 |
| Collection year | 4 | 0 |

Three collection years remain absent literally. These are overlap diagnostics,
not source adjudication or factual accuracy scores. No labels were changed.
Full PDF text and geometry were rebuilt while preserving the frozen grouped
398/50/50 split. Full-record SFT remains withheld because most sources are missing
and two source paths have multiple record targets.

## Classification fine-tuning launched on Rask

A separate task predicts fine genre, language of origin and coarse folder genre
from original cleaned text. It omits all header/interpretive targets; it does not
train them as null. The source and label hashes were checked, grouping validated,
and all 448 exported inputs checked against the original text. Test records are
not exported to the training runner or used for model selection/scoring.

- Base: pinned Qwen3-8B, revision `b968826d9c46dd6066d109eabc6255188de91218`.
- One epoch, NF4/BF16 QLoRA, rank 8/alpha 16, learning rate 2e-4,
  batch 1 with accumulation 8, seed 42, native context, thinking off.
- Only assistant label tokens contribute to loss; longest training sequence is
  2,071 tokens. No input truncation. JSON-constrained deterministic evaluation.
- Both base and adapted model use identical inputs, precision and decoding.
- 398 training records, 50 validation records, no test evaluation.
- Rask server path: `~/folklore-training/classification-pilot/`.
- Launched PID: `1062091`; GPU 0, capped at 45% of one L40S card's memory.
  Other users' GPU processes were identified and left running.

**Last observed status:** model loaded and baseline validation reached 10/50.
The Mac then lost outbound connectivity, including to an unrelated public site.
The remote runner was launched with nohup; it may continue through training and
post-training validation, but completion and adapter creation are **unverified**.
Do not report training improvement until `report.json` and predictions are
retrieved and checked. The runner writes a final `status: completed` only after
saving the adapter and finishing adapted-model validation.

Matching local TF-IDF controls (validation only):

| Field | Accuracy | Macro F1 over validation labels | Majority accuracy |
|---|---:|---:|---:|
| Fine genre | 30% | 2.43% | 30% |
| Language | 28% | 9.32% | 24% |
| Coarse folder genre | 72% | 36.46% | 30% |

Two fine-genre validation classes are absent from training. Database labels
remain unverified; these metrics measure agreement with them, not independently
verified source truth. Folder genre is an archive organization target, not a
semantic mapping of all fine genres. Results are not region-label F1.

## Other completed work

The earlier Qwen thinking/precision/schema/word-span pilot was recovered and
scored. Its single-document region F1 improves from 0% (revised non-thinking NF4
control) to 47.2% with thinking/BF16/schema. Word spans reach 46.7% word F1 and
7.4% box F1. See `qwen_thinking_pilot_2026_12_01.md` for limitations.
The failed constrained archive case has a supported equivalent nullable-enum
schema fix; an isolated retry was launched as PID `1062520` on GPU 1, with its
original infrastructure failure preserved. The retry's outcome is unverified.

Nineteen targeted local tests pass, covering the existing dataset preparation,
local-model evaluation/guards, word-span conversion, and exact inventory key
selection. `pip check` passes after installing the missing boto3 dependency.

## Private artifacts and resumption

All source and derived data remains Git-ignored under `finetuning/local/`:

- `bucket_inventory.json` and `source-audit/coverage.json`.
- `pdfs/download_manifest.json` and `pdfs/missing_source_keys.json`.
- `source-audit/header_support.json`, XML scan manifests, and `header-check.png`.
- `prepared/pdf_inputs/` and the rebuilt source-support audit.
- `classification-pilot/dataset.json` and `tfidf_metrics.json`.
- `open_models/ablations-thinking/` raw outputs and scores.

When network access returns, inspect the existing Rask process and
`classification-pilot/report.json` before launching another training run. Retrieve
its report, log, predictions and adapter; verify the saved adapter reloads and
reproduces selected validation predictions. Resume candidate-PDF retrieval and
content matching. Then decide further experiments from validation evidence.
