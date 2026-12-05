# Qwen archive classification pilot

This is a narrow classification experiment, separate from full archive extraction.
Inputs are always the original Mongo `cleaned_full_text`, even for records with
recovered PDFs. Outputs contain only normalized fine genre, language of origin,
and coarse folder genre. Header fields are omitted from this task, never relabeled
as null. Labels remain unverified database annotations.

`prepare.py` reuses the frozen collector/source/text-grouped split and exports
only 398 train and 50 validation records. The test split is not exported to Rask
or scored. Vocabulary comes from the frozen taxonomy; coarse categories come
from training only. The dataset has no source filename or geography in prompts.

`run_pilot.py` uses pinned Qwen3-8B with native context, thinking off, NF4 weights,
BF16 compute, LoRA rank 8/alpha 16 on attention and MLP projections, one epoch,
learning rate 2e-4, effective batch 8, three warmup steps, seed 42. Inputs are masked from the loss.
No sequence is truncated: any training or validation sequence exceeding 4096
is rejected. Rask GPU memory is capped at 45% of one card. No tracking uploads.

The base model and adapted model use the same prompts, NF4 preparation,
JSON-schema constraints, and deterministic decoding. Both are evaluated on
validation only. Fine-genre macro F1 averages over validation-supported labels;
rare and validation-only classes limit its interpretation. Coarse folder genre
is an archive organization target, not a new semantic relabeling of fine genres.

Private data, adapter, logs and predictions are under ignored
`finetuning/local/classification-pilot/`; the server directory is
`~/folklore-training/classification-pilot/`. No credentials are copied to Rask.

Run locally to prepare:

```sh
.venv/bin/python -m finetuning.classification.prepare
```

Then transfer the runner and dataset to Rask and invoke with
`CUDA_VISIBLE_DEVICES=0 ../.venv/bin/python run_pilot.py --root "$PWD"`.
This experiment measures agreement with existing labels, not independently
verified source truth, and is not comparable to region-label F1.

The December 4 retry is isolated at `~/folklore-training/classification-pilot-v2/`.
The original attempt stopped before training because Transformers 5.24.1 no
longer accepts `warmup_ratio`. The runner uses `warmup_steps=3` and checks cached
baseline dataset/revision hashes plus all validation identities and predictions
before reusing it. Random seeds are reset immediately before training.
`verify_adapter.py` independently reloads the adapter, checks that LoRA B matrices
changed from zero, and reproduces three saved validation predictions.

The trained adapter directory also contains `task_spec.json`: the prompt, output
schema, task limitations and pinned base revision, without training examples.
For a new cleaned-text input, run on one Rask GPU:

```sh
CUDA_VISIBLE_DEVICES=1 ../.venv/bin/python predict.py \
  --adapter adapter \
  --base-snapshot /e1/home/vkhans/folklore-training/cache/huggingface/hub/models--Qwen--Qwen3-8B/snapshots/b968826d9c46dd6066d109eabc6255188de91218 \
  --input new-text.txt --output prediction.json
```

The model predicts three classification fields; it does not produce the full
archive record. The base weights remain a separate dependency. The CLI rejects
an unpinned base snapshot, oversized inputs and invalid outputs. A validation
probe reproduced the stored adapted-model prediction through this CLI.

A second isolated run, `classification-pilot-balanced`, samples 398 training
examples with replacement using weight `1/sqrt(training fine-genre frequency)`.
It starts from the same base, resets the same seed, and uses the same optimizer,
50-update budget, prompt and validation evaluation. This is a computational
one-epoch budget, not exposure to every distinct training record. Sampling
weights use training labels only. Both experiments remain development evidence;
no test metric is computed.

Both experiments are complete, with independent reload verification and local
artifact hash checks. Results are in
[the experiment report](../../reviews/qlora_classification_2026_12_04.md).
Uniform/balanced fine-genre accuracy is 62%/58%; macro F1 is 35.8%/41.9%.
Balanced language/coarse-genre accuracy is 48%/92%. These are validation scores
against unverified labels; the test split remains unscored.
