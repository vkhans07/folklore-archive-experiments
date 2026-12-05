# Setup and first run

Use the [README](../README.md) for the project overview and the [experiment index](experiments.md)
for results. Run commands from the repository root unless a server working
directory is shown. This is a research checkout: editable installation and the
adjacent config/ directory are expected; a standalone wheel is not a supported
self-contained application.

## Local environment

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
python -m unittest discover -s tests -v
```

Python 3.9+ is supported locally. The core dependencies in pyproject.toml cover
PDF reading/rendering, JSON schemas, environment loading and provider clients.
Optional extras: data adds S3 retrieval and sklearn; audit adds sklearn and the
standalone tokenizer; dev includes all CPU test dependencies. They do not install
the GPU training stack. Pinned audit requirements are also available in
finetuning/requirements-audit.txt. CUDA experiments use Python 3.12 separately.

## Credentials

```bash
cp .env.example .env
```

Populate only the keys for providers you will invoke:

| Variable | Consumer |
|---|---|
| ANTHROPIC_API_KEY | Anthropic direct API adapter |
| ANTHROPIC_WORKSPACE_ID | Optional workspace selection when required by the account |
| OPENAI_API_KEY | OpenAI Responses adapter |
| GEMINI_API_KEY | Gemini Developer API adapter and distillation teacher |

Shell variables override .env; model_settings loads the file with override=False.
config/models.json and .env.example enumerate model aliases and overrides.
Generation overrides include FOLKLORE_MAX_TOKENS and FOLKLORE_TEMPERATURE;
transport overrides include FOLKLORE_TIMEOUT_SECONDS, FOLKLORE_MAX_ATTEMPTS and
FOLKLORE_INITIAL_BACKOFF_SECONDS. Model-specific thinking/reasoning overrides
apply only to models with those fields. Legacy Vertex adapters remain in the
code; the checked-in model configuration uses direct APIs.

Do not put secrets into commands, notebooks, documentation or model manifests.
Run payloads omit API authentication headers, but contain source text and remain
private. An expired/invalid key is an access error, not an extraction failure.
Never copy .env or an AWS credentials file to a shared GPU machine for these
experiments: download source data locally, then stage only necessary inputs.

## Restore private benchmark inputs

The [data guide](data.md) describes authorized sources. Restore the five PDFs
and annotation export(s) under JSONs/ according to config/manifest.json. Keep
byte identity and expected counts when reproducing historical results.

```bash
python -m folklore_eval prepare
```

This extracts an existing PDF text layer and normalized word geometry into
outputs/inputs/. It does not OCR image-only pages. Missing PDFs and ambiguous
source mappings fail explicitly. Source hashes bind predictions to inputs.

## First provider request

Start with one document and one model. Dry-run saves a request preview but makes
no paid call; it still requires the private prepared input.

```bash
python -m folklore_eval predict --target regions --prompt-version regions_v4 \
  --phase development --model gemini_flash \
  --doc 00002_56_Thailand_Folkspeech__38.pdf --dry-run

# Omit --dry-run only when ready for a paid request.
python -m folklore_eval predict --target regions --prompt-version regions_v4 \
  --phase development --model gemini_flash \
  --doc 00002_56_Thailand_Folkspeech__38.pdf
python -m folklore_eval evaluate --target regions --prompt-version regions_v4 \
  --phase development --model gemini_flash --doc 00002_56_Thailand_Folkspeech__38.pdf
python -m folklore_eval report --target regions --prompt-version regions_v4 \
  --phase development
```

Use explicit target/version/phase throughout. The CLI default is archive JSON,
not region labeling. Omitting --model or --doc can select the whole configured
matrix and cause multiple paid requests. Resume retains completed malformed
outputs too; --no-resume makes a separate preserved attempt.

For server setup and open-weight inference, continue with [training.md](training.md).
