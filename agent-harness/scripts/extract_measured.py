"""Collect the reference numbers from the executed notebook into data/measured.json.

Run after scripts/execute_notebook.sh. Routing times are measured separately by
scripts/measure_routing_time.py (stack up) and kept here.
Usage: .venv/bin/python scripts/extract_measured.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NB = os.path.join(ROOT, "docs", "agent_routing_workshop-executed-mi300x-48gb.ipynb")
nb = json.load(open(NB))
text = ""
for c in nb["cells"]:
    for o in c.get("outputs", []):
        text += "".join(o.get("text", "")) + "".join(o.get("data", {}).get("text/plain", "")) + "\n"

names = {"Qwen/Qwen3.5-9B": "all on 9B", "per-task": "per task", "per-step": "per step"}
modes = []
for m in re.finditer(r"^\s*(\S+): passed (\d+/\d+), (\d+) steps, ([\d.]+) s, \$([\d.]+) notional \(([^ ]+) vs", text, re.M):
    modes.append({"mode": names.get(m.group(1), m.group(1)), "passed": m.group(2), "steps": int(m.group(3)),
                  "seconds": float(m.group(4)), "cost_usd": float(m.group(5)),
                  "vs_first": "baseline" if m.group(1) == "Qwen/Qwen3.5-9B" else m.group(6)})
split = {}
for m in re.finditer(r"^(\S+)\s+2B: (\d+)\s+4B: (\d+)\s+9B: (\d+)", text, re.M):
    split[names.get(m.group(1), m.group(1))] = {"2B": int(m.group(2)), "4B": int(m.group(3)), "9B": int(m.group(4))}

# routing times come from scripts/measure_routing_time.py; keep whatever it wrote
path = os.path.join(ROOT, "data", "measured.json")
M = json.load(open(path)) if os.path.exists(path) else {}
M.pop("provisional", None)
M.update({
    "fleet_s": int(re.search(r"fleet up in (\d+) s", text).group(1)),
    "serve_s": int(re.search(r"router up in (\d+) s", text).group(1)),
    "vram_in_use_gib": float(re.findall(r"VRAM in use\s*:\s*([\d.]+) GiB", text)[-1]),
    "modes": modes,
    "split": split,
})
assert len(modes) == 3, f"expected 3 mode summaries, found {len(modes)}"
json.dump(M, open(path, "w"), indent=1)
print(json.dumps(M, indent=1))
