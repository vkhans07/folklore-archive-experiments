# First completed Qwen QLoRA classification experiments

Two Qwen3-8B QLoRA adapters now train and evaluate successfully. Uniform sampling
improves accuracy but reduces fine-genre macro F1. A class-balanced sampling
policy largely restores that macro F1 and improves language/coarse-genre scores.
These are three-field classification models, not full-record archive extraction.

## Paired validation results

398 training records, 50 grouped validation records, one seed. No test evaluation.
All model evaluations use the same cleaned-text inputs, taxonomy prompt, native
context, NF4/BF16 preparation and JSON-schema-constrained deterministic decoding.

| Task | TF-IDF accuracy | Base Qwen | Uniform QLoRA | Balanced QLoRA |
|---|---:|---:|---:|---:|
| Fine genre | 30% | 34% | 62% | 58% |
| Language of origin | 28% | 26% | 46% | 48% |
| Coarse folder genre | 72% | 48% | 86% | 92% |

| Task | TF-IDF macro F1 | Base Qwen | Uniform QLoRA | Balanced QLoRA |
|---|---:|---:|---:|---:|
| Fine genre | 2.4% | 41.4% | 35.8% | 41.9% |
| Language of origin | 9.3% | 49.1% | 54.0% | 60.0% |
| Coarse folder genre | 36.5% | 44.8% | 52.0% | 69.8% |

Macro F1 averages over labels present in validation, with the same label set
across comparisons. The base and both QLoRA adapters each have 50/50 schema-valid outputs.
These are scores against unverified Mongo labels, not adjudicated source truth.
Fine genre and region-label F1 are different tasks and cannot be compared directly.

The uniform adapter corrects 18 previously wrong genre predictions and loses 4
previously correct ones. It predicts Superstition 14 times (base: 5) and shifts
several Folk Metaphor predictions toward Metaphor, reflecting the training
label distribution and inconsistent distinctions in the archive taxonomy.
Class F1 falls for Christmas Rhyme, Expression, Folk Metaphor, Folk Saying and
Rhyme. Christmas Rhyme has no training examples; two validation genre classes
are absent from training. More epochs alone cannot teach an unseen class.

The balanced comparison uses inverse-square-root training genre-frequency
sampling with replacement and the same 398-draw/50-update budget. It starts from
the original base rather than continuing the uniform adapter. Its draws expose
206 distinct training records; the uniform run exposes all 398 once. Sampling
uses training labels only. Both class frequencies and replacement change, so
this compares two sampling policies rather than isolating weighting alone.

Relative to the base, balanced sampling corrects 15 genre errors and loses 3
previously correct predictions. Fine-genre macro F1 is essentially back at the
base level, not a substantial demonstrated improvement. Language and coarse
macro F1 improve more. With only 50 validation records and one seed, retain
both artifacts and treat selection as development evidence. The balanced model
is a useful candidate when class-balanced performance matters; uniform retains
higher fine-genre accuracy.

## Training and artifact verification

- Base: `Qwen/Qwen3-8B`, pinned revision
  `b968826d9c46dd6066d109eabc6255188de91218`.
- NF4 double quantization, BF16 compute, LoRA rank 8 / alpha 16, all attention
  and MLP projection targets; 21,823,488 trainable parameters.
- One epoch, batch 1 / accumulation 8, learning rate 2e-4, three warmup steps,
  seed 42. Maximum training sequence: 2,071 tokens; no input truncation.
- Input tokens are masked from loss; only assistant label tokens are optimized.
- Uniform training: 50 updates in 189.9 seconds, finite training loss 0.1833,
  peak allocated GPU memory 14,393 MiB. Balanced training: 189.2 seconds, finite
  loss 0.1900 and the same peak memory. Timing is hardware/load dependent.
- Initial December 1 attempt completed the base evaluation but failed before
  training on the removed Transformers `warmup_ratio` argument. That attempt is
  preserved. The corrected runner validates hashes, IDs and targets before
  reusing the baseline, and resets the seed before training.
- Both adapters have 252 nonzero LoRA B matrices. Fresh model processes
  reloaded each adapter and exactly reproduced three validation responses per
  model. Local artifact hashes match the verified server artifacts.
- Local adapter SHA-256 matches the verified server artifact:
  `193e417ef0d2ade26267faa2724125c1190467b61957cf9338ee7a360393801a`.
- The standalone `predict.py` command also reproduces a saved validation prediction.

The adapter weights are about 83 MiB; base weights are a separate dependency.
Local artifacts: `finetuning/local/classification-pilot/adapter/` (uniform) and
`finetuning/local/classification-pilot-balanced/adapter/` (balanced).
Rask counterparts are `~/folklore-training/classification-pilot-v2/adapter/`
and `~/folklore-training/classification-pilot-balanced/adapter/`.
The folder includes the tokenizer and a task specification without training data.
Usage and exact procedures: `finetuning/classification/README.md`.
Private predictions, paired analysis, logs and reload verification remain under
`finetuning/local/classification-pilot/`. The exact uniform runner is preserved
there as `uniform_runner.py` and matches the reported runner hash.

## Source recovery and remaining full-record limitation

Berkeley S3 access works. All 214 item PDFs present in the three available item
folders have now downloaded (560 pages). 212 contain text layers; the other two
were rendered/inspected and English OCR was run, with limited usefulness for
Cyrillic handwriting. Content retrieval across all 498 cleaned records against
the 212 text-layer candidates found no strong renamed-source matches.
The strongest apparent renamed match shared a header/context passage but had a
different folklore item; no alias or training pair was created.

Bucket versioning reports no enabled versioning; the inspected XML root has
only its current XML version, with no recoverable PDF version.

The exact source coverage is still 11 of 496 Mongo paths, totaling 17 pages;
485 remain missing. Six similarly named root objects are XML scan manifests,
not PDF contents, and their TIFF references are absent from the bucket listing.
No recovered PDF byte hash crosses the frozen split boundary.
Full-record SFT is still withheld because of missing sources, shared-PDF targets
and unverified label provenance. Header fields are omitted from the narrower
classification task, never trained as null.

The prior single-document thinking/schema pilot is also complete: all four
archive conditions pass the original strict contract after decoder fixes.
See `qwen_thinking_pilot_2026_12_01.md`; archive content accuracy is unmeasured.

## Practical next step

Review rare-class definitions and collect training examples for missing classes.
Keep both accuracy and macro F1 in model selection. Source collection remains
the main blocker for full JSON extraction: 485 expected PDF paths are absent
from this bucket.

## Completion checks

Both adapters and their exact runner files were retrieved and hash-checked.
Independent reload checks passed for both; the reusable prediction CLI passed
for the uniform adapter. All 21 targeted dataset, evaluation, inventory and
schema-compatibility tests pass. Local `pip check` passes. Experiment workers
have exited; no deployment, model publication or test-set scoring was performed.
