#!/usr/bin/env bash
# Build shailensobhee1/vllm-sr-workshop:radeon from the repo root.
#   MODELS_DIR must hold:  hf/hub/models--Qwen--Qwen3.5-{2B,4B,9B}  (HF cache layout, real files)
#                          models/model-runtime/models--vllm-sr--vela3-fast   models/tokenizers/Qwen/...
# Get them once with:  HF_HOME=$MODELS_DIR/hf hf download Qwen/Qwen3.5-{2B,4B,9B}
#                      and `vllm-sr serve` (it downloads the decision model into configs/models/).
set -euo pipefail
cd "$(dirname "$0")/.."
MODELS_DIR=${MODELS_DIR:?set MODELS_DIR}
TAG=${TAG:-shailensobhee1/vllm-sr-workshop:radeon}
for m in 2B 4B 9B; do test -d "$MODELS_DIR/hf/hub/models--Qwen--Qwen3.5-$m/snapshots"; done
test -d "$MODELS_DIR/models/model-runtime/models--vllm-sr--vela3-fast/snapshots"
# Everything must be world-readable: the image never chmods the weights (that would copy them into a 2nd layer).
bad=$(find "$MODELS_DIR" ! -perm -o=r | head -3); [ -z "$bad" ] || { echo "not world-readable: $bad" >&2; exit 1; }
docker buildx build --load -f deploy/Dockerfile --build-context models="$MODELS_DIR" -t "$TAG" \
  --label org.opencontainers.image.source=https://github.com/shailensobhee/vllm-sr-workshop-radeon \
  --label org.opencontainers.image.revision="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)" .
docker image inspect "$TAG" --format 'built {{.Id}} size={{.Size}}'
