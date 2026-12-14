#!/usr/bin/env bash
# Execute the main notebook top to bottom and save the executed copy into docs/.
set -euo pipefail
cd "$(dirname "$0")/.."
# Optional: HF_TOKEN_ENV=/path/to/file containing HF_TOKEN=... (the Qwen3.5 models are public, so this is only for rate limits)
[ -n "${HF_TOKEN_ENV:-}" ] && [ -f "$HF_TOKEN_ENV" ] && { set -a; . "$HF_TOKEN_ENV"; set +a; }
.venv-sr/bin/jupyter nbconvert --to notebook --execute vllm_sr_workshop.ipynb \
  --ExecutePreprocessor.kernel_name=vllm-sr-workshop --ExecutePreprocessor.timeout=3000 \
  --output docs/vllm_sr_workshop-executed-mi300x-48gb.ipynb
