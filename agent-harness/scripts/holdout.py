"""Run the unseen task set (data/tasks_holdout.json) in the three modes with the final policy.

These tasks were written after the policy and the Part 8 threshold were fixed, so they say
whether the routing pattern holds beyond the eight workshop tasks.
Needs the stack up. Usage: .venv/bin/python scripts/holdout.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import agent_utils as sr  # noqa: E402
import workload as w  # noqa: E402

sr.apply_config("configs/exercise-solution.yaml")
tasks = w.load_tasks("data/tasks_holdout.json")
runs = {m: w.run_mode(tasks, m) for m in ("Qwen/Qwen3.5-9B", "per-task", "per-step")}
sr.apply_config("configs/agent-routing.yaml")
w.print_table(runs)
for m, rows in runs.items():
    for r in rows:
        if not r["ok"]:
            print(f"FAIL {m:16s} {r['id']:8s} {r['models']:12s} | {' '.join(r['answer'].split())[:160]}")
json.dump({m: [{k: v for k, v in r.items() if k != "trace"} for r in rows] for m, rows in runs.items()},
          open("data/holdout_results.json", "w"), indent=1)
