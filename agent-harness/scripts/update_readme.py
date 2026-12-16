"""Rewrite the README's reference table from data/measured.json.

Usage: .venv/bin/python scripts/update_readme.py   (after extract_measured.py and measure_routing_time.py)
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M = json.load(open(os.path.join(ROOT, "data", "measured.json")))
mo = {m["mode"]: m for m in M["modes"]}
sp = M["split"]["per step"]
table = f"""| Step | Measured |
|---|---|
| Three backends up (first start, kernels compile) | {M['fleet_s']} s |
| `vllm-sr serve` (images and decision model already present) | {M['serve_s']} s |
| VRAM in use with all three backends | {M['vram_in_use_gib']} GiB (budgets 7.6 + 13.0 + 23.5 = 44.1 GiB) |
| Routing time, first step of a task (median of {M['route_samples_first']}) | {M['route_ms_first']} ms (decision model on the CPU) |
| Routing time, later steps (median of {M['route_samples_later']}) | {M['route_ms_later']} ms (decision-model answers reused: same user message) |
| Tasks passed: all on 9B / per task / per step | {mo['all on 9B']['passed']} / {mo['per task']['passed']} / {mo['per step']['passed']} (Part 8 fix applied) |
| Model calls for 8 tasks: all on 9B / per task / per step | {mo['all on 9B']['steps']} / {mo['per task']['steps']} / {mo['per step']['steps']} |
| Where per-step calls went | 2B {sp['2B']}, 4B {sp['4B']}, 9B {sp['9B']} |
| Cost vs all on 9B (**notional prices**) | per task {mo['per task']['vs_first']}, per step **{mo['per step']['vs_first']}** (${mo['per step']['cost_usd']:.6f} vs ${mo['all on 9B']['cost_usd']:.6f}) |
| Hermes Agent, "how much free disk space" | 2 steps: 9B (runs `df -h`), then 4B (reads the output) |"""
p = os.path.join(ROOT, "README.md")
s = open(p).read()
s = re.sub(r"<!-- reference:start -->.*?<!-- reference:end -->",
           "<!-- reference:start -->\n" + table + "\n<!-- reference:end -->", s, flags=re.S)
open(p, "w").write(s)
print("README reference table updated")
