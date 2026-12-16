"""Run the task set through the agent in several modes and compare them.

Cost uses the notional per-1M-token prices from the router config, applied to the
token counts every step reports, so all modes are priced the same way (direct
selection skips the router's own cost accounting).
"""
import json
import os
import time

import yaml

import harness

HERE = os.path.dirname(os.path.abspath(__file__))
SHORT = {"Qwen/Qwen3.5-2B": "2B", "Qwen/Qwen3.5-4B": "4B", "Qwen/Qwen3.5-9B": "9B"}


def prices(config="configs/agent-routing.yaml"):
    cfg = yaml.safe_load(open(os.path.join(HERE, config)))
    return {m["name"]: (m["pricing"]["prompt_per_1m"], m["pricing"]["completion_per_1m"])
            for m in cfg["providers"]["models"]}


def load_tasks(path="data/tasks.json"):
    return json.load(open(os.path.join(HERE, path)))


def passed(task, result):
    """The task's check: does the final answer (or the tool trail) show the job was done?"""
    c, ans = task["check"], result["answer"] or ""
    if c["type"] == "nonempty":
        return bool(ans.strip()) and not ans.startswith("(stopped")
    if c["type"] == "contains_all":
        return all(v.lower() in ans.lower() for v in c["values"])
    if c["type"] == "contains_any":
        return any(v.lower() in ans.lower() for v in c["values"])
    if c["type"] == "tool_used_any":     # the tool ran and the agent answered; no number needed
        used = {a.strip() for s in result["steps"] for a in s["action"].split(",")}
        return c["tool"] in used and bool(ans.strip()) and not ans.startswith("(stopped")
    if c["type"] == "tool_used":
        used = {a.strip() for s in result["steps"] for a in s["action"].split(",")}
        return c["tool"] in used and any(ch.isdigit() for ch in ans)
    raise ValueError(c["type"])


def step_cost(step, price):
    p_in, p_out = price.get(step["model"], (0, 0))
    return (step["prompt_tokens"] * p_in + step["completion_tokens"] * p_out) / 1e6


def run_mode(tasks, mode, verbose=False):
    price = prices()
    rows = []
    for t in tasks:
        t0 = time.time()
        r = harness.run(t["task"], mode=mode, verbose=verbose)
        rows.append({"id": t["id"], "mode": mode, "ok": passed(t, r),
                     "models": "-".join(SHORT.get(s["model"], "?") for s in r["steps"]),
                     "steps": len(r["steps"]), "seconds": time.time() - t0,
                     "cost": sum(step_cost(s, price) for s in r["steps"]),
                     "answer": r["answer"], "trace": r["steps"]})
    return rows


def summarize(rows_by_mode):
    """One line per mode: tasks passed, total steps, wall time, notional cost."""
    out = []
    base = None
    for mode, rows in rows_by_mode.items():
        cost = sum(r["cost"] for r in rows)
        base = base if base is not None else cost
        out.append({"mode": mode, "passed": f"{sum(r['ok'] for r in rows)}/{len(rows)}",
                    "steps": sum(r["steps"] for r in rows),
                    "seconds": round(sum(r["seconds"] for r in rows), 1),
                    "cost_usd": cost, "vs_first": f"{(cost / base - 1):+.0%}" if base else "n/a"})
    return out


def print_table(rows_by_mode):
    ids = [r["id"] for r in next(iter(rows_by_mode.values()))]
    modes = list(rows_by_mode)
    print(f"{'task':8s}" + "".join(f"{m:>22s}" for m in modes))
    for i, tid in enumerate(ids):
        cells = []
        for m in modes:
            r = rows_by_mode[m][i]
            cells.append(f"{r['models']:>16s} {'ok' if r['ok'] else 'FAIL':>5s}")
        print(f"{tid:8s}" + "".join(f"{c:>22s}" for c in cells))
    print()
    for s in summarize(rows_by_mode):
        print(f"{s['mode']:>16s}: passed {s['passed']}, {s['steps']} steps, {s['seconds']} s, "
              f"${s['cost_usd']:.6f} notional ({s['vs_first']} vs {modes[0]})")


# ----------------------------------------------------------------------- display
def trace_fields(step):
    """Pull the matched signals and the protection action out of a step's x-vsr-trace header."""
    import re
    tr = step["headers"].get("x-vsr-trace", "")
    sig = re.search(r"signals=\(([^)]*)\)", tr)
    learn = re.search(r"learning=\(([^)]*)\)", tr)
    lat = re.search(r"routing_latency_ms=([\d.]+)", tr)
    action = ""
    if learn:
        a = re.search(r"action=([a-z_]+)", learn.group(1))
        action = a.group(1) if a else ""
    return {"signals": [s.strip('"') for s in sig.group(1).split()] if sig else [],
            "protection": action, "routing_ms": float(lat.group(1)) if lat else None}


def show_steps(result, signals=True):
    """One line per step: which model answered, why, and what the agent did next."""
    print(f"task  : {result['task']}")
    print(f"mode  : {result['mode']}")
    for s in result["steps"]:
        f = trace_fields(s)
        line = (f"  step {s['step']}  {SHORT.get(s['model'], s['model'] or '?'):3s}  "
                f"{(s['decision'] or 'direct'):19s} -> {s['action']:12s}")
        if signals and f["signals"]:
            line += "  signals: " + ", ".join(x.split(":", 1)[1] for x in f["signals"])
        if f["protection"] and f["protection"] != "suppress_sampling":
            line += f"  [protection: {f['protection']}]"
        print(line)
    ans = " ".join((result["answer"] or "").split())
    print(f"answer: {ans[:160]}{'...' if len(ans) > 160 else ''}\n")
