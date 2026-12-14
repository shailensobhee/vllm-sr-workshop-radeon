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
# Part 7-8: Mixture of Models (MoM) modes, scored against known answers.
# ---------------------------------------------------------------------------
MOM_SUFFIX = ("\n\nShow your working briefly, then give the final answer on the last line "
              "as: ANSWER: <answer>")
SMALL, LARGE = "Qwen/Qwen3.5-2B", "Qwen/Qwen3.5-9B"


def load_mom_eval(path=None):
    """12 easy facts (hand-written) + 12 multi-step maths problems (GSM8K test split)."""
    return json.load(open(path or os.path.join(HERE, "data", "mom", "mom_eval.json")))


def grade(item, text):
    """True if the last 'ANSWER:' line holds the known answer (number match for maths)."""
    import re
    if not text:
        return False
    found = re.findall(r"ANSWER:\s*(.+)", text)
    last = (found[-1] if found else text.strip().splitlines()[-1]).replace(",", "").replace("$", "")
    if item["kind"] == "hard":
        nums = re.findall(r"-?\d+(?:\.\d+)?", last)
        return bool(nums) and abs(float(nums[-1]) - float(item["a"])) < 1e-6
    return item["a"].lower() in last.lower() or item["a"].lower() in text.lower()[-200:]


def ask_mom(item, model, max_tokens=1024):
    """One request through the router. Returns correctness, cost, latency, and which models ran."""
    t0 = time.time()
    r = requests.post(f"{ROUTER}/v1/chat/completions", timeout=600, json={
        "model": model, "messages": [{"role": "user", "content": item["q"] + MOM_SUFFIX}],
        "max_tokens": max_tokens, "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False}})
    r.raise_for_status()                      # a failed request must stop the run, never score as "wrong"
    d = r.json()
    text = d["choices"][0]["message"]["content"]
    trace = d.get("fusion") or d.get("flow") or {}
    if "fusion" in d:
        calls = len(trace.get("responses", [])) + 1                       # panel + judge
    elif "flow" in d:
        calls = sum(len(s.get("models", [])) for s in trace.get("plan", {}).get("steps", [])) + 1  # steps + final
    else:
        calls = None                                                        # single call, or cascade (see logs)
    return {"mode": model, "kind": item["kind"], "q": item["q"], "correct": grade(item, text),
            "final_model": d.get("model"), "calls": calls,
            "cost_usd": float(r.headers.get("x-vsr-cost", 0) or 0),
            "tokens": (d.get("usage") or {}).get("total_tokens", 0),
            "latency_s": time.time() - t0, "truncated": d["choices"][0].get("finish_reason") == "length",
            "answer": text}


def run_mom(items, model, workers=4):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(lambda it: ask_mom(it, model), items))
    ok = sum(r["correct"] for r in rows)
    print(f"{model:18s} {ok:2d}/{len(rows)} correct")
    return rows


def mom_table(results):
    """results: {label: rows}. Prints accuracy, cost, tokens, latency, escalation vs the two baselines."""
    import statistics
    print(f"{'mode':20s} {'acc':>5s} {'easy':>5s} {'hard':>5s} {'cost $':>10s} {'tokens':>7s} "
          f"{'p50 s':>6s} {'p90 s':>6s} {'left 2B':>8s}")
    out = {}
    for label, rows in results.items():
        lat = sorted(r["latency_s"] for r in rows)
        acc = sum(r["correct"] for r in rows) / len(rows)
        esc = sum(r["final_model"] != SMALL for r in rows) / len(rows)
        out[label] = {"accuracy": acc, "cost": sum(r["cost_usd"] for r in rows),
                      "tokens": sum(r["tokens"] for r in rows), "p50": statistics.median(lat),
                      "p90": lat[int(0.9 * (len(lat) - 1))], "left_small": esc}
        o = out[label]
        print(f"{label:20s} {acc:5.0%} {sum(r['correct'] for r in rows if r['kind']=='easy'):5d} "
              f"{sum(r['correct'] for r in rows if r['kind']=='hard'):5d} {o['cost']:10.6f} {o['tokens']:7d} "
              f"{o['p50']:6.1f} {o['p90']:6.1f} {esc:8.0%}")
    return out


def cascade_escalations(since_s):
    """How far each cascade request climbed, read from the router's own looper log."""
    from collections import Counter
    log = _docker("logs", "--since", f"{int(since_s) + 1}s", "vllm-sr-router-container").stdout
    final, attempts = Counter(), Counter()
    for line in log.splitlines():
        if '"looper_execution_completed"' in line and '"escalate"' in line:
            d = json.loads(line)
            final[d.get("selected_model")] += 1
            attempts[d.get("physical_calls")] += 1
    return final, attempts
