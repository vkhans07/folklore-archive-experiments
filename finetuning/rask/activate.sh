# Source this file: source ~/folklore-training/activate.sh
TRAINING_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$TRAINING_ROOT/.venv/bin/activate"
export HF_HOME="$TRAINING_ROOT/cache/huggingface"
export HF_HUB_DISABLE_TELEMETRY=1
export HF_HUB_OFFLINE=1
export WANDB_DISABLED=true
export TOKENIZERS_PARALLELISM=false
# A future real model download can explicitly set HF_HUB_OFFLINE=0.
unset TRAINING_ROOT
