# Self-hosted open-model benchmark

This workflow downloads and runs open-weight models on Rask using the existing
five-PDF benchmark. It does not fine-tune them or call commercial inference APIs.

## Models

| Publisher | Model | Approximate parameters |
|---|---|---:|
| Microsoft | [Phi-4-mini-instruct](https://huggingface.co/microsoft/Phi-4-mini-instruct) | 3.8B |
| Alibaba/Qwen | [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) | 8.2B |
| Mistral AI / NVIDIA | [Mistral-NeMo-Instruct-2407](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407) | 12B |

These are ungated instruct models from the publishers' repositories. The
download script pins each repository to its resolved commit before fetching
weights. It does not execute repository Python code (`trust_remote_code=False`).
Exact revisions and local snapshot paths are recorded in `resolved_models.json`.

## Conditions and comparison limits

- Both archive JSON extraction (`archive_v3`) and region labeling (`regions_v4`)
  use the existing frozen prompts and the same five prepared PDF inputs.
- Input JSON is losslessly compacted: every text value, word box, coordinate,
  page and metadata field remains unchanged. Tests check semantic equality and
  retain both the original input hash and the compacted input hash. The
  existing API baselines used pretty-printed JSON, so their input tokenization
  differs.
- No reference annotation exports or expected annotation counts are included
  in the inference bundle. References are read only by the local evaluator.
- All models use NF4 double quantization, BF16 compute, SDPA attention, greedy
  decoding and seed 42. Qwen's thinking mode is disabled; publisher-documented
  YaRN scaling extends its context to 131,072 tokens. This is recorded in each
  run. The other models retain publisher context settings.
- Mistral's tokenizer uses the Transformers-recommended regex fix.
- The output cap is 16,384 tokens and the generation time limit is 900 seconds
  per request. Some existing API runs used a 65,536-token cap. Full input is
  never truncated; over-context inputs fail before inference. Truncated output
  remains a failed output, even if a JSON fragment can be recovered.
- Phi's first unguarded archive response consumed all 16,384 output tokens by
  repeating a phrase. Its original raw output is preserved in `results-nf4/`.
  The final complete Phi run is under `results-nf4-guarded/`, using failure-only
  runtime guards. The initial guard detected exact periodic suffixes after at
  least 512 generated tokens; later versions also detect repeated annotation
  objects. A guard stop marks the result failed/truncated and does not repair
  or improve an answer. The evaluator uses this explicit final Phi
  condition and retains all of its successful and failed outputs. Unfinished
  or truncated Qwen/Mistral cases were subsequently continued with the same
  guard, while all original EOS responses were retained regardless of JSON
  validity. The evaluator always selects a guarded continuation when one
  exists for a case and lists the superseded attempt; it never chooses between
  attempts based on the better score. Selected-attempt timing excludes time
  spent on superseded attempts.
  Guard version 1 checked short exact periodic suffixes. Version 2 expands
  the lookback to 4,096 generated tokens and also detects three identical
  annotation objects. Completed version-1 responses are retained; only
  unfinished cases move to version 2. The latter records its version and
  runner/helper hashes.
- The final unfinished Mistral cases also enable a strict-object-prefix guard.
  Both benchmark contracts require a JSON object. Once the first non-JSON-
  whitespace character is something other than `{`, appending more tokens
  cannot produce a valid bare JSON object. Those definite format failures stop
  early with finish reason `non_json_prefix`; they remain failed outputs.
- The validators are unchanged: no Markdown-fence removal, JSON repair,
  field coercion or guided decoding. Some commercial APIs used native JSON
  mode, so format compliance is not an isolated model-weight comparison.
- This is a zero-shot comparison. No few-shot exemplars are introduced, since
  no frozen few-shot condition was supplied for this benchmark.
- These five PDFs have already been used in prompt development. They are an
  external diagnostic relative to the 498-record dataset, not untouched test
  data. The current repository integrity file specifies 104 region annotations.

Archive results report JSON parsing and schema compliance, not field accuracy:
there is no human archive-record reference set for these five PDFs. Region
results reuse the current region scorer, including its containment exemptions,
and additionally report strict box F1 without those exemptions. Word-label F1
and box F1 measure different things and are reported separately.

## Artifacts

Code and model IDs live in this directory. Benchmark input text, model outputs,
requests and evaluation results remain in Git-ignored
`finetuning/local/open_models/`. On Rask, the runner lives at
`~/folklore-training/local-models/` and model files are cached under the training
project's Hugging Face cache.

Every request saves its full prompt, raw response, token counts, finish reason,
timing, memory use, model revision and runtime versions. The runner records a
configuration hash and resumes only matching completed runs, including invalid
outputs; it does not silently choose a better response from several attempts.

## Reproduce

Prepare the input bundle on the Mac, where the existing benchmark lives:

```bash
.venv/bin/python -m finetuning.local_models.prepare_requests
```

Copy the scripts, `models.json` and the resulting `requests.json` to Rask's
`~/folklore-training/local-models/` directory. In the training environment:

```bash
source ~/folklore-training/activate.sh
cd ~/folklore-training
python local-models/download_models.py
python local-models/download_models.py --weights
python local-models/launch.py
```

Downloading explicitly enables Hub network access for publisher model files.
Inference forces offline mode. `launch.py` runs Phi then NeMo on GPU 0 and Qwen
on GPU 1, with one loaded model per GPU. Check GPU availability before starting
on the shared server.

Copy `results-nf4/` back into `finetuning/local/open_models/`, then run:

```bash
.venv/bin/python -m finetuning.local_models.evaluate_outputs --overlays
```

The evaluator writes `evaluation/report.md`, per-document metrics, aggregate
metrics, a reference audit, existing API baselines and `coverage.json`. The
`--overlays` flag reuses the existing PDF overlay renderer to show references
in green and predictions in red under `evaluation/overlays/`. The
expected matrix is 30 runs: three models × five PDFs × two tasks. Coverage is
explicit so partial or failed runs cannot look like a completed benchmark.

For Phi's final condition, once GPU 1 is free:

```bash
CUDA_VISIBLE_DEVICES=1 python local-models/run_benchmark.py \
  --requests local-models/requests.json --out local-models/results-nf4-guarded \
  --model phi4_mini_3_8b --repetition-guard
```

Copy that guarded-results directory back alongside `results-nf4/`. The local
evaluator selects guarded continuations when present, without overwriting
initial attempts. `run_pending_guarded.py` prepares and runs pending cases after
the prior workers have stopped, retaining completed guarded responses
(including failures) and every completed original EOS response. It accepts
`--models`, `--gpu`, and `--strict-json-prefix-guard`. Incomplete prior guarded
attempts move to `guarded-prior-attempts/` and are listed in
`continuation-audit.jsonl`.

The final Mistral continuation used:

```bash
python local-models/run_pending_guarded.py --models mistral_nemo_12b \
  --gpu 0 --strict-json-prefix-guard
```

`models.json` now pins the exact publisher revisions used in this run. The
resolved manifest additionally records local cache paths and download status.

### Qwen thinking pilot

`prepare_ablations.py` freezes a reference-free Thailand-only pilot.
`run_ablations.py` compares NF4 thinking off/on, BF16 thinking on, BF16
with JSON-schema decoding, and BF16 with schema-constrained word spans.
All conditions use native context (no YaRN), seed 42 and identical sampling
(temperature 0.6, top-p 0.95, top-k 20). The non-thinking control deliberately
holds sampling constant rather than using its separate recommended recipe.
Thinking stops naturally at `</think>`; the final answer then continues from
that exact token history. Grammar applies only to final answers. Each stage
allows 8,192 tokens and 300 seconds; unfinished thinking is a failure, never
silently forced closed. These are bounded exploratory budgets, smaller than
Qwen's general 32k output recommendation.

The word-span condition supplies the same OCR words and boxes with stable IDs.
The model selects inclusive contiguous word ranges; Python derives source
text and union boxes. Reversed/cross-page/unknown spans fail validation.
Labels and segmentation remain model predictions. No reference annotations
or expected counts are supplied. Archive accuracy cannot be measured without
field references; its score is strict contract compliance only.

LM Format Enforcer 0.11.3 requires a compatibility alias for the relocated
Transformers `PreTrainedTokenizerBase`; the alias lives only in the runner.
`evaluate_ablations.py` applies the existing validators/scorer locally.
Results are under ignored `finetuning/local/open_models/ablations-thinking/`.
