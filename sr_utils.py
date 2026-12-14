"""Helpers for the vLLM Semantic Router workshop notebook.

The plumbing lives here (Docker, health waits, HTTP calls, the cost table) so the
notebook can stay on the ideas: signals, decisions, backends and cost.

Everything talks to services on this machine:
  - three vLLM backends in Docker, one per model, on the `vllm-sr-network` bridge
  - the vLLM Semantic Router (OpenAI API on :8899, management API on :8080)
  - the vLLM Semantic Router Dashboard on :8700
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import time

import requests

ROUTER = "http://localhost:8899"
DASHBOARD = "http://localhost:8700"
NETWORK = "vllm-sr-network"
VLLM_IMAGE = os.environ.get("VLLM_IMAGE", "vllm/vllm-openai-rocm:v0.35.0")
HERE = os.path.dirname(os.path.abspath(__file__))
HF_CACHE = os.environ.get("HF_CACHE", os.path.join(HERE, "hf-cache"))

# The fleet. VRAM is a budget in GiB per backend, so the same numbers work on a
# 48 GB Radeon PRO W7900 and on a bigger GPU that only lends the workshop 48 GB.
# Budgets were measured: weights + activations + CUDA graphs + some KV cache.
FLEET = [
    {"name": "qwen35-2b", "model": "Qwen/Qwen3.5-2B", "port": 8001, "vram_gib": 9.6,
     "role": "small: chat, greetings, quick facts",
     "extra": ["--language-model-only", "--max-num-batched-tokens", "4096"]},
    {"name": "qwen35-4b", "model": "Qwen/Qwen3.5-4B", "port": 8002, "vram_gib": 13.4,
     "role": "medium: writing, summaries, light analysis",
     "extra": ["--language-model-only", "--max-num-batched-tokens", "4096"]},
    {"name": "qwen35-9b", "model": "Qwen/Qwen3.5-9B", "port": 8003, "vram_gib": 21.1,
     "role": "large: code, maths, multi-step reasoning",
     "extra": ["--language-model-only"]},
]

ADMIN = {"name": "Workshop Admin", "email": "admin@workshop.local",
         "password": os.environ.get("DASHBOARD_PASSWORD", "workshop-admin-2026")}


# --------------------------------------------------------------------------- GPU
def gpu_memory():
    """Return (total_bytes, used_bytes) of the first AMD GPU, read from amdgpu sysfs."""
    for dev in sorted(glob.glob("/sys/class/drm/card*/device")):
        total = os.path.join(dev, "mem_info_vram_total")
        if os.path.exists(total):
            t = int(open(total).read())
            u = int(open(os.path.join(dev, "mem_info_vram_used")).read())
            return t, u
    raise RuntimeError("No AMD GPU found under /sys/class/drm (is the amdgpu driver loaded?)")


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
    """Start one vLLM backend container. Its share of the GPU is vram_gib / total VRAM."""
    total_bytes = total_bytes or gpu_memory()[0]
    frac = round(b["vram_gib"] * 2**30 / total_bytes, 4)
    _docker("network", "create", NETWORK, check=False)
    _docker("rm", "-f", b["name"], check=False)
    cmd = ["run", "-d", "--name", b["name"], "--network", NETWORK,
           "-p", f"127.0.0.1:{b['port']}:{b['port']}",
           "--device=/dev/kfd", "--device=/dev/dri", "--group-add=video",
           "--ipc=host", "--shm-size=8g",
           "-e", "HF_HOME=/hf", "-e", "HF_HUB_OFFLINE=1", "-v", f"{HF_CACHE}:/hf",
           "--entrypoint", "vllm", VLLM_IMAGE, "serve", b["model"],
           "--host", "0.0.0.0", "--port", str(b["port"]),
           "--served-model-name", b["model"],
           "--gpu-memory-utilization", str(frac),
           "--max-model-len", "8192", "--max-num-seqs", "32", *b["extra"]]
    _docker(*cmd)
    print(f"started {b['name']:10s} {b['model']:18s} :{b['port']}  "
          f"{b['vram_gib']:4.1f} GiB  (--gpu-memory-utilization {frac})")


def wait_backend(b, timeout=900):
    """Wait until a backend answers /v1/models. Raises with the container log tail if it dies."""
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
            tail = _docker("logs", "--tail", "25", b["name"], check=False)
            raise RuntimeError(f"{b['name']} stopped:\n{tail.stdout}{tail.stderr}")
        time.sleep(5)
    raise TimeoutError(f"{b['name']} not ready after {timeout} s")


def stop_fleet():
    for b in FLEET:
        _docker("rm", "-f", b["name"], check=False)


# ------------------------------------------------------------------------- chats
def _body(model, prompt, max_tokens):
    return {"model": model, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            # Qwen3.5 thinks by default; switch it off so answers come straight back.
            "chat_template_kwargs": {"enable_thinking": False}}


def chat_direct(b, prompt, max_tokens=64):
    """Ask one backend directly, bypassing the router."""
    t0 = time.time()
    r = requests.post(f"http://localhost:{b['port']}/v1/chat/completions",
                      json=_body(b["model"], prompt, max_tokens), timeout=300)
    r.raise_for_status()
    d = r.json()
    return {"model": d["model"], "answer": d["choices"][0]["message"]["content"],
            "latency_s": time.time() - t0, "completion_tokens": d["usage"]["completion_tokens"]}


def ask(prompt, model="vllm-sr/auto", max_tokens=256, debug=True):
    """Send one chat request through the router. Returns the answer plus the x-vsr-* headers."""
    headers = {"x-vsr-debug": "true"} if debug else {}
    t0 = time.time()
    r = requests.post(f"{ROUTER}/v1/chat/completions", json=_body(model, prompt, max_tokens),
                      headers=headers, timeout=300)
    r.raise_for_status()
    d = r.json()
    vsr = {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-vsr")}
    return {"prompt": prompt, "decision": vsr.get("x-vsr-selected-decision"),
            "model": vsr.get("x-vsr-selected-model"), "served_by": d["model"],
            "cost_usd": float(vsr.get("x-vsr-cost", 0) or 0),
            "latency_s": time.time() - t0, "usage": d.get("usage"),
            "answer": d["choices"][0]["message"]["content"], "headers": vsr}


def show(res, width=110):
    """Print a routed answer the way the notebook shows it."""
    print(f"prompt   : {res['prompt']}")
    print(f"decision : {res['decision']}")
    print(f"model    : {res['model']}   (response says {res['served_by']})")
    print(f"latency  : {res['latency_s']:.2f} s    cost: ${res['cost_usd']:.6f} (notional)")
    ans = " ".join((res["answer"] or "").split())
    print(f"answer   : {ans[:width]}{'...' if len(ans) > width else ''}")


# ------------------------------------------------------------------- vllm-sr CLI
def vllm_sr():
    """Path to the vllm-sr CLI installed next to this kernel's Python."""
    p = os.path.join(os.path.dirname(sys.executable), "vllm-sr")
    return p if os.path.exists(p) else shutil.which("vllm-sr")


def cli(*args, timeout=600, check=True):
    r = subprocess.run([vllm_sr(), *args], capture_output=True, text=True, timeout=timeout)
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


def preview(prompt):
    """Ask the router which decision it WOULD take, with every signal score. No model is called."""
    d = json.loads(cli("route", "preview", "--prompt", prompt, "--json").stdout)
    conf = d.get("signal_confidences") or {}
    matched = d["decision_result"].get("matched_signals") or {}
    return {"prompt": prompt, "decision": d["decision_result"]["decision_name"],
            "model": d.get("selected_model"),
            "matched": [f"{fam}:{s}" for fam, sigs in matched.items() for s in sigs],
            "task": {k.split(":")[-1]: round(v, 2) for k, v in conf.items()
                     if k.startswith("systemone:task:")},
            "depth": {k.split(":")[-1]: round(v, 2) for k, v in conf.items()
                      if k.startswith("systemone:depth:")}}


def show_preview(p):
    top = lambda d: ", ".join(f"{k} {v:.2f}" for k, v in sorted(d.items(), key=lambda x: -x[1])[:3])
    print(f"{p['prompt']}")
    print(f"   task  -> {top(p['task'])}")
    print(f"   depth -> {top(p['depth'])}")
    print(f"   matched {p['matched']}  =>  {p['decision']}  =>  {p['model']}\n")


def register_admin():
    """Create the Dashboard's first admin account (the 3-step setup wizard, done over its API)."""
    can = requests.get(f"{DASHBOARD}/api/auth/bootstrap/can-register", timeout=10).json()
    if not can.get("canRegister"):
        print("An admin already exists. Sign in with it.")
    else:
        r = requests.post(f"{DASHBOARD}/api/auth/bootstrap/register", json=ADMIN, timeout=30)
        r.raise_for_status()
        print("Admin account created.")
    r = requests.post(f"{DASHBOARD}/api/auth/login",
                      json={"email": ADMIN["email"], "password": ADMIN["password"]}, timeout=30)
    r.raise_for_status()
    print(f"Dashboard  : {DASHBOARD}")
    print(f"Email      : {ADMIN['email']}")
    print(f"Password   : {ADMIN['password']}")


# ---------------------------------------------------------------------- workload
def load_workload(path=None):
    return json.load(open(path or os.path.join(HERE, "data", "workload.json")))


def run_workload(prompts, model="vllm-sr/auto", max_tokens=256):
    rows = []
    for i, p in enumerate(prompts, 1):
        rows.append(ask(p["prompt"], model=model, max_tokens=max_tokens, debug=False))
        rows[-1]["expected_tier"] = p["tier"]
        print(f"\r{i}/{len(prompts)} done", end="")
    print()
    return rows


def usage(since_s):
    """Spend + savings the router recorded in the last since_s seconds (`vllm-sr usage`)."""
    import math
    return json.loads(cli("usage", "--since", f"{math.ceil(since_s)}s", "--json").stdout)


# ---------------------------------------------------------------------------
# Cloud notebook pods have no Docker: the workshop image ships the services as plain
# processes instead (same cells, same ports). See sr_native.py.
# ---------------------------------------------------------------------------
if os.environ.get("VSR_NATIVE") == "1" or (
        shutil.which("docker") is None and os.path.exists("/opt/vllm-sr/bin/router")):
    import sr_native
    sr_native.install(globals())
