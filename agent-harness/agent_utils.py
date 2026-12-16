"""Plumbing for the agent routing workshop: Docker, health checks, the vllm-sr CLI.

The notebook imports this so its cells can stay on the ideas: the agent loop,
signals, decisions and what routing each step costs. Nothing here is specific
to agents; the agent itself lives in harness.py.

Services on this machine:
  - three vLLM backends in Docker (2B, 4B, 9B), on the `vllm-sr-network` bridge
  - the vLLM Semantic Router: OpenAI API on :8899, management API on :8080
  - the Dashboard on :8700
"""
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import time

import requests

ROUTER = "http://localhost:8899"
DASHBOARD = "http://localhost:8700"
NETWORK = "vllm-sr-network"
VLLM_IMAGE = os.environ.get("VLLM_IMAGE", "vllm/vllm-openai-rocm:v0.29.0")
HERE = os.path.dirname(os.path.abspath(__file__))
HF_HOME = os.environ.get("HF_HOME", os.path.expanduser("~/.cache/huggingface"))

# Three sizes of one model family, 44.1 GiB in total. On vLLM 0.29 the 9B needs
# 23.5 GiB to keep a useful KV cache. Agents need tool calling and a 32K context
# (requests carry the tool list and every earlier step). Qwen3.5 uses linear
# attention in most layers, so the longer context costs little KV memory.
TOOL_FLAGS = ["--enable-auto-tool-choice", "--tool-call-parser", "qwen3_coder",
              "--reasoning-parser", "qwen3"]
FLEET = [
    {"name": "qwen35-2b", "model": "Qwen/Qwen3.5-2B", "port": 8001, "vram_gib": 7.6,
     "role": "small talk: greetings, thanks",
     "extra": ["--max-num-batched-tokens", "4096"]},
    {"name": "qwen35-4b", "model": "Qwen/Qwen3.5-4B", "port": 8002, "vram_gib": 13.0,
     "role": "reading tool results, writing the answer",
     "extra": ["--max-num-batched-tokens", "4096"]},
    {"name": "qwen35-9b", "model": "Qwen/Qwen3.5-9B", "port": 8003, "vram_gib": 23.5,
     "role": "choosing tools, multi-step reasoning",
     "extra": ["--max-num-batched-tokens", "4096"]},
]
MAX_MODEL_LEN = 32768

ADMIN = {"name": "Workshop Admin", "email": "admin@workshop.local",
         "password": os.environ.get("DASHBOARD_PASSWORD", "workshop-admin-2026")}


# --------------------------------------------------------------------------- GPU
def gpu_memory():
    """(total_bytes, used_bytes) of the first AMD GPU, from amdgpu sysfs."""
    for dev in sorted(glob.glob("/sys/class/drm/card*/device")):
        total = os.path.join(dev, "mem_info_vram_total")
        if os.path.exists(total):
            t = int(open(total).read())
            u = int(open(os.path.join(dev, "mem_info_vram_used")).read())
            return t, u
    raise RuntimeError("No AMD GPU under /sys/class/drm (is the amdgpu driver loaded?)")


def gpu_report():
    """Print the GPU name, its ISA (gfx1100 on a W7900) and VRAM use."""
    name = isa = "?"
    try:
        out = subprocess.run(["amd-smi", "static", "--asic", "--json"], capture_output=True,
                             text=True, timeout=60).stdout
        data = json.loads(out)
        asic = (data[0] if isinstance(data, list) else data["gpu_data"][0])["asic"]
        name, isa = asic.get("market_name", "?"), asic.get("target_graphics_version", "?")
    except Exception:
        pass
    t, u = gpu_memory()
    print(f"GPU          : {name}")
    print(f"ISA          : {isa}")
    print(f"VRAM total   : {t / 2**30:6.1f} GiB")
    print(f"VRAM in use  : {u / 2**30:6.1f} GiB")
    return {"name": name, "isa": isa, "total_gib": t / 2**30, "used_gib": u / 2**30}


# ---------------------------------------------------------------------- backends
def _docker(*args, check=True):
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def start_backend(b, total_bytes=None):
    """Start one vLLM backend. Its share of the GPU is vram_gib / total VRAM."""
    total_bytes = total_bytes or gpu_memory()[0]
    frac = round(b["vram_gib"] * 2**30 / total_bytes, 4)
    _docker("network", "create", NETWORK, check=False)
    _docker("rm", "-f", b["name"], check=False)
    cmd = ["run", "-d", "--name", b["name"], "--network", NETWORK,
           "-p", f"127.0.0.1:{b['port']}:{b['port']}",
           "--device=/dev/kfd", "--device=/dev/dri", "--group-add=video",
           "--ipc=host", "--shm-size=8g",
           "-e", "HF_HOME=/hf", "-e", "HF_HUB_OFFLINE=1", "-v", f"{HF_HOME}:/hf:ro",
           "--entrypoint", "vllm", VLLM_IMAGE, "serve", b["model"],
           "--host", "0.0.0.0", "--port", str(b["port"]),
           "--served-model-name", b["model"],
           "--gpu-memory-utilization", str(frac),
           "--max-model-len", str(MAX_MODEL_LEN), "--max-num-seqs", "16",
           "--language-model-only", "--enable-prefix-caching",
           *TOOL_FLAGS, *b["extra"]]
    _docker(*cmd)
    print(f"started {b['name']:10s} {b['model']:18s} :{b['port']}  "
          f"{b['vram_gib']:4.1f} GiB  (--gpu-memory-utilization {frac})")


def wait_backend(b, timeout=1200):
    """Wait until a backend answers /v1/models. Raises with the log tail if it dies."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if requests.get(f"http://localhost:{b['port']}/v1/models", timeout=3).ok:
                print(f"{b['name']:10s} ready after {time.time() - t0:5.0f} s")
                return time.time() - t0
        except requests.RequestException:
            pass
        state = _docker("inspect", "-f", "{{.State.Running}}", b["name"], check=False).stdout.strip()
        if state != "true":
            tail = _docker("logs", "--tail", "30", b["name"], check=False)
            raise RuntimeError(f"{b['name']} stopped:\n{tail.stdout}{tail.stderr}")
        time.sleep(5)
    raise TimeoutError(f"{b['name']} not ready after {timeout} s")


def start_fleet():
    """Start the three backends one at a time (starting them together can mis-size the KV cache)."""
    t0 = time.time()
    total = gpu_memory()[0]
    for b in FLEET:
        start_backend(b, total)
        wait_backend(b)
    print(f"fleet up in {time.time() - t0:.0f} s")
    return time.time() - t0


def stop_fleet():
    for b in FLEET:
        _docker("rm", "-f", b["name"], check=False)
    print("backends removed")


# ------------------------------------------------------------------- vllm-sr CLI
def vllm_sr():
    """Path to the vllm-sr CLI next to this kernel's Python."""
    p = os.path.join(os.path.dirname(sys.executable), "vllm-sr")
    return p if os.path.exists(p) else shutil.which("vllm-sr")


def cli(*args, timeout=600, check=True):
    r = subprocess.run([vllm_sr(), *args], capture_output=True, text=True, timeout=timeout, cwd=HERE)
    if check and r.returncode != 0:
        raise RuntimeError(f"vllm-sr {' '.join(args)} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
    return r


def wait_router(timeout=1800):
    """Wait until the router lists vllm-sr/auto and the Dashboard answers."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            ok_router = "vllm-sr/auto" in requests.get(f"{ROUTER}/v1/models", timeout=3).text
            ok_dash = requests.get(DASHBOARD, timeout=3).ok
            if ok_router and ok_dash:
                print(f"router + dashboard ready after {time.time() - t0:.0f} s")
                return time.time() - t0
        except requests.RequestException:
            pass
        time.sleep(5)
    raise TimeoutError("router not ready; run `vllm-sr logs router` in a terminal")


def apply_config(path):
    """Validate a config with the router's own checks, then hot-reload it. No restart."""
    cli("config", "validate", "--config", path)
    cli("config", "apply", "--config", path)
    time.sleep(3)
    print(f"applied {path}")


def register_admin():
    """Create the Dashboard's first admin account (its setup wizard, over the API)."""
    can = requests.get(f"{DASHBOARD}/api/auth/bootstrap/can-register", timeout=10).json()
    if not can.get("canRegister"):
        print("An admin already exists. Sign in with it.")
    else:
        r = requests.post(f"{DASHBOARD}/api/auth/bootstrap/register", json=ADMIN, timeout=30)
        r.raise_for_status()
        print("Admin account created.")
    print(f"Dashboard  : {DASHBOARD}")
    print(f"Email      : {ADMIN['email']}")
    print(f"Password   : {ADMIN['password']}")


def usage(since_s):
    """Spend and savings the router recorded in the last since_s seconds (`vllm-sr usage`)."""
    return json.loads(cli("usage", "--since", f"{math.ceil(since_s)}s", "--json").stdout)


def router_decisions(since_ts):
    """Routing decisions the router logged since a UNIX time: one row per request it routed.

    Used to watch a harness we did not write (Hermes): its requests carry no debug
    header we can read, but the router logs every decision it takes."""
    import datetime
    r = cli("logs", "router", timeout=60, check=False)
    out = r.stdout + r.stderr
    rows, seen = [], set()
    for line in out.splitlines():
        if '"msg":"routing_decision"' not in line:
            continue
        try:
            d = json.loads(line[line.index("{"):])
        except ValueError:
            continue
        ts = datetime.datetime.fromisoformat(d["ts"]).replace(tzinfo=datetime.timezone.utc).timestamp()
        if ts >= since_ts and d.get("request_id") not in seen:
            seen.add(d.get("request_id"))
            rows.append({"time": d["ts"][11:19], "decision": d.get("decision"), "model": d.get("selected_model")})
    return rows
