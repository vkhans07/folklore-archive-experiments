# Qwen thinking, precision, schema and word-span pilot

On the shortest development PDF (Thailand Folkspeech), native-context Qwen3-8B
improves substantially with thinking and structured decoding. It still falls
well short of the saved API baselines. This is one document, one seed, and no
training; these figures are diagnostic, not generalization estimates.

| Qwen condition | Region word-label F1 | Box F1 | Predicted regions | Seconds |
|---|---:|---:|---:|---:|
| NF4, thinking off | 0.0% | 0.0% | 8 | 19.8 |
| NF4, thinking on | 9.1% | 0.0% | 11 | 40.7 |
| BF16, thinking on | 21.0% | 0.0% | 18 | 68.6 |
| BF16, thinking + JSON schema | 47.2% | 0.0% | 12 | 66.4 |
| BF16, thinking + schema + word spans | 46.7% | 7.4% | 9 | 79.9 |

All five region outputs passed the original runtime validator. Word-label F1
uses the existing benchmark scorer; box matching remains much weaker. Word
spans remove invented coordinates and transcriptions by computing both from
source words, but they do not fix wrong labels or region boundaries. Their
input has 8,962 tokens versus 10,152 for the raw-coordinate thinking conditions;
this representation still includes all OCR words and their coordinates.

The paired conditions hold sampling at temperature 0.6, top-p 0.95, top-k 20,
seed 42. All use native context, with YaRN disabled. Thus the first condition
also changes sampling/context from the earlier greedy, static-YaRN comparison;
improvements relative to that earlier run cannot be assigned solely to thinking.
NF4 and BF16 also ran on different GPUs. Only one sample per condition exists.

Reasoning is separated from the final answer at the natural `</think>` token.
JSON constraints apply only to the answer. Each stage has an 8,192-token,
300-second cap; none of these selected region runs hit a cap. Private reasoning
and final outputs remain saved for reproducibility.

The three unconstrained archive conditions all passed strict schema and
filename checks on this document. That measures format compliance, not field
accuracy: no adjudicated archive-field gold set exists for it.
The original constrained archive attempts stopped on two LMFE incompatibilities:
the mixed string/null age enum and the description-only unconstrained geolocation
schema. Both original attempts remain saved as infrastructure failures. Equivalent
schema representations now pass character-level preflight tests for all JSON
geolocation types. The December 4 retry reached EOS, produced 852 answer tokens,
and passed the unchanged strict archive validator (90.0 seconds including reasoning).
All four archive conditions now pass the strict contract on this document;
there is still no adjudicated archive-field accuracy score.

Scripts: `finetuning/local_models/{prepare_ablations,run_ablations,evaluate_ablations}.py`.
Private scores: `finetuning/local/open_models/ablations-thinking/scores.json`.
Model: Qwen/Qwen3-8B, revision
`b968826d9c46dd6066d109eabc6255188de91218` (8.2B parameters).
No source PDFs, targets or model traces are included in this tracked summary.
