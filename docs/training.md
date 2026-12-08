# GPU experiments and distillation

These instructions describe the tested directory layout on Rask. Substitute an
authorized Linux/CUDA host and account when reproducing elsewhere. Model weights
and private inputs are separate from GitHub. Check free GPUs before every run;
do not interrupt other users' jobs.

## Environment and staging root

The historical server root is ~/folklore-training/ with Python 3.12 and two L40S
GPUs (46,068 MiB reported per GPU). Keep .venv/, cache/huggingface/ and artifacts/
inside that root. Copy the files from finetuning/rask/ into the server root,
then run there:

```bash
bash bootstrap.sh
source activate.sh
python -m pip check
python verify_cuda.py --out artifacts/cuda.json
CUDA_VISIBLE_DEVICES=0 python smoke_qlora.py --out artifacts/smoke-new
```

bootstrap.sh installs into a local virtual environment and does not alter drivers
or system Python. It uses requirements.lock.txt when available and otherwise
requirements.txt; PyTorch is installed separately from its official CUDA wheel
index. The original lock predates later schema-decoder work: also install the
additional pinned lm-format-enforcer==0.11.3 for classification/distillation.
Record a fresh full pip freeze with every experiment. A second clean rebuild of
the historical GPU lock has not been independently tested.

activate.sh enables offline Hub mode and disables tracking/telemetry. Download
scripts explicitly enable network access only to fetch publisher files. Inference
uses cached snapshots, safetensors and no remote repository Python code.
The smoke test uses random tiny model weights and tokens; its success verifies
the environment and checkpoint path, not folklore quality or full-model memory.
See [the environment README](../finetuning/rask/README.md) for NCCL and reload checks.

## Open-weight baseline matrix

On the workstation, with authorized prepared benchmark inputs:

```bash
python -m finetuning.local_models.prepare_requests
```

Stage the Python files and models.json from finetuning/local_models/ into
~/folklore-training/local-models/. Copy only the generated reference-free
requests.json from finetuning/local/open_models/. Do not copy .env, JSONs/,
outputs/, AWS configuration, or benchmark annotation exports.

On the server:

```bash
cd ~/folklore-training
source activate.sh
python local-models/download_models.py --weights
python local-models/launch.py
```

The downloader records publisher commit revisions and snapshot paths in
local-models/resolved_models.json. The baseline launcher runs the configured
Phi/Qwen/NeMo matrix. It does not automatically determine that shared GPUs are
free; inspect nvidia-smi first. Guarded retries and reasoning/precision ablations
are separate conditions in the [component guide](../finetuning/local_models/README.md).

Copy selected results back into the corresponding ignored open_models/ folders:

```bash
python -m finetuning.local_models.evaluate_outputs --overlays
```

Evaluation runs locally so references stay off the server. Preserve initial
failed attempts, selection rules and guard versions; never pick a better attempt
based on its reference score.

## Cleaned-text classification QLoRA

First build finetuning/local/prepared/ from the private Mongo export. Then:

```bash
python -m finetuning.classification.prepare
python -m finetuning.classification.baseline
```

Stage run_pilot.py, verify_adapter.py and predict.py plus the generated dataset.json
in a new server directory directly beneath the training root, e.g.
classification-pilot-v2/. The runner expects the sibling local-models/resolved_models.json
and cached pinned Qwen3-8B weights. It must see exactly one free GPU.

```bash
cd ~/folklore-training/classification-pilot-v2
CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python run_pilot.py --root "$PWD"
CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python verify_adapter.py --root "$PWD"
```

For balanced sampling, use a separate directory with the same dataset and base:
add --balance-genre to run_pilot.py. Do not overwrite the uniform experiment.
--baseline-cache is optional and checks dataset/revision identities before reuse.
Copy the entire report/predictions/adapter outputs back under the matching private
local run directory, then invoke classification.analyze --out PATH as needed.
Only train/validation records are exported. No test examples are read or scored.
This task predicts three labels from cleaned text, not missing header details.

## Corpus and compact-input prerequisites

corpus_audit.py requires source-candidates/, the prepared grouped split, and the
five private benchmark PDFs. It also expects a Qwen tokenizer at
finetuning/local/classification-pilot/adapter/tokenizer.json. This is a historical
path dependency: obtain the tokenizer.json from the same pinned Qwen3-8B snapshot
or the verified classification adapter, and copy just that tokenizer file there.
A classification training run is not intrinsically required for token counting.
Do not substitute another tokenizer without creating a new audit identity.

```bash
python -m finetuning.corpus_audit
python -m finetuning.benchmark_input_audit
```

The second command also reads the frozen local open-model requests.json. These
research scripts use fixed private paths. Reuse the audited snapshot to reproduce
historical identities; a fresh run can produce different source eligibility.

## Teacher labeling and silver dataset

With all prerequisites present, on the workstation:

```bash
python -m finetuning.distillation.prepare
# Paid API calls; shared budget and request reservations are recorded.
python -m finetuning.distillation.teacher --phase benchmark
python -m finetuning.distillation.score
# Requires benchmark_gate.json to pass.
python -m finetuning.distillation.teacher --phase corpus
python -m finetuning.distillation.build_dataset
python -m finetuning.distillation.review
```

The pilot uses Gemini medium thinking and a shared $10 estimated-cost cap. Model,
prices and budget live in the frozen bundle; they are historical configuration,
not live provider guarantees. A timed-out request retains its reserved estimate
when billing is unknown. Structural validity verifies IDs/geometry/JSON, not
semantic label correctness. Do not regenerate the bundle or reset the ledger
mid-run. Generated validation labels are not independent gold.

## Region-student server layout

Create ~/folklore-training/region-distillation/. Stage the source files from
finetuning/distillation/ there and only bundle.json plus student_dataset.json
from the private distillation output. The standalone protocol helper needs two
small source-only namespaces beneath this staging directory:

```text
region-distillation/
  student.py, protocol.py, verify.py, layout_student.py, download_*.py, ...
  bundle.json, student_dataset.json
  finetuning/local_models/prepare_ablations.py
  folklore_eval/validation.py
```

Create the namespace directories and copy just those helpers from the checkout;
no private config, references or credentials belong there. The parent training
root contains .venv/ and sibling local-models/resolved_models.json.

```bash
cd ~/folklore-training/region-distillation
CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python student.py --root "$PWD" --mode base
CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python student.py --root "$PWD" --mode train
CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python verify.py --root "$PWD"

# Separate 112.7M-parameter layout-aware student; no Qwen adapter reuse.
../.venv/bin/python download_layoutlm.py
CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python layout_student.py
```

Qwen uses NF4/BF16 and rank-8 QLoRA. The original pilot has 19 training documents,
three epochs and 15 updates. LayoutLM uses source words/boxes, overlapping
512-token windows and independent role/start flags; checkpoint selection uses
only four silver-validation documents. It verifies a fresh checkpoint reload.
LoRA reload compares completed Qwen responses; wall-clock cutoffs are not exact
replay candidates. All failures remain in the reports.

The LM Format Enforcer default array cap once silently limited output to 20
annotations. protocol.py explicitly sets 256; decoder_preflight.py checks that
21 are accepted by the real parser. Initial capped results are retained under
arraycap20 names and excluded from final comparisons. Never compare those old
outputs to corrected runs as if they shared a decoding protocol.

## Larger Qwen inference

On the server, after the sibling model manifest exists:

```bash
../.venv/bin/python download_larger_qwen.py
../.venv/bin/python launch_larger_qwen.py
```

The launcher waits for pinned 14B/32B downloads, checks target GPUs are idle,
and starts one offline NF4 job per GPU. It writes PIDs and commands. It uses
thinking off, 4,096 answer tokens, a 600-second document ceiling and a 70% process
memory cap. Larger aliases are restricted to base inference in this runner;
these larger models have not been fine-tuned here.

The longest-document sensitivity check used, separately for each model:

```bash
CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python student.py --root "$PWD" --mode base \
  --model qwen3_14b --output-name qwen3_14b_8k --max-seconds 600 \
  --max-new-tokens 8192 --doc-id 00003_Legend_Vietnam__38.pdf
```

Use qwen3_32b / qwen3_32b_8k on a free GPU for 32B. Preserve the control directory.
The larger budget reproduces the original prefix; four completed short-source
outputs are reused only in the explicitly labeled sensitivity aggregate.

## Collect and score

Copy student results, reports, raw failures, exact runners, verification records
and checkpoints to the matching private local directories. Keep model weights
cached on the server; adapters are not replacements for their pinned base weights.
Then run locally:

```bash
python -m finetuning.distillation.score
python -m finetuning.distillation.larger_summary
python -m finetuning.distillation.error_analysis
python -m finetuning.distillation.audit_32b
```

The final command needs the specific saved five-document 32B control/sensitivity
outputs. Its content-first merge rescoring does not retrain a model or change
the original reference contract. Check input/dataset/runner hashes and finite
loss, verify reload, and confirm GPU processes exit before reporting completion.


## Content-first prompt and composition follow-up

See [prompt_pilot/README.md](../finetuning/prompt_pilot/README.md) for the complete
December 7 workflow. It freezes reference-free revised zero/two-shot requests,
a minimal old-prompt/analysis-merge control, and a coarse-label version of the
same silver training split. It also composes completed generalist/specialist
spans and reserves unscored source candidates for later independent review.

    python -m finetuning.prompt_pilot.prepare
    python -m finetuning.prompt_pilot.prepare_minimal
    python -m finetuning.prompt_pilot.prepare_coarse_student
    # Stage the documented runners/data; keep model references on the workstation.
    # Copy finished result directories back before local scoring.
    python -m finetuning.prompt_pilot.score
    python -m finetuning.prompt_pilot.score --root finetuning/local/prompt-minimal-v1
    python -m finetuning.prompt_pilot.collect_coarse
    python -m finetuning.prompt_pilot.score --root finetuning/local/layout-coarse-v1
    python -m finetuning.prompt_pilot.hybrid
    python -m finetuning.prompt_pilot.score --root finetuning/local/hybrid-v1

The prompt runner supports bounded sharing of a previously inspected GPU with
45% process allocation; this differs from the older launcher's idle-GPU check.
Check actual headroom and ownership first and never interrupt unrelated jobs.
Results were not universally better; retain the old components and all failures.
The candidate reservation must stay out of later prompt/training selection.
