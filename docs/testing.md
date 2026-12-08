# Testing, troubleshooting and reproducibility

## Credential-free tests

```bash
python -m pip install -e '.[dev]'
python -m unittest discover -s tests -v
```

The current suite has 62 tests. It uses synthetic data, temporary directories
and mocked provider adapters, not archive PDFs, Mongo/S3 access, model downloads,
API inference or GPUs. Tests cover archive/schema contracts, prompt locks and
routing, settings overrides, provider error/retry behavior, matching, data splits,
source/key checks, degeneration guards, span conversion, schema compatibility,
corpus diagnostics, distillation and content-first audit accounting.

Earlier tests referred to the retired default Vertex settings, real benchmark
files and the pre-containment box policy. Publication preparation updates those
fixtures to the current documented behavior; the evaluator and historical scores
are unchanged. In particular a contained duplicate box can be exempt from box
FP under the chosen policy while its duplicate exact text remains a text FP.
Directional exemption behavior is tested explicitly.

GitHub Actions pins Ubuntu 24.04 (Ubuntu 26.04 has no setup-python build for
Python 3.9) and runs the suite and CLI help on Python 3.9 and 3.12 with read-only
repository permissions. Provider credentials are unnecessary. A passing CPU
suite does not establish CUDA compatibility, live provider/model availability,
private source coverage or extraction accuracy.

## Additional checks

```bash
python -m compileall -q folklore_eval finetuning tests
python -m pip check
git diff --check
```

Use the separate Rask smoke/reload checks in [training.md](training.md) for CUDA.
For a model experiment verify: pinned base revision, dataset/source/prompt/runner
hashes, input coverage without truncation, finite loss, nonzero adapter updates,
checkpoint reload and a completed final report. Keep failed attempts and record
any changes to budget, schema constraints or selection rules.

## Common failures

| Symptom | Meaning / next check |
|---|---|
| Missing JSONs/ PDF or outputs/inputs/ | Private prerequisites are absent; restore authorized sources and run prepare |
| Missing local bundle/tokenizer/split | Follow the staged dependency order in training.md; many research scripts use fixed private paths |
| HTTP 401/403 | Check the provider/account/endpoint/profile outside the repo; do not interpret access errors as model quality |
| S3 object ends .pdf but cannot parse | Inspect file signature and content; some historical objects were XML scan manifests |
| Prompt/schema changed since freeze | Preserve historical lock; define a deliberate new experiment identity rather than bypass checks |
| Resume returns an invalid response | Completed malformed outputs are cached too; --no-resume makes a preserved new attempt |
| Qwen hits generation cutoff | Distinguish token cap, wall time and degeneration; do not repair partial JSON into headline success |
| Exactly 20 generated regions | Check actual decoder schema; the explicit 256 maximum and 21-region parser preflight fix the hidden default |
| Large quadratic attention allocation | Verify BF16 embeddings/norms and supported fused SDPA; CPU tests cannot validate the GPU kernel path |
| Out of GPU memory | Inspect other processes, precision, sequence length and memory fraction; inference fit does not imply training fit |
| High accuracy, weak macro F1 | Check class imbalance, rare labels and validation-only labels |
| High retrieval, low useful-label quality | Inspect role confusion; all-input-word retrieval is a trivial high-scoring baseline here |
| Low box F1, useful content | Prefer word/role and field-level checks; exact segmentation is secondary in the latest rubric |

## Reproduction limits

Public code plus synthetic tests is reproducible without private data. Exact
historical metrics require the same private snapshots, references and stored
run identities. Dependencies and model revisions must be preserved; stochastic
model generation and hardware/library differences can affect results. A fresh
GPU environment rebuilt from the historical lock has not been independently
reverified. Reports identify old incomplete/infrastructure attempts separately
from final completed runs.

The original 50-record archive test split remains unscored. The five-PDF
benchmark and four-source generated validation set are separate development
artifacts. Do not choose prompts, repairs or checkpoints using an allegedly
untouched test set, and do not claim generated-reference agreement is human
accuracy.
