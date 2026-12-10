# Qwen and Moonshot failure audit, December 8, 2026

Qwen has measurable annotation-role and coverage errors. Moonlight shows a
source-grounding failure in a short diagnostic. Kimi has not yet passed a credible
inference preflight for this task. These findings have different evidential scopes.

The audit recomputes Qwen errors from frozen source word IDs, merges teller and
collector analysis downstream, preserves original references, compares teacher
outputs on the same sources, and separates misclassification from omission.
It reuses the prior ten-page visual review and eight reviewed cases. It adds
fresh tokenizer parity checks and one unconstrained Moonlight diagnostic.
No reserved-review documents were used. Reference ambiguity remains unadjudicated.

## Qwen's remaining failures

Qwen's merged-role counts are 2,085 true positives, 425 false positives and 606
false negatives. Of the false negatives, 437 (72.1%) are words selected under an
incorrect role and 169 (27.9%) are words never selected. Most remaining failures
therefore concern document function and person attribution, with substantial
omissions in two sources.

| Error | Word-role assignments | Interpretation |
|---|---:|---|
| Analysis labeled as folklore item | 129 | Commentary absorbed into the story/proverb |
| Collection context labeled as analysis | 87 | How material was learned/told confused with its meaning |
| Collection context labeled as item | 80 | Collection circumstances absorbed into item text |
| Analysis labeled as collection context | 55 | Meaning confused with collection circumstances |
| Translation labeled as item | 34 | English version loses its translation provenance |

These confusion counts are nonexclusive when a word receives multiple predicted
roles. They should not be summed as independent errors without checking overlaps.
The item label accounts for 244 of 425 false-positive word-role assignments
(57.4%). Item recall is 97.4%, but precision is 79.5%. This overinclusive behavior
can produce an apparently complete extraction with incorrect archive structure.
Collection-context recall is 44.6%; merged analysis recall is 79.6%.

Source-reviewed examples from the earlier case ledger establish concrete causes
of disagreement. Taiwan's holiday commentary is labeled as item text, and its
account of learning the story becomes analysis. Vietnam's TEXTURE section becomes
item text. Thailand's explanation continues inside a paragraph that changes
function, and Qwen keeps the context label across the transition. Section/function
tracking and transitions within paragraphs are plausible weaknesses. The current
experiments do not isolate training data, quantization or model size as causes.

Qwen emits no translation spans. All forty reference translation word assignments
are missed, thirty-four under the item label and six unselected. The Turkish
original is omitted while its English translation is selected. A downstream
consumer may therefore lose both language provenance and original source content.

Names and addresses need two measurements. With informant/collector roles kept
exact, an attribution swap is an error. Pooling both roles covers 45 of 65 reference
identifier words, leaving twenty uncovered. Twelve are unselected; eight have a
nonidentifier role. Pooling fixes attribution swaps but cannot recover omissions.
Repeated headers and collector footers are concrete weak points. The specialist
hybrid covers 61 of 65 annotated identifier words with 73.5% precision on the same
sources. Neither reference inventory establishes complete narrative PII coverage.

Genre/origin labels are also weak, but there are only five reference genre words
and four origin words. Some predictions express the right geographic concept
elsewhere in the document or combine genre and origin. A normalized field-value
check with evidence is required before assigning semantic country/type accuracy.

## The aggregate score hides document variation

| Development source | Qwen role F1 | Wrong-role misses | Unselected misses | Teacher role F1 |
|---|---:|---:|---:|---:|
| Vietnam | 90.05% | 103 | 78 | 99.17% |
| Taiwan | 53.63% | 209 | 11 | 97.24% |
| Turkey | 80.24% | 9 | 80 | 94.64% |
| Thailand | 49.84% | 83 | 0 | 81.70% |
| Anglo/Vietnamese proverb | 87.17% | 33 | 0 | 96.20% |

The overall word-weighted F1 is 80.18%, while equal-document F1 is 72.19%.
Removing Vietnam drops the aggregate to 66.23%; removing Taiwan raises it to
85.69%. This is a sensitivity check on five development documents, not a confidence
interval or held-out estimate. Thailand is difficult for the teacher too, consistent
with OCR/reference issues or document ambiguity contributing to model errors.

The earlier 65.14% fine-role score includes a large teller/collector analysis
attribution disagreement. Some reference labels contradict explicit attribution in
the source. Merging analysis removes much of that disagreement. Remaining errors
above already use that merge. Geometry changes only about 0.38 percentage points
in the original fine score. More precise rectangles cannot address the primary
semantic failures.

Thirteen automated OCR/reference mismatch flags remain review candidates. Thai
script extraction and handwriting are visibly noisy in the earlier source review.
Since predicted text is derived from selected IDs, an OCR defect can enter the
archive even with correct span selection. Image-backed transcription needs a
separate check. None of these flags was silently relabeled.

## Moonlight findings

Several setup failures were ours to correct: the generic training preparation
helper expanded inference weights to FP32; the tokenizer needed tiktoken; and the
initial segment preparation counted a tokenizer result container instead of actual
IDs. Those attempts are excluded from task-quality comparisons. Corrected segments
respect the 8,192-token native context and preserve source word IDs.

The completed constrained diagnostic on the first 3,746-token segment produced
3,903 tokens over 180.12 seconds, then failed without EOS. Its tail is repeated
whitespace. A fresh unconstrained run on that same segment, with 512 output tokens
and a 60-second ceiling, produced 512 tokens in 17.84 seconds and stopped at the
answer cap. Its prefix reproduces the constrained run's label/ID pattern.

In both outputs, the model assigns successive role names to successive word IDs.
It treats an origin adjective as a collector name and a profile occupation as item
text. The labels follow much of the definition order in the prompt. This supports
an enumeration/grounding failure that is present without the schema decoder.
It does not establish the cause of the later whitespace loop or prove that every
Moonlight configuration behaves this way. Quantization, greedy decoding, prompt
format and native model conversion remain uncontrolled factors. No whole-document
or whole-benchmark Moonlight F1 is reported.

A useful next diagnostic is a tiny source with known roles under publisher-default
sampling and a pinned compatible runtime, then the same source with greedy decoding
and the schema decoder. Only after those checks should the full archive benchmark
be rerun. The current negative pilot cannot rank the entire Moonshot family.

## Kimi findings

The first single-GPU load failed at a 43.19 GiB allocation. Two-GPU plus CPU offload
loaded the weights, but quantized generation failed in Accelerate/bitsandbytes on
an offloaded quantization-state meta tensor. A BF16 fallback loaded across both
GPUs and CPU. Its short JSON smoke test took 65.04 seconds and returned malformed
text. Slow reference implementations were used for Kimi Delta Attention and causal
convolution because optimized kernels were absent. These are deployment/decoding
findings, with no measured folklore annotation accuracy.

The original download filter omitted the publisher's chat_template.jinja. That was
fixed before the completed BF16 smoke test. The audit then compared native and
publisher tokenizers on an English JSON request, multilingual text and serialized
chat markers. Token IDs matched exactly in all three checks. This reduces a basic
tokenization-corruption hypothesis. It does not validate all tokenization paths,
model conversion, numerical equivalence or optimized kernel behavior.

The next credible Kimi result requires a known-compatible runtime with its intended
kernels, a verified official chat template, a successful simple instruction test,
and a small source-grounding test before scored inference. The current CPU-offload
fallback is expensive and weak evidence about model quality. Earlier statements
that Kimi failed a smoke test describe this particular configuration.

## GLM and Gemma candidates

Read-only configuration access succeeded on Rask for official GLM-4-9B-0414,
GLM-4-32B-0414 and GLM-4.7-Flash. The dense 9B and 32B models are useful baselines
with fewer MoE/offload complications; actual memory fit and inference remain to be
verified. GLM-4.7-Flash is a 31B MoE candidate requiring architecture-aware memory
checks. Its active parameter count does not determine total weight storage.
[Official GLM model card](https://huggingface.co/zai-org/GLM-4.7-Flash)

Gemma 3 12B and 27B instruction models are candidate sizes for quantized Rask runs.
Both official configuration requests returned HTTP 401 under available Rask
authentication. Access requires an authenticated Hugging Face account authorized
for Google's gated repository. No license was accepted on the user's behalf.
A later Gemma comparison should preserve the same source text and reference scoring
while using Gemma's own chat serialization. There are no local GLM or Gemma quality
results yet. [Official Gemma model card](https://huggingface.co/google/gemma-3-27b-it)

## Consequences for the project

Prioritize original/translation distinctions, item/context/analysis transitions,
and header/footer identifier coverage in corrected training examples. The prior
December 7 revised prompts and few-shot condition failed to improve the benchmark,
so new wording alone has no demonstrated benefit. Continue scoring fine labels
internally with the analysis merge downstream until independent evidence supports
a different contract.

For model comparisons, record source integrity, exact token counts, EOS/cutoff,
duplicate/reversed/unknown IDs, role coverage, equal-document scores and person-field
recall alongside word-weighted F1 and cost. Require successful runtime and grounding
preflights before treating a model as a scored competitor. Invalid full-document
outputs remain failures, with diagnostics retained privately. Freeze independent
labels on the reserved sources before drawing general quality/cost conclusions.

Reproduce the added merged-role audit with
`python -m finetuning.open_comparison.failure_audit`. Private output is under
`finetuning/local/open-model-comparison-v1/robust-audit/`. Source excerpts, detailed
case ledgers and raw responses stay private. This is an agent audit based on the
existing visual review and fresh automated checks, with no independent adjudication.
