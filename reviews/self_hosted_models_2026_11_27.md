# Self-hosted open-model benchmark

Same five PDF text/geometry input values and frozen archive-v3/regions-v4 prompts; zero-shot.
Input JSON whitespace is losslessly compacted for all local models; existing API inputs were pretty-printed.

All self-hosted models use NF4 quantization, BF16 compute and greedy decoding. Qwen thinking is disabled.
16,384 output-token cap; some existing API runs allowed 65,536. No input truncation, JSON repair or constrained decoding.
A conservative exact-repetition runtime guard is used for Phi and unfinished Qwen/Mistral cases. Guard stops count as failed/truncated outputs. Completed initial EOS responses are retained regardless of validation quality; superseded attempts remain saved separately.
Final unfinished Mistral cases also stop on a non-object JSON prefix: appending tokens cannot repair a non-whitespace prefix other than `{`. Such cases count as definite format failures, not successful extractions.
Archive outputs have schema compliance only: no human archive-field reference set exists for these five PDFs.
Region scores use the current existing scorer, including its containment exemptions; strict box F1 is also saved in JSON.
These development PDFs have already informed prompt development; scores are not held-out generalization estimates.
Coverage: 30/30 run records, 30 completed generations.
Completed means generation returned, including failed cutoffs; 18 reached EOS and 12 were cut off. Only 5 outputs passed the full schema.
Latency totals include selected final generations only, excluding model loading, downloads and superseded attempts.

| Model | Task | Completed | Valid schema | Word-label F1 | Box F1 | Seconds |
|---|---|---:|---:|---:|---:|---:|
| mistral_nemo_12b | archive | 5/5 | 0/5 | — | — | 125.7 |
| mistral_nemo_12b | regions | 5/5 | 2/5 | 1.4% | 1.8% | 79.7 |
| phi4_mini_3_8b | archive | 5/5 | 0/5 | — | — | 76.4 |
| phi4_mini_3_8b | regions | 5/5 | 0/5 | 0.0% | 0.0% | 428.8 |
| qwen3_8b | archive | 5/5 | 1/5 | — | — | 244.7 |
| qwen3_8b | regions | 5/5 | 2/5 | 0.8% | 0.0% | 211.9 |

## Existing API baselines (same region scorer; saved archive schema status)

| Model | Task | Completed | Valid schema | Word-label F1 | Box F1 |
|---|---|---:|---:|---:|---:|
| gpt-6-astra [astra] | regions | 5/5 | 5/5 | 88.2% | 64.8% |
| gemini-3.8-flash [gemini_flash] | archive | 5/5 | 5/5 | — | — |
| gemini-3.8-flash [gemini_flash] | regions | 5/5 | 5/5 | 79.2% | 64.3% |
| gemini-3.8-flash [gemini_flash_high] | archive | 5/5 | 5/5 | — | — |
| gemini-3.8-flash [gemini_flash_high] | regions | 5/5 | 5/5 | 85.2% | 64.7% |
| claude-haiku-5-5 [haiku] | archive | 5/5 | 5/5 | — | — |
| claude-haiku-5-5 [haiku] | regions | 5/5 | 5/5 | 78.5% | 62.0% |
| claude-opus-5-5 [opus] | regions | 5/5 | 5/5 | 82.9% | 66.0% |
| claude-sonnet-5-5 [sonnet] | archive | 5/5 | 5/5 | — | — |
| claude-sonnet-5-5 [sonnet] | regions | 5/5 | 5/5 | 78.4% | 61.3% |

## Format-only diagnostics (excluded from primary scores)

Responses with exactly one Markdown-fenced JSON block: 2. Of those, 0 satisfy the contract after extracting that block (including discarding surrounding prose, if any).
See format_diagnostics.json for separate diagnostics; the raw-response primary scores above remain unchanged.

## Interpretation

These three deployments did not work as drop-in replacements for the existing
strict pipeline: only 1/15 archive outputs and 4/15 region outputs passed the
full contract. Invalid or cut-off region outputs receive empty predictions in
the existing evaluator, so their failures drive the low end-to-end F1. These
figures do not isolate model comprehension from formatting and stopping policy.

Observed failures include repetition, prose before JSON, incorrect age-bucket
values, omitted fields, filename path mismatches, malformed boxes, and poorly
grouped regions. One Mistral response used the natural age spelling `45-54`,
which fails the unchanged benchmark schema's literal `45-4` value. No such
errors were automatically corrected in the primary results.

Do not select or reject a fine-tuning base solely from these five development
PDFs. A BF16 and schema-constrained-output control would help separate
quantization/formatting effects from extraction quality. No task-specific
fine-tuning or new paid API inference was performed in this comparison.

## Saved artifacts

- Procedure and exact model revisions: `finetuning/local_models/README.md` and `models.json`.
- Full inputs, raw outputs, validation errors and attempt audit: `finetuning/local/open_models/`.
- Per-document metrics and coverage: `finetuning/local/open_models/evaluation/`.
- Source/reference/prediction overlays: `finetuning/local/open_models/evaluation/overlays/`.
- Server workspace: `~/folklore-training/local-models/` on Rask.

Raw document data and outputs remain Git-ignored; this summary contains only
aggregate results and methodological notes. All benchmark workers have exited.
