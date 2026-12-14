#!/usr/bin/env bash
# Start one vLLM backend container on the shared vllm-sr-network.
# Usage: start_backend.sh <container-name> <hf-model-id> <port> <gpu-mem-fraction> [extra vllm args...]
#
# W7900 SIMULATION ON MI300X: the 48 GB budget is enforced by giving each backend a
# --gpu-memory-utilization FRACTION OF THE WHOLE DEVICE, so the fractions of all
# backends must sum to <= 48 GB / device-total. On a real W7900 (48 GB) the same
# fractions are rescaled: fraction_w7900 = fraction_sim * total_sim / 48 GB.
set -euo pipefail
name=$1; model=$2; port=$3; frac=$4; shift 4
IMAGE=${VLLM_IMAGE:-vllm/vllm-openai-rocm:v0.35.0}
HF_CACHE=${HF_CACHE:-$HOME/vllm-sr-workshop-radeon/hf-cache}
GPU=${GPU_INDEX:-0}
docker rm -f "$name" >/dev/null 2>&1 || true
docker run -d --name "$name" \
  --network vllm-sr-network \
  -p 127.0.0.1:${port}:${port} \
  --device=/dev/kfd --device=/dev/dri --group-add=video \
  --ipc=host --shm-size=8g \
  -e HIP_VISIBLE_DEVICES=$GPU \
  -e HF_HOME=/hf -e HF_HUB_OFFLINE=1 \
  -v "$HF_CACHE:/hf" \
  --entrypoint vllm "$IMAGE" serve "$model" \
    --host 0.0.0.0 --port "$port" \
    --served-model-name "$model" \
    --gpu-memory-utilization "$frac" \
    --max-model-len 8192 \
    --max-num-seqs 32 \
    "$@"
