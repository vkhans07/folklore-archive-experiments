# Experiment results and reading order

This index distinguishes tasks, references and conditions. Reports preserve
unsuccessful experiments and intermediate failures. Source-linked raw evidence
and checkpoints stay private; the reports publish aggregate findings.

## Current result summaries

### Source availability and quality

[Corpus audit](../reviews/corpus_audit_2026_12_04.md): 214 actual item PDFs,
560 pages, concentrated in Syria/Taiwan miscellaneous/Ukraine poetry. Only 11 of
496 Mongo-referenced source paths match exactly. The audit identifies scan
manifests mislabeled as PDFs, duplicate/bundle components, image-only pages and
layout/OCR issues. It does not invent missing source identity or labels.
[Access and source-recovery history](../reviews/access_and_training_2026_12_01.md)
contains the earlier state, with a December 4 status update at the top.

### Commercial APIs and full archive JSON

The [historical archive v3 summary](../reviews/archive_v3_findings.md) records
20 complete/schema-valid outputs. These are not archive-field accuracy scores.
The original region-scoring conventions and decisions are in
[model_methods.md](../model_methods.md) and [challenges.md](../challenges.md).
Provider/model IDs and price tables are experiment configuration snapshots.

### First self-hosted models and reasoning pilot

[Initial open-model comparison](../reviews/self_hosted_models_2026_11_27.md)
covers Phi 3.8B, Qwen 8.2B and NeMo 12B, strict parsing and guarded failures.
[Qwen reasoning/precision/schema pilot](../reviews/qwen_thinking_pilot_2026_12_01.md)
is a one-document development ablation; it changes decoding/precision and is
not a multi-document scaling result. Conditions and budgets differ from later
compact-ID runs, so its percentages must not be ranked without those qualifiers.

### Cleaned-text classification QLoRA

[Classification report](../reviews/qlora_classification_2026_12_04.md): 398 train
and 50 validation examples, labels from the unverified database, no test scoring.

| Condition | Fine-genre accuracy | Fine-genre macro F1 | Language accuracy | Coarse-genre accuracy |
|---|---:|---:|---:|---:|
| Base Qwen3-8B | 34% | 41.4% | 26% | 48% |
| Uniform QLoRA | 62% | 35.8% | 46% | 86% |
| Balanced QLoRA | 58% | 41.9% | 48% | 92% |

Accuracy and macro F1 tell different stories because label frequencies differ.
Balanced sampling uses training-only frequencies. These scores do not measure
source-region extraction or full archive JSON quality.

### Teacher/student region pilot

[Distillation report](../reviews/teacher_student_distillation_2026_12_04.md): paired
five-source teacher control, generated 24-source corpus, 23 valid outputs,
19 train / four silver validation. No benchmark references are in training.

| Condition | Word-label F1 | Valid benchmark sources |
|---|---:|---:|
| Coordinate teacher | 85.79% | 5/5 |
| Compact-ID teacher | 86.18% | 5/5 |
| Qwen3-8B base | 30.48% | 4/5 |
| Qwen3-8B QLoRA student | 18.44% | 2/5 |
| LayoutLM 112.7M student | 48.15% | 5/5 |

Teacher input/output representation changed together, so comparable quality
and 58.5% lower estimated API cost do not isolate serialization as the sole
cause. Corpus labeling cost is about $1.047 estimated; the entire pilot ledger
accounts for about $2.047 including an uncertain timeout reservation, not an
invoice. GPU expense is excluded. Student labels are generated, not human gold.

### Larger Qwen models and answer budget

[Larger-Qwen comparison](../reviews/larger_qwen_2026_12_04.md): same prompts,
NF4/BF16, thinking off, native context and greedy source-constrained output.

| Model | 4,096-answer-token control F1 | Expanded-budget sensitivity F1 | Peak tensor memory |
|---|---:|---:|---:|
| Qwen3-8B | 30.48% | Not rerun; already reached EOS | 11.05 GiB |
| Qwen3-14B | 24.58% | 53.68% | 15.83 GiB |
| Qwen3-32B | 27.76% | 65.52% | 27.58 GiB |

The expanded condition reruns only the truncated long source with 8,192 answer
tokens; other outputs are unchanged. It achieves 5/5 valid for both larger
models. 32B needed only 232 tokens beyond the control cap. Its improvement is
not a pure fixed-budget capacity comparison. Inference fit is not evidence of
comfortable full-precision or QLoRA training memory.

### Content-first 32B audit

[Latest audit](../reviews/qwen32_error_audit_2026_12_04.md), following project-owner
advice to merge teller/collector analysis and prioritize content over exact boxes:

| Scoring view | Qwen3-32B | Teacher |
|---|---:|---:|
| Direct selected-word fine-role F1 | 65.14% | 85.19% |
| Analysis-speaker labels merged F1 | 80.18% | 97.12% |

This is rescoring, not new inference or training. The direct-word view differs
slightly from projecting predicted boxes. The largest remaining issues are
translation/item confusion, collection context vs meaning/analysis, metadata
roles and omitted person information. Names/addresses pooled across both person
roles cover only 69.23% of annotated identifier words. Label-free retrieval is
not a valid task headline because returning every input word is a strong trivial
baseline on these nearly exhaustive references.

## What is not established

No held-out generalization claim; the five PDFs were used for prompt development.
No full archive JSON accuracy without field-level gold. No teacher-quality local
student yet. No comprehensive PII-filter reliability estimate. No arbitrary
long-context or full-precision training capacity. Original archive test examples
remain unscored. Better next experiments use reviewed, diverse examples and a
clearer reduced contract, retaining person-information coverage as its own goal.

## December 7 follow-up: prompt controls, coarse student and hybrid

[Completed follow-up report](../reviews/progress_2026_12_07.md): 27 paired/control
14B requests, a fresh small-student checkpoint, source-only component composition
and an unscored review reservation. All comparisons use the same content-first
analysis-merged source-word view unless stated otherwise.

| Candidate | Development role F1 |
|---|---:|
| Earlier 14B fine predictions, projected to merged roles | 67.04% |
| Minimal merged-label prompt | 57.00% |
| Rule-rich revised zero-shot | 55.51% |
| Revised two-shot | 37.49% (one invalid long-document response) |
| Original fine-trained LayoutLM, projected | 66.81% |
| Fresh coarse-trained LayoutLM | 57.02% |
| Original 32B | 80.18% |
| 32B plus old specialist person fields | 81.07% |

The coarse student's generated-validation agreement improved from 71.43% to
79.84% while development performance declined: four generated-validation sources
are not an adequate generalization bar. Both native coarse generation and coarse
training can regress even though collapsing labels after prediction improves the
scoring view. Keep fine internal provenance and simplify outward labels for now.

The hybrid's main benefit is annotated name/address recall, 69.23% to 93.85%, not
a dramatic role-F1 gain or demonstrated production privacy filtering. Twelve
additional PDFs/23 pages are reserved as unlabeled review candidates, not a
qualified test set. Future training and demonstrations must respect that private
reservation before independent labels and collector checks are finalized.

## December 9 expanded results

The [expanded 32B student](../reviews/distillation_expansion_2026_12_08.md) reached 95.41% pooled merged-role F1 on five development PDFs and 84.04% agreement with teacher labels on 35 validation PDFs. The [six-document mode challenge](../reviews/mode_suite_2026_12_09.md) records how an invalid word range affected the apparent difficulty gap. The [storage inventory](../reviews/storage_inventory_2026_12_09.md) accounts for all 3,671 objects and documents what is needed for a larger independent evaluation. See the [presentation brief](presentation-brief.md) for architecture, costs and interpretation.
