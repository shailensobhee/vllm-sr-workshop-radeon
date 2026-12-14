# vLLM Semantic Router workshop image for AMD Radeon cloud notebooks (Radeon PRO W7900, gfx1100).
#
#   docker.io/shailensobhee1/vllm-sr-workshop:radeon
#
# One pod, no Docker inside it. The image ships, as plain processes:
#   - vLLM 0.34.0 (ROCm, gfx1100 kernels) serving Qwen3.5-2B / 4B / 9B, weights BAKED IN
#     (the platform has no model mount for them; Apache-2.0 weights, offline at runtime);
#   - the vLLM Semantic Router v0.5.0 binary + its CPU decision model (vela3-fast) and server;
#   - the vLLM SR Dashboard v0.5.0, patched to work under the platform's /app/<pod>/ proxy (port 9000);
#   - JupyterLab + sshd exactly as the platform team's template (add_jupyterlab.sh / add_openssh.sh);
#   - the workshop repo at /opt/vllm-sr/workshop and a ready kernel "Python (vllm-sr workshop)".
#
# Build context: the repo root. Model files come from a second named context:
#   docker buildx build -f deploy/Dockerfile --build-context models=<dir with hf/ and models/> \
#     -t shailensobhee1/vllm-sr-workshop:radeon .
# (deploy/build.sh does exactly that.)

ARG SR_IMAGE=ghcr.io/vllm-project/semantic-router/vllm-sr:v0.5.0@sha256:ec2ff450838e5caefbf97e1834319e12e740765f99296cda70a1f17b7fd07c28
ARG DASH_IMAGE=ghcr.io/vllm-project/semantic-router/dashboard:v0.5.0@sha256:ea61ccd7ab38b9361bd7153b2321f449937176084992cc5f1e41639788e3d301

FROM ${SR_IMAGE} AS sr
FROM ${DASH_IMAGE} AS dash

# py3.12 tag on purpose: the platform's JupyterLab check needs Python 3.10-3.12 (v0.35.0 ships 3.14).
FROM docker.io/vllm/vllm-openai-rocm:v0.34.0@sha256:3cb773d23f063afa86291ef75773cdd486154ddea94c213300f4ed7cc42b7af1

ARG PIP_INDEX_URL=https://pypi.org/simple
ARG APT_MIRROR=archive.ubuntu.com

# --- platform team's template layers (verbatim scripts) --------------------------------------
COPY deploy/platform/rc_vllm_defaults.py deploy/platform/rc_vllm_defaults.pth deploy/platform/README.md /tmp/rc/
RUN SP=$(python3 -c "import sysconfig; print(sysconfig.get_paths()['purelib'])") \
 && install -m 644 /tmp/rc/rc_vllm_defaults.py /tmp/rc/rc_vllm_defaults.pth "$SP"/ \
 && install -D -m 644 /tmp/rc/README.md /opt/vllm/README.md \
 && rm -rf /tmp/rc
COPY deploy/platform/add_openssh.sh /tmp/add_openssh.sh
RUN sh /tmp/add_openssh.sh && rm -f /tmp/add_openssh.sh
COPY deploy/platform/add_jupyterlab.sh /tmp/add_jupyterlab.sh
RUN sh /tmp/add_jupyterlab.sh && rm -f /tmp/add_jupyterlab.sh
ENV SHELL=/bin/bash

# --- vLLM SR binaries (copied, not run: no Docker in the pod) ---------------------------------
COPY --from=sr   /usr/local/bin/router            /opt/vllm-sr/bin/router
COPY --from=sr   /usr/local/lib/python3.12/site-packages/vllm_srun /tmp/srun/vllm_srun
COPY --from=sr   /usr/local/lib/python3.12/site-packages/vllm_srun-0.2.0.dist-info /tmp/srun/vllm_srun-0.2.0.dist-info
COPY --from=dash /usr/local/bin/dashboard-backend /opt/vllm-sr/bin/dashboard-backend
COPY --from=dash /app/frontend                    /opt/vllm-sr/frontend

# Decision-model server: its own venv with CPU torch, so it never touches the GPU or the
# image's ROCm torch (the GPU belongs to the three vLLM backends).
COPY deploy/srun-requirements.txt /tmp/srun-requirements.txt
RUN uv venv -q -p /usr/bin/python3.12 /opt/vllm-sr/srun-venv \
 && uv pip install -q --python /opt/vllm-sr/srun-venv/bin/python --index-strategy unsafe-best-match \
      --index-url "$PIP_INDEX_URL" -r /tmp/srun-requirements.txt \
 && cp -r /tmp/srun/* /opt/vllm-sr/srun-venv/lib/python3.12/site-packages/ \
 && rm -rf /tmp/srun /tmp/srun-requirements.txt /root/.cache/uv \
 && env -u PYTHONPATH /opt/vllm-sr/srun-venv/bin/python -c "import vllm_srun.cli, torch; assert torch.version.hip is None; print('vllm_srun ok, torch', torch.__version__)"

# Notebook venv: vllm-sr CLI + the notebook's own deps, kept out of the system Python so
# the platform's JupyterLab and vLLM are never re-resolved.
RUN uv venv -q -p /usr/bin/python3.12 /opt/vllm-sr/venv \
 && uv pip install -q --python /opt/vllm-sr/venv/bin/python --index-url "$PIP_INDEX_URL" \
      vllm-sr==0.5.0 ipykernel==7.4.0 requests==2.34.2 matplotlib==3.11.2 pyyaml==6.0.4 nbformat==5.11.1 \
 && /opt/vllm-sr/venv/bin/python -m ipykernel install --prefix /usr/local \
      --name vllm-sr-workshop --display-name "Python (vllm-sr workshop)" \
 && rm -rf /root/.cache/uv

# Dashboard under /app/<pod>/ (no-op when served at "/").
COPY deploy/bin/patch-dashboard.py /opt/vllm-sr/bin/patch-dashboard.py
RUN python3 /opt/vllm-sr/bin/patch-dashboard.py /opt/vllm-sr/frontend

# --- models ----------------------------------------------------------------------------------
# Qwen3.5 2B/4B/9B (HF cache layout) + the decision model and tokenizers the Router reads.
COPY --from=models hf/     /models/hf/
COPY --from=models models/ /opt/vllm-sr/models/
ENV HF_HOME=/models/hf HF_HUB_OFFLINE=1

# --- workshop --------------------------------------------------------------------------------
COPY . /opt/vllm-sr/workshop
COPY deploy/bin/vsr-start /usr/local/bin/vsr-start
# The platform's PID 1 injects LD_LIBRARY_PATH/ROCM_PATH/PYTHONPATH for ITS ROCm SDK; vLLM must
# load the ROCm it was built with. Record this image's values so sr_native restores them.
RUN chmod 755 /usr/local/bin/vsr-start \
 && rm -rf /opt/vllm-sr/workshop/deploy/platform /opt/vllm-sr/workshop/.git \
 && env | grep -E '^(LD_LIBRARY_PATH|ROCM_PATH|ROCM_HOME|HIP_PATH|PYTHONPATH)=' > /opt/vllm-sr/image.env \
 && sed 's/^/export /' /opt/vllm-sr/image.env > /etc/profile.d/90-vllm-sr.sh \
 && echo 'export HF_HOME=/models/hf HF_HUB_OFFLINE=1 VSR_NATIVE=1' >> /etc/profile.d/90-vllm-sr.sh \
 && find /opt/vllm-sr -path /opt/vllm-sr/models -prune -o -exec chmod a+rX {} +
# No chmod over the model trees: in overlayfs a metadata-only change copies every file into a
# new layer (weights stored twice). The staged model files are already world-readable (checked in build.sh).
ENV VSR_NATIVE=1

WORKDIR /workspace
EXPOSE 8888 9000
# The platform overrides this with its own jupyter-lab PID 1; standalone it starts the stack.
ENTRYPOINT []
CMD ["bash", "-lc", "vsr-start && sleep infinity"]
