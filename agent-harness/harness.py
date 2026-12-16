"""A small agent harness: one loop, four local tools, one model endpoint.

The agent does not know about routing. It sends every step to one address with
model "vllm-sr/auto", exactly as it would send it to any OpenAI-compatible server.
The router decides which model answers each step.

    task -> [ask the model] -> tool call? -> run the tool -> [ask the model] -> ... -> answer

Each pass through [ask the model] is one request, so one task is several requests.
"""
import ast
import json
import operator
import os
import time
import uuid

import requests

ROUTER = os.environ.get("ROUTER", "http://localhost:8899")
WORKDIR = os.path.dirname(os.path.abspath(__file__))

SYSTEM = ("You are the workshop assistant on an AMD GPU workstation. Use the tools to look things up "
          "instead of guessing. Keep answers short and concrete.")

# ------------------------------------------------------------------------ tools
# Each tool is a plain Python function plus the JSON description the model sees.


def gpu_memory():
    """Total, used and free VRAM of the first AMD GPU, in GiB."""
    import glob
    for dev in sorted(glob.glob("/sys/class/drm/card*/device")):
        p = os.path.join(dev, "mem_info_vram_total")
        if os.path.exists(p):
            t = int(open(p).read()) / 2**30
            u = int(open(os.path.join(dev, "mem_info_vram_used")).read()) / 2**30
            return {"total_gib": round(t, 1), "used_gib": round(u, 1), "free_gib": round(t - u, 1)}
    return {"error": "no AMD GPU found"}


def list_models():
    """Ask every backend in the router config which model it serves, and whether it is up."""
    import yaml
    cfg = yaml.safe_load(open(os.path.join(WORKDIR, "configs", "agent-routing.yaml")))
    found = []
    for m in cfg["providers"]["models"]:
        for ref in m["backend_refs"]:
            port = ref["endpoint"].rsplit(":", 1)[1]
            try:
                ids = [x["id"] for x in requests.get(f"http://localhost:{port}/v1/models", timeout=5).json()["data"]]
                found.append({"model": ids[0], "port": int(port), "status": "up"})
            except requests.RequestException:
                found.append({"model": m["name"], "port": int(port), "status": "down"})
    return {"models": found, "router_entrypoint": "vllm-sr/auto"}


def read_file(path):
    """Read a text file from the workshop folder (first 12000 characters, about 3K tokens)."""
    full = os.path.realpath(os.path.join(WORKDIR, path))
    if not full.startswith(WORKDIR + os.sep):
        return {"error": "only files inside the workshop folder can be read"}
    if not os.path.isfile(full):
        return {"error": f"no such file: {path}"}
    text = open(full, errors="replace").read()
    return {"path": path, "content": text[:12000], "truncated": len(text) > 12000}


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}


def calculator(expression):
    """Evaluate an arithmetic expression such as (9 * 2) / 1.5."""
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("only numbers and + - * / ** // % are allowed")
    try:
        return {"expression": expression, "result": ev(ast.parse(expression, mode="eval").body)}
    except Exception as e:
        return {"expression": expression, "error": str(e)}


TOOLS = {"gpu_memory": gpu_memory, "list_models": list_models,
         "read_file": read_file, "calculator": calculator}

TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "gpu_memory", "description": "Total, used and free GPU memory (VRAM) in GiB.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "list_models", "description": "List the language models this machine serves.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "read_file", "description": "Read a text file from the workshop folder, e.g. configs/agent-routing.yaml.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "calculator", "description": "Evaluate an arithmetic expression exactly.",
        "parameters": {"type": "object", "properties": {"expression": {"type": "string"}},
                       "required": ["expression"]}}},
]


# ------------------------------------------------------------------------- loop
def call_model(messages, model="vllm-sr/auto", session=None, max_tokens=512):
    """One step: one request to the router. Returns the reply and what the router chose."""
    headers = {"x-vsr-debug": "true"}
    if session:  # per-task mode: the router keeps the conversation on one model
        headers.update({"x-session-id": session, "x-conversation-id": session})
    body = {"model": model, "messages": messages, "tools": TOOL_SPECS, "max_tokens": max_tokens,
            "temperature": 0.2,
            # Qwen3.5 thinks by default; switch it off so each step comes straight back.
            "chat_template_kwargs": {"enable_thinking": False}}
    t0 = time.time()
    r = requests.post(f"{ROUTER}/v1/chat/completions", json=body, headers=headers, timeout=300)
    r.raise_for_status()
    d = r.json()
    vsr = {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-vsr")}
    return {"message": d["choices"][0]["message"], "usage": d.get("usage") or {},
            "served_by": d.get("model"), "latency_s": time.time() - t0,
            "decision": vsr.get("x-vsr-selected-decision"),
            "model": vsr.get("x-vsr-selected-model") or d.get("model"), "headers": vsr}


def run(task, mode="per-step", max_steps=6, verbose=True):
    """Run one task to the end.

    mode: "per-step"  every step is routed on its own (model "vllm-sr/auto", no session)
          "per-task"  the same, plus session headers: the router keeps one model for the task
          a model id  direct selection, e.g. "Qwen/Qwen3.5-9B": routing is skipped
    """
    model = "vllm-sr/auto" if mode in ("per-step", "per-task") else mode
    session = f"task-{uuid.uuid4().hex[:8]}" if mode == "per-task" else None
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task}]
    steps = []
    for n in range(1, max_steps + 1):
        res = call_model(messages, model=model, session=session)
        msg = res["message"]
        calls = msg.get("tool_calls") or []
        steps.append({"step": n, "decision": res["decision"], "model": res["model"],
                      "action": ", ".join(c["function"]["name"] for c in calls) or "answer",
                      "prompt_tokens": res["usage"].get("prompt_tokens", 0),
                      "completion_tokens": res["usage"].get("completion_tokens", 0),
                      "latency_s": round(res["latency_s"], 2), "headers": res["headers"]})
        if verbose:
            s = steps[-1]
            print(f"  step {n}: {s['model'] or '?':18s} {s['decision'] or '':20s} -> {s['action']}")
        messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
        if not calls:
            return {"task": task, "mode": mode, "answer": msg.get("content") or "", "steps": steps}
        for c in calls:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
                out = TOOLS[c["function"]["name"]](**args)
            except Exception as e:
                out = {"error": f"{type(e).__name__}: {e}"}
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(out)})
    return {"task": task, "mode": mode, "answer": "(stopped: step limit reached)", "steps": steps}
