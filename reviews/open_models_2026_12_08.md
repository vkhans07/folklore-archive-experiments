# Local DeepSeek and Moonshot pilot, December 8, 2026

All weights were downloaded from publisher repositories and inference ran on Rask.
No provider inference API was used. The five existing development PDFs contain ten
pages. Reserved review candidates were excluded. Exact revisions, responses,
failures and scores are private under finetuning/local/open-model-comparison-v1/.

## Completed results

Primary scores use source word IDs and merge the two analysis roles downstream.
Invalid documents contribute empty predictions. Full document inputs were retained.

| Condition | Role F1 | Valid PDFs | Identifier recall | Generation seconds | Estimated dollars per 1,000 pages |
|---|---:|---:|---:|---:|---:|
| DeepSeek R1 Distill Qwen 14B, constrained JSON | 15.93% | 5/5 | 13.85% | 77.24 | 2.15 |
| DeepSeek R1 Distill Qwen 32B, constrained JSON | 33.32% | 4/5 | 75.38% | 404.87 | 11.25 |
| DeepSeek R1 Distill Qwen 14B, free reasoning | 28.04% | 5/5 | 41.54% | 212.36 | 5.90 |
| DeepSeek R1 Distill Qwen 32B, free reasoning | 23.57% | 4/5 | 72.31% | 431.82 | 11.99 |
| Historical Qwen3 32B | 80.18% | 5/5 | 69.23% | 430.02 | 11.94 |
| Historical paid teacher | 97.12% | 5/5 | See earlier audit | API | 19.98 |

Local costs assume one GPU at USD 1/hour and scale generation time over ten pages.
They exclude startup, downloads, idle time, storage, power accounting and labor.
Teacher cost scales the historical USD 0.19978125 five-PDF run at its recorded API
rates. It is a historical estimate, not current repricing. Shared-host latency and
this tiny source mix limit extrapolation. Actual Rask billing has not been supplied.
At USD 2/GPU-hour the local dollar estimates double, and the 32B constrained run
would cost more than this historical teacher baseline.

Relative to that teacher, quality losses are 81.19, 63.80 and 69.08 F1 percentage
points respectively. Savings per 1,000 pages at USD 1/GPU-hour are USD 17.83,
8.73 and 14.08. Their ratios are approximately 4.55, 7.31 and 4.91 F1 points lost
per dollar saved per 1,000 pages. These ratios describe this source mix and cost
assumption. None of these DeepSeek conditions improves the existing Qwen quality.

## Protocol and failures

The constrained runs reuse the frozen fine-label span prompt, NF4/BF16 and greedy
schema-constrained decoding, with 8,192 answer tokens and 600 seconds per PDF.
They suppress free-form reasoning. The 32B longest-document output has duplicate
spans and is scored invalid. The 14B produces only one span on each of two PDFs.
Structural validity therefore does not establish coverage.

A separate 14B condition removes the schema decoder and permits reasoning, with
16,384 generated tokens and the same 600-second ceiling. Parsing takes text after
a closing think marker and removes an enclosing Markdown code fence when present.
Source-span validity checks remain identical. All raw outputs are retained. This
condition also omits the training-only preparation helper, so it is a practical
alternate inference configuration rather than an isolated causal test of reasoning.
The completed 32B reasoning follow-up is recorded below.

Tokenizer warnings advertise 16K, while the model configuration allows the full
requests used here. No input was truncated. Future work should record both limits
explicitly in preflight rather than relying on the older runner's warning handling.

## Moonshot feasibility checks

Moonlight-16B-A3B-Instruct downloaded at revision
4e735b07a89f73647dfab71ab91b840f362ede5b. Its native context is 8,192 tokens.
A segmented condition retains original word IDs, splits at source line boundaries,
and budgets approximately 3,900 prompt tokens plus 4,096 answer tokens. It yielded
21 segments. The publisher tokenizer code was inspected and used locally at that
pinned revision. A missing tiktoken dependency was installed.

The first loading attempt unnecessarily called a training preparation helper,
which expanded weights to FP32 and exhausted its memory allowance. Removing that
helper allowed inference. The first bounded segment generated 3,903 tokens over
180.12 seconds, failed to reach EOS and degenerated into repeated whitespace.
The process was stopped after this preflight failure. This is an incomplete pilot,
with no whole-benchmark quality or cost ranking. The loaded process occupied about
30 GB beside an existing shared GPU job.

Kimi-Linear-48B-A3B-Instruct downloaded at revision
e1df551a447157d4658b573f9a695d57658590e9. Native Transformers recognizes its
architecture. After installing the missing tokenizer dependency, loading requested
a 43.19 GiB warmup allocation with about 33.9 GiB free and a 31.07 GiB process
allowance, and failed before prediction. There is no Kimi quality score. An
architecture-aware quantized runtime or a separately validated multi-GPU load is
needed before claiming it fits comfortably. The active 3B parameter count does
not represent storage for all expert weights.

All unrelated GPU jobs were preserved. Only our verified Moonlight PID was stopped.
No training or reference labels were sent to a provider. No reserved-review sources
were used. The current next candidate remains the earlier Qwen content component
with its small person-field specialist. These are development findings.

## Follow-up cost accounting

The selected historical Qwen 32B outputs total 430.02 generation seconds across ten
pages, using the expanded-budget Vietnam output and the four earlier completed
outputs. At USD 1/GPU-hour this scales to USD 11.94 per 1,000 pages. Against the
historical teacher estimate, savings are USD 8.03 for a 16.94 F1-point loss, or
2.11 F1 points lost per dollar saved per 1,000 pages. Its generation-only break-even
rate is approximately USD 1.67/GPU-hour. This is descriptive accounting across
historical runs, with different shared-host contention and output budgets. The
prior failed Vietnam attempt is excluded from steady-state successful inference
cost. Reproducing the entire research experiment would also pay that failed-run
cost, startup and other experiments. Small specialist overhead remains unmeasured
in a combined end-to-end run, so hybrid cost is not yet stated.

## Completed 32B reasoning condition

A fourth DeepSeek condition completed all five attempts: free reasoning with 32B,
16,384 generated tokens and 600 seconds per PDF. Four outputs were source-valid.
The longest PDF invented a source word ID and remains invalid. Its merged role F1
is 23.57%, identifier recall 72.31% and precision 83.93%. Total generation time is
431.82 seconds, scaling to USD 11.99 per 1,000 pages at USD 1/GPU-hour. Relative to
the historical teacher this gives a 73.55 F1-point loss for USD 7.98 saved, or 9.21
F1 points per dollar saved. The constrained 32B condition scored higher. Qwen's
80.18% role F1 at approximately the same generation cost remains preferable on
this development benchmark. Four DeepSeek conditions total twenty model requests.

The alternate inference runner is finetuning/open_comparison/run.py, adapted from
the existing student runner with free-reasoning parsing and inference-only loading.
Set OPEN_REASONING=1 for that condition. The runner is staged beside protocol.py
and supplied the frozen bundle and resolved publisher snapshots on Rask. The
local scorer is invoked with python -m finetuning.open_comparison.score. It reuses
existing reference loading and direct word-membership scoring. Private outputs
are not committed. Historical Qwen selected-response costs are computed explicitly.

## Kimi follow-up runtime checks

A bounded device map with 27 GiB per GPU plus CPU offload loaded the model, placing
layers 13–26 and the output head on CPU in the quantized configuration. The initial
download filter omitted the publisher chat_template.jinja file. Fetching that file
at the pinned model revision fixed template loading. Quantized generation then
failed in Accelerate/bitsandbytes when moving a quantization-state meta tensor.
This is a runtime failure rather than evidence about annotation quality.

A native BF16 retry removes quantized offload. It loads with the same bounded
GPU/CPU memory strategy. The runtime warns that causal convolution and Kimi Delta
Attention use slow reference PyTorch implementations because optimized kernels
are absent. This configuration is a feasibility smoke test, not a quality benchmark.

The BF16 smoke test completed: load 22.86 seconds, generation 65.04 seconds with
a nominal 60-second ceiling (checked between generation steps), and response
` JSON : {:return exactly like this:` to the request for `{"ready":true}`. It failed
the requested JSON behavior. Layers 14–26, normalization and the output head were
on CPU. No archive task quality score is assigned to this smoke test. A dedicated
optimized architecture-aware runtime remains necessary before a useful Kimi
comparison; this fallback configuration is not a comfortable candidate for the
current workload. All experiment processes exited and GPU memory was released.

Validation: all 62 existing tests pass, the new Python files compile, and whitespace
checks pass. This round's code and report remain local working-tree additions.
