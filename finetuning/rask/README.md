# Rask training environment

The environment lives at `/e1/home/vkhans/folklore-training/.venv` on
`rask.ischool.berkeley.edu`. Setup is isolated to that project directory; no
system Python packages, NVIDIA drivers or CUDA toolkit installations are changed.
PyTorch wheels supply their own CUDA 12.8 runtime libraries.

The top-level requirements pin PyTorch, Transformers, PEFT, Accelerate,
bitsandbytes, Datasets, TRL, Hugging Face Hub and safetensors. They also include
the PDF, schema, S3 and classifier dependencies used by this repository.
`artifacts/requirements.resolved.txt` records the full installed dependency set.

## Verified result

Verified on November 27, 2026 (Eastern): Python 3.12.3, PyTorch 2.11.0+cu128,
CUDA runtime 12.8, driver 580.178.04, two NVIDIA L40S GPUs.

- BF16 matrix multiplication passed on both GPUs.
- Two-process NCCL all-reduce passed.
- Three NF4/LoRA training steps passed; 28 adapter tensors changed.
- Adapter reload reproduced the reference logits exactly under the same BF16
  inference context; generation passed.
- `pip check` passed. Both GPUs returned to 0 MiB used after verification.

The final run is `~/folklore-training/artifacts/smoke-003/` on Rask. Local copies
of its report and the CUDA/NCCL reports are in `verification/`. The historical installed
package lock is `requirements.lock.txt`; later constrained-decoding experiments
also require `lm-format-enforcer==0.11.3` as documented in the training guide. Earlier smoke directories are diagnostic
artifacts; use `smoke-003/verification.json` as the final result.

## Connect and activate

```bash
ssh vkhans@rask.ischool.berkeley.edu
cd ~/folklore-training
source activate.sh
python -m pip check
```

Activation sets a project-local Hugging Face cache, disables Hub telemetry and
experiment tracking, and starts with Hub offline mode enabled. A future model
download must explicitly set `HF_HUB_OFFLINE=0`. Credentials are not needed for
the environment checks and are not stored by these scripts.

## Verify the environment

```bash
python verify_cuda.py --out artifacts/cuda.json

# Tiny all-reduce check across the two GPUs; run when both GPUs are free.
CUDA_VISIBLE_DEVICES=0,1 torchrun --standalone --nnodes=1 --nproc-per-node=2 \
  verify_cuda.py --distributed --out artifacts/nccl.json

# Select one free GPU. The smoke test refuses visibility of multiple GPUs.
CUDA_VISIBLE_DEVICES=0 python smoke_qlora.py \
  --out "artifacts/smoke-$(date -u +%Y%m%dT%H%M%SZ)"
```

`verify_cuda.py` executes BF16 matrix multiplication on each visible GPU and,
in distributed mode, tests NCCL communication with an all-reduce.

`smoke_qlora.py` builds and saves a tiny two-layer Llama architecture with random
weights locally, reloads it in NF4 double quantization, freezes its base weights,
adds LoRA adapters and runs three Trainer steps with the bitsandbytes paged
AdamW optimizer. It checks finite loss, actual adapter updates, adapter saving
and reloading, inference agreement and generation. TRL's SFT entry points are
also imported to verify their dependencies.

The smoke test uses random token IDs and random base weights. It does not
download a pretrained model, access the archive, send data to a model provider,
or measure extraction quality. Its tiny memory footprint is not an estimate
of full-model training memory. A real 8B run still needs its own model,
tokenizer, sequence-length and memory check.

## Rebuild

Copy this directory's scripts and lock to a new private directory on a compatible Linux
CUDA host, then run `bash bootstrap.sh`. Python 3.12 with `venv` support and a
compatible NVIDIA driver must already be available. The bootstrap installs
PyTorch from its official CUDA wheel index and the locked packages from PyPI,
checks dependency consistency and saves the resolved package list, package
metadata and Accelerate environment report.

The bootstrap prefers `requirements.lock.txt` when present and otherwise uses
the top-level pins in `requirements.txt`. Keep the saved lock alongside each
training run. The initial bootstrap has been exercised on Rask; rebuilding a
second fresh environment from the full lock has not been tested separately.

Implementation follows the official [PyTorch CUDA wheel instructions](https://pytorch.org/get-started/previous-versions/)
and [PEFT quantization guide](https://huggingface.co/docs/peft/developer_guides/quantization).

## Boundaries

The environment smoke check itself uses no archive examples. Later classification
and region experiments staged authorized, reference-free source inputs and
generated targets on this host. Credentials and benchmark annotations stay local.
Full-record fine-tuning remains withheld; see [current training workflows](../../docs/training.md).
