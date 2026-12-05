# Evidence-linked teacher/student distillation pilot

This pilot distills 20-label source-region annotation into Qwen3-8B. It does not
train full archive JSON extraction or reuse the older three-field classification
adapters. Teacher responses are generated labels, never human gold.

The source/prompt bundle contains no benchmark reference annotations. Reference
scoring runs locally in score.py, separately from teacher/student inference.
The five development PDFs remain excluded from student training. The original
50-record archive test split is not scored.

## Teacher and controls

Gemini 3.8 Flash, medium thinking, JSON mode, 32,768 completion cap.
Provider access was checked before choosing the teacher. The initial Gemini high-
thinking 16k smoke attempt truncated/timed out and is preserved as an
infrastructure attempt, not a usable label.

A fresh paired five-document comparison uses:
- Frozen compact coordinate JSON and the original region prompt/output.
- The same source words/metadata as line boxes and word IDs, with span outputs.
- The same teacher model, thinking level and completion limit.

The predeclared development gate requires all five span outputs to be valid,
at least 75% word-label F1, and at most five percentage points below the fresh
coordinate control. It passed: 85.8% coordinate versus 86.2% line-ID F1.
Both conditions have five valid outputs. This is one sample per condition on
development data, not a generalization estimate or causal isolation of only
serialization: both input representation and output/coordinate handling change.

Input and output usage, including thinking, is saved per call. A shared $10
ledger reserves conservatively before paid generation. Unknown timed-out costs
remain reserved. Requests are not automatically retried. The price estimate uses
published December 2026 Gemini paid-tier rates, not an invoice. Cached inputs
are conservatively priced as ordinary input. Raw requests contain no API keys.

## Corpus and student data

24 documents, eight per available folder, selected without gold labels.
The large multi-item bundle and its duplicate component, known benchmark
overlaps, OCR/geometry warnings and prompts over 10k Qwen tokens are excluded.

The teacher selects allowed labels and inclusive source-word ID ranges.
IDs, ordering, page confinement, duplicate spans and derived boxes are checked.
Transcription and coordinates are computed from source words. These checks do
not establish label semantics or annotation completeness.

Accepted examples are grouped by audited source components and exact-normalized
teacher-extracted collector names. Generic self references are ignored. Known
teacher-extracted collector overlaps with the benchmark are quarantined.
This is a conservative automatic grouping; missing names/aliases can remain.
Generated-label validation measures teacher agreement, not independent accuracy.

## Student

Pinned Qwen3-8B, NF4/BF16, rank-8/alpha-16 LoRA on attention/MLP projections.
Three epochs, effective batch four, learning rate 2e-4, two warmup steps, seed 42.
Only assistant target tokens contribute to loss. Full examples over 16,384
tokens fail rather than truncate. Source-order target serialization is fixed.
Before/after benchmark decoding is greedy, thinking off, schema-constrained.

K-bit preparation can upcast RMSNorm and embeddings to float32, disabling fused
attention and causing large quadratic allocations on long inputs. Both baseline
and student explicitly use BF16 embedding/head/norm weights; Qwen's RMSNorm
internally normalizes in float32. Fused SDPA kernels are required. Failed memory
attempts are preserved separately. No source text is truncated to solve memory.

## Commands

Run from the local project environment:

    python -m finetuning.distillation.prepare
    python -m finetuning.distillation.teacher --phase benchmark
    python -m finetuning.distillation.score
    python -m finetuning.distillation.teacher --phase corpus
    python -m finetuning.distillation.build_dataset

The existing bundle should not be regenerated mid-run. Preserve run identities
and the shared budget ledger. Private artifacts are in
finetuning/local/distillation-v1/. All requests, raw results, rejected labels,
source hashes and group provenance are retained there.

On Rask, the staged standalone code uses the existing isolated environment:

    CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python student.py --root "$PWD" --mode base
    CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python student.py --root "$PWD" --mode train
    CUDA_VISIBLE_DEVICES=1 ../.venv/bin/python verify.py --root "$PWD"

Copy the final student outputs back and rerun the local scorer. Independent
adapter reload verification must reproduce saved responses before delivery.
The server root is ~/folklore-training/region-distillation/.
No API keys or S3 credentials are copied to Rask.

## Decoder integration correction

LM Format Enforcer defaults to a maximum JSON array length of 20 when no explicit
maxItems is present. That silently capped initial student inference, although SFT
training consumed the complete uncapped teacher targets. The final span schema
sets maxItems to 256 (above the practical 4,096-token generation limit).
The decoder_preflight.py integration check proves the actual parser accepts a
valid 21-region response. Both base and distilled models are re-evaluated with
this same corrected protocol. Initial capped outputs/reports are retained with
arraycap20 names and excluded from final headline results. No teacher relabeling
or student retraining is needed for this inference-only correction.

## Layout-aware student

The second student is microsoft/layoutlm-base-uncased, pinned by
layoutlm_model.json. It predicts 20 role flags and 20 span-start flags per OCR
word. Independent flags permit overlapping roles. Boxes come from source OCR,
normalized to 0–1000. Page-local 512-token windows overlap by 96 tokens; source
word coverage is asserted. Predictions average first-subword probabilities over
windows. Regions split at predicted starts and PDF block boundaries.

    ../.venv/bin/python download_layoutlm.py
    CUDA_VISIBLE_DEVICES=1 ../.venv/bin/python layout_student.py

Run these standalone scripts from the staged Rask region-distillation directory.
The downloader is the only online step; training and inference are offline.
Ten epochs and thresholds 0.3–0.7 are selected using only the four generated
validation documents. The five development reference documents are evaluated
after selection. The script reloads a fresh checkpoint and requires identical
logits before writing final outputs. This is hard-label distillation; no teacher
reasoning traces or logits are used. The English uncased encoder is a practical
baseline, not a claim of multilingual competence.

Retrieve student/layoutlm/ and score locally. The local error_analysis module
reports source-word confusions and label coverage. Generated validation agreement
is not independent accuracy. Model speed excludes PDF extraction and model load.

## Larger Qwen inference comparison

The student runner accepts --model, --output-name and --max-seconds. Defaults
retain the original 8B workflow. Larger-model aliases are restricted to base
inference in this pilot, preventing accidental adapter reuse across models.

    ../.venv/bin/python download_larger_qwen.py
    ../.venv/bin/python launch_larger_qwen.py

The launcher waits for pinned 14B/32B safetensors downloads, checks each target
GPU is idle, then starts one independent NF4 job per GPU. It saves PIDs and exact
commands in larger_launches.json. Per-document generation has a 4,096-token cap
and 600-second ceiling. Retrieve student/qwen3_14b and student/qwen3_32b and run
the local scorer; no benchmark reference labels go to Rask.

## Content-first 32B audit

    .venv/bin/python -m finetuning.distillation.audit_32b

Run locally: it reads the final 32B outputs and existing references, makes no
model/API calls, and writes private audit-32b/ artifacts. Selected word IDs are
the prediction units, so splitting a span does not itself change the score.
The separate analysis-merged view follows Tim's advice; references and raw
predictions remain unchanged. Label-free retrieval includes an all-input-words
baseline and must not be represented as task accuracy. Identifier-union recall
is a proxy over reference name/address annotations, not comprehensive PII recall.
The viewer contains private source/person data and stays under finetuning/local/.
