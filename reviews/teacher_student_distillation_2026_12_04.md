# Teacher–student distillation pilot — 4 December 2026

We have a working source-to-teacher-to-student pipeline and two trained students.
Neither student currently replaces the teacher. The immediate practical win is
cheaper teacher inference with compact word IDs and software-derived boxes.

## Paired teacher check

The same five development PDFs, existing 104 reference regions, same Gemini 3.8
Flash teacher, medium thinking, and 32,768 output-token limit were used in both
conditions. One sample per document and condition; no held-out test claims.

| Condition | Valid documents | Word-label F1 | Box F1 | Estimated API cost |
|---|---:|---:|---:|---:|
| Full word coordinates, generated boxes/text | 5/5 | 85.79% | 67.68% | $0.481389 |
| Compact line/word IDs, source-derived boxes/text | 5/5 | 86.18% | 66.34% | $0.199781 |

Estimated cost decreased 58.50%, with comparable development word-label F1.
Input tokens fell from 156,467 to 48,490. Thinking tokens fell from 86,787 to
39,959. Summed request latency fell from 691.3 to 315.7 seconds. These are observed
single-run totals, not controlled latency benchmarks or statistical evidence of
a quality gain. Input and output representations both changed, so the difference
cannot be attributed solely to input serialization.

The teacher gate required all five outputs to pass source/structure validation,
word-label F1 at least 75%, and no more than five percentage points below the
coordinate control. It passed. Structural validity does not establish semantic
correctness.

## Generated training data and split

Selected 24 available PDFs, eight each from Syria, Taiwan miscellaneous, and
Ukrainian poetry. Selection excludes flagged extraction cases, the 182-page
bundle, known duplicate components, and exact benchmark overlap. Documents have
at most five pages and at most 10,000 compact input tokens.

The teacher produced 23 structurally valid documents containing 517 regions;
one malformed response was quarantined without repair. The group split contains
19 training documents / 424 regions and four generated validation documents /
93 regions. Source components and exact normalized collector names are grouped;
generic self-references are excluded from name grouping. No detected source or
collector-name overlap exists between these two partitions. Aliases and
unrecognized duplicates can still escape this conservative grouping.

All labels remain generated, not human-reviewed gold. Only original source
words, geometry and teacher targets go to Rask. Existing benchmark reference
labels and all API/S3 credentials stay local. The original 50-document archive
test partition remains unscored. This pilot targets region labeling; it does not
establish improvements to full archive JSON extraction.

## Student results

All headline results use the same corrected inference protocol and existing local
reference scorer. Invalid documents receive empty predictions, so their missed
labels count against recall. Word-label scoring uses OCR word centers within
boxes; box scoring retains the repository's existing containment exemption.

| Model | Valid documents | Word-label F1 | Box F1 |
|---|---:|---:|---:|
| Qwen3-8B, untrained baseline, NF4, thinking off | 4/5 | 30.48% | 5.16% |
| Qwen3-8B, QLoRA on generated labels | 2/5 | 18.44% | 9.33% |
| LayoutLM, 112.7M parameters, word tagging | 5/5 | 48.15% | 17.56% |
| Gemini compact-ID teacher | 5/5 | 86.18% | 66.34% |

This is an end-to-end comparison, not a capacity-only comparison. Qwen must
interpret a prompt and generate IDs/JSON; LayoutLM receives a fixed task head
and directly predicts roles over source words. The base LayoutLM encoder has no
trained folklore head, so there is no meaningful zero-shot folklore-label baseline
for that architecture. These experiments do not isolate a distillation advantage
over equally sized human-labeled training data.

### Qwen student

Three epochs, rank-8 LoRA, learning rate 0.0002, gradient accumulation four,
19 full training documents, no truncation. Training took 219.0 seconds, 15
optimizer steps, final training loss 0.1524. The saved adapter has 21.8M trainable
parameters on an approximately 8.2B-parameter base.

Vietnam, Taiwan and Turkey hit the 180-second generation limit. Taiwan
repeats identical name spans; Vietnam and Turkey over-fragment passages into
very short spans and fail to finish within the output/runtime budget. Thailand and Anglo completed and scored 49.7% and 88.9% word-label F1,
versus the base model's 38.6% and 77.3% on those same documents. Those two selected
successes do not override the worse five-document end-to-end result. Lower
training loss did not translate into reliable output termination. The separate
four-document generated-validation run likewise completed only one document;
three hit the 180-second limit.

A decoder integration defect was caught: LM Format Enforcer implicitly caps
arrays at 20 without an explicit maximum. The corrected schema permits 256,
and the actual decoder preflight accepts 21 regions. Initial capped outputs are
preserved under arraycap20 names and excluded above. Both base and trained Qwen
were rerun; training targets were never capped. No post-hoc deduplication or
partial-output repair contributes to headline scores.

### Layout-aware student

Pinned microsoft/layoutlm-base-uncased, 112,658,728 parameters including the
custom head. It predicts 20 independent role probabilities and 20 start-boundary
probabilities per word, allowing overlapping roles. Source geometry supplies
boxes. Windows contain 512 WordPieces with overlap 96; assertions verify every
source word is covered. Predictions average first-subword probabilities across
windows; contiguous role spans split at predicted starts and PDF blocks.

Full encoder fine-tuning uses AdamW, encoder learning rate 0.00002, head rate
0.001, capped square-root positive weights, ten epochs over 30 windows. Epoch and
global role threshold are selected solely on the four generated validation
sources. Epoch nine / threshold 0.3 was selected, with 58.02% word-ID F1 against
the generated teacher labels. That agreement is not independent accuracy and is
not directly identical to box-center benchmark scoring.

Training, validation, reload verification and final inference took 18.9 seconds
on an L40S. Warm model inference over the five benchmark sources took about
0.155 seconds total, excluding model loading and PDF/OCR preparation; this is a
single-run measurement, not production throughput. A fresh model loaded from the
saved checkpoint reproduced identical logits. Its 48.15% benchmark F1 is a useful
fast baseline, but substantially below teacher quality. The English uncased
encoder and very small training sample also limit multilingual claims.

## What errors remain

The layout student predicted 421 regions against 104 reference regions, indicating
substantial fragmentation/over-labeling. Its word-label precision is 46.08% and
recall 50.43%; fixing output structure alone does not fix semantic role choice.
Top mismatched word-label pairs are folklore item → informant explanation (537
words), informant explanation → collector annotation (453), and collection
context → collector annotation (108). These are counts of mismatched role pairs,
not independent document errors or proof of a particular cause.

Training contains only two informant-region regions and zero folklore-language
regions. Other label counts range from 10 to 48. Coverage and domain differences
are plausible contributors, alongside ambiguous speaker attribution, teacher
noise and the short encoder's local context. The benchmark contains countries
and layouts beyond the small training pool. More data and targeted human review
are needed to distinguish these causes experimentally.

## Cost and verification

The shared budget ledger accounts for $2.046904 in estimated costs/reservations,
within the $10 cap. This includes $1.046698 for 24 corpus-label requests, paired
teacher checks, one truncated smoke request, and a $0.254305 reservation retained
for a timed-out request whose billing is unknown. These are API usage estimates,
not an invoice; GPU costs are excluded. No retries were silently billed.

Thirty relevant distillation/data/model tests pass. The actual Rask decoder
integration accepts a 21-region response. LayoutLM checkpoint reload passes. Independent Qwen adapter reload also reproduces
both completed benchmark responses exactly; 252 LoRA B matrices are nonzero.
Wall-clock-truncated responses are excluded from exact replay checks because
their stopping point is time dependent.
The broader pre-publication test run had two failures and four errors in
archive/provider/report/settings/evaluator contracts outside this change; these
were recorded rather than represented as a clean full-suite run. Publication
preparation subsequently replaced private test fixtures with synthetic inputs
and updated stale provider/containment expectations: all 59 tests now pass,
without changing the evaluator or these historical experiment metrics.

## Artifacts and next experiment

Private reproducibility artifacts are under finetuning/local/distillation-v1/:
bundle.json, student_dataset.json, budget.json, teacher_benchmark_scores.json,
student_benchmark_scores.json, error_analysis.json, teacher raw responses/usage,
and review/index.html with source overlays for all 23 generated documents.
The generated-label overlays require semantic review before calling them gold.

Saved local checkpoints: student/distilled/adapter/ and
student/layoutlm/checkpoint.pt. Rask has the same artifacts under
/e1/home/vkhans/folklore-training/region-distillation/. Model revisions, runner
hashes and dataset hashes are recorded in reports. Training code is in
finetuning/distillation/; the workflow is documented in its README.

The next useful experiment is to expand and diversify the generated training
set from the audited available PDFs, manually correct a small group-held-out
set, and target the three speaker/content distinctions above plus missing labels.
Use the fast tagger for proposals and the strong teacher or a reviewer for
ambiguous passages. Measure a learning curve and quality/cost tradeoff before
claiming replacement. The compact teacher protocol is usable now; neither
student is ready for unattended archive annotation.

Model and implementation references: [LayoutLM model card](https://huggingface.co/microsoft/layoutlm-base-uncased),
[official LayoutLM documentation](https://huggingface.co/docs/transformers/model_doc/layoutlm).
