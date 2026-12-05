#!/usr/bin/env bash
set -euo pipefail
umask 077

TRAINING_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export HF_HOME="$TRAINING_ROOT/cache/huggingface"
export HF_HUB_DISABLE_TELEMETRY=1
export HF_HUB_OFFLINE=1
export WANDB_DISABLED=true
export TOKENIZERS_PARALLELISM=false
mkdir -p "$TRAINING_ROOT/artifacts" "$TRAINING_ROOT/cache"
if [[ ! -x "$TRAINING_ROOT/.venv/bin/python" ]]; then
  python3 -m venv "$TRAINING_ROOT/.venv"
fi
PYTHON="$TRAINING_ROOT/.venv/bin/python"
export PATH="$TRAINING_ROOT/.venv/bin:$PATH"
"$PYTHON" -c 'import platform, sys; assert sys.version_info[:2] == (3, 12), "Python 3.12 required"; assert platform.system() == "Linux" and platform.machine() == "x86_64", "Linux x86_64 required"'
"$PYTHON" -m pip install --upgrade pip
"$PYTHON" -m pip install 'torch==2.11.0' --index-url https://download.pytorch.org/whl/cu128
if [[ -f "$TRAINING_ROOT/requirements.lock.txt" ]]; then
  "$PYTHON" -m pip install -r "$TRAINING_ROOT/requirements.lock.txt"
else
  "$PYTHON" -m pip install -r "$TRAINING_ROOT/requirements.txt"
fi
"$PYTHON" -m pip check
"$PYTHON" -m pip freeze --all > "$TRAINING_ROOT/artifacts/requirements.resolved.txt"
"$PYTHON" -m pip inspect > "$TRAINING_ROOT/artifacts/pip-inspect.json"
"$PYTHON" -m accelerate.commands.env > "$TRAINING_ROOT/artifacts/accelerate-env.txt"
printf 'Environment installed at %s\n' "$TRAINING_ROOT/.venv"
