#!/bin/bash
# Clean-state run of the main notebook: no backends, no router, models already in the cache.
# Writes the executed copy to docs/. Takes about 10 minutes (first backend start compiles kernels).
set -e
cd "$(dirname "$0")/.."
.venv/bin/vllm-sr stop >/dev/null 2>&1 || true
.venv/bin/python -c "import agent_utils as a; a.stop_fleet()"
.venv/bin/jupyter nbconvert --to notebook --execute agent_routing_workshop.ipynb \
  --ExecutePreprocessor.timeout=3600 --ExecutePreprocessor.kernel_name=vllm-sr-agent-workshop \
  --output docs/agent_routing_workshop-executed-mi300x-48gb.ipynb
echo "executed copy: docs/agent_routing_workshop-executed-mi300x-48gb.ipynb"
