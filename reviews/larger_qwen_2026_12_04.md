# Larger Qwen region-labeling benchmark — 4 December 2026

This is a capacity comparison of Qwen3-8B, Qwen3-14B and Qwen3-32B on the same
five development sources used in the distillation pilot. It is inference-only;
the larger models have not been fine-tuned on the 19 generated documents.

All conditions use native context, no input truncation, NF4 weights with BF16
compute/embeddings/norms, thinking disabled, greedy decoding, the same compact
word-ID prompt, the same source-constrained JSON schema (maximum 256 regions),
and a 4,096-token answer cap. The larger models receive a 600-second per-document
runtime ceiling rather than the original 180 seconds. The original 8B baseline
finished all five generations within its time ceiling; its one invalid document
had an unordered/cross-page span, not a runtime cutoff. Invalid documents count
as empty predictions in the aggregate score. Original references remain local.

Rask has two NVIDIA L40S GPUs, each reporting 46,068 MiB. Each larger model uses
one GPU with a process allocation ceiling of 70% of its memory. Both GPUs were
idle before launch. Quantization and finite context are material to these memory
results: fitting this benchmark does not establish comfortable full-precision
training or arbitrary long-context capacity.

Results are recorded in finetuning/local/distillation-v1/student_benchmark_scores.json.
Per-document raw responses, validation failures, exact model revisions, runner
hashes, runtime and peak allocated GPU memory are preserved under
student/qwen3_14b/ and student/qwen3_32b/ in that private artifact directory.

Published architecture references: [Qwen3-14B](https://huggingface.co/Qwen/Qwen3-14B),
[Qwen3-32B](https://huggingface.co/Qwen/Qwen3-32B).

## Fixed 4,096-token answer budget

| Model | Valid sources | Word-label F1 | Box F1 | Peak allocated GPU memory |
|---|---:|---:|---:|---:|
| Qwen3-8B | 4/5 | 30.48% | 5.16% | 11.05 GiB |
| Qwen3-14B | 4/5 | 24.58% | 21.98% | 15.83 GiB |
| Qwen3-32B | 4/5 | 27.76% | 14.86% | 27.58 GiB |

Neither larger model improved aggregate word-label F1 under this fixed budget.
Both improved region-box matching, especially 14B, so the comparison does not
support a blanket claim that larger models are worse. All three have one invalid
long document: 8B generates an unordered/cross-page span; 14B and 32B hit the answer
token cap. None of these control failures is an out-of-memory error or a
600-second runtime cutoff. Invalid whole-document scoring makes these end-to-end
reliability failures expensive, particularly for the longest source.

Observed driver-reported memory during the longest input was 17,621 MiB for 14B
and 31,143 MiB for 32B, including reserved memory/overhead beyond active tensors.
That left roughly 27.8 GiB and 14.6 GiB free on the respective GPUs. Both fit
comfortably for this NF4 single-GPU benchmark. Weight storage is on Rask; the
Mac only stores small inference outputs and metadata.

## Longer-answer sensitivity

After seeing the cutoffs, the longest document is rerun with an 8,192-token
answer cap and the same 600-second ceiling, prompt, weights and decoding. This
is a post-hoc engineering check, separately reported from the fixed-budget
comparison. The four completed short-document outputs are reused unchanged when
forming a five-document sensitivity aggregate. No truncated-output repair or
reference-informed label editing is performed.

The 14B expanded-budget run completed in 232.7 seconds with 5,913 answer tokens
and 148 structurally valid spans. Its first 4,096 generated tokens reproduce
the truncated control prefix (verified against the saved text). Thus the control
failure was answer length, not a different sampled response. The five-document
sensitivity aggregate is 53.68% word-label F1 and 19.12% box F1, with 5/5 valid.
The longest document alone reaches 60.38% word-label F1 but only 9.92% box F1:
there is still substantial fragmentation and incorrect role assignment.

The 8B control already emitted EOS after 999 tokens on this document. Its invalid
cross-page/ordering choice would not be cured merely by increasing the maximum
answer length. Nevertheless, the fixed-budget and expanded-budget experiments
remain separately identified; this is a small development study, not evidence
of a general scaling law.

The 32B expanded-budget run also completed: 4,328 answer tokens, 109 spans,
285.0 seconds, structurally valid. Its control prefix is reproduced exactly.
It needed only 232 tokens beyond the original cap. The five-document sensitivity
aggregate reaches 65.52% word-label F1 with all five documents valid, compared
with 53.68% for 14B and 30.48% for the original 8B baseline. Thus the larger
models become useful local improvements once their longer answers can finish.
Their region-boundary quality remains weak.

| Model / usable answer budget | Valid sources | Word-label F1 | Box F1 |
|---|---:|---:|---:|
| Qwen3-8B / 4,096 (all generations already reached EOS) | 4/5 | 30.48% | 5.16% |
| Qwen3-14B / 8,192 sensitivity | 5/5 | 53.68% | 19.12% |
| Qwen3-32B / 8,192 sensitivity | 5/5 | 65.52% | 14.22% |
| Compact-ID Gemini teacher / separate teacher budget | 5/5 | 86.18% | 66.34% |

The teacher row is a quality reference, not a matched decoding or runtime
condition. Both larger models were evaluated without distillation or thinking.
Their expanded outputs are source-validated, not semantically verified. This
five-document development comparison does not demonstrate generalization.

The 32B longer-answer check peaked at the same 27.58 GiB of allocated tensor
memory as its control. Both larger jobs have finished. Model weights remain
cached on Rask, with no API credentials copied there and no archive data sent
to the model publisher. Thirty relevant tests pass; Python compilation and
tracked-diff whitespace checks pass. Exact inference runners are saved with
each private run and checked against their reported hashes.

For the next local inference experiment, 32B NF4 is the strongest candidate
from these tests. Comfortable inference does not establish comfortable QLoRA
training: optimizer state and training activations must be measured separately,
especially on the longest training examples. No larger model was fine-tuned in
this comparison.

Machine-readable combined results are in larger_qwen_summary.json. The fixed
4,096-token controls and the post-hoc 8,192-token sensitivity remain separate.

A subsequent [content-first 32B error audit](qwen32_error_audit_2026_12_04.md)
applies Tim's analysis-label merge and de-emphasizes exact boxing. It finds
80.18% source-word role F1 after that merge, with translation, context/item and
person-information errors as the main remaining priorities. This is a separate
rescoring view of the same predictions, not a new inference or training run.
