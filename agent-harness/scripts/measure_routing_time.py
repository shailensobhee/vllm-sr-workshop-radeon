"""Routing time per agent step, split into first steps and later steps of a task.

Runs the task set three times in per-step mode (new text each round, so nothing is reused
across rounds) and reads routing_latency_ms from each step's x-vsr-trace header.
Needs the stack up. Usage: .venv/bin/python scripts/measure_routing_time.py
"""
import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import harness  # noqa: E402
import workload as w  # noqa: E402

first, later = [], []
for rep in range(3):
    for t in w.load_tasks():
        r = harness.run(t["task"] + ("" if rep == 0 else f" (run {rep})"), verbose=False)
        for s in r["steps"]:
            (first if s["step"] == 1 else later).append(w.trace_fields(s)["routing_ms"])
path = os.path.join(ROOT, "data", "measured.json")
M = json.load(open(path)) if os.path.exists(path) else {}
M.update({"route_ms_first": round(statistics.median(first)), "route_ms_later": round(statistics.median(later), 1),
          "route_samples_first": len(first), "route_samples_later": len(later)})
M["route_ms"] = M["route_ms_first"]
M.pop("route_samples", None)
json.dump(M, open(path, "w"), indent=1)
print(f"first steps: median {M['route_ms_first']} ms (n={len(first)}); later steps: median {M['route_ms_later']} ms (n={len(later)})")
