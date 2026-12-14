"""Pull the Part 8 MoM table out of the executed notebook into data/mom/measured_mom.json (read by the deck)."""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
nb = json.load(open(sys.argv[1] if len(sys.argv) > 1 else
                    os.path.join(ROOT, "docs", "vllm_sr_workshop-executed-mi300x-48gb.ipynb")))
text = "\n".join("".join(o.get("text", "")) for c in nb["cells"] if c["cell_type"] == "code"
                 for o in c.get("outputs", []) if o.get("output_type") == "stream")
rows, cascade = {}, {}
for line in text.splitlines():
    m = re.match(r"^(always 2B|always 9B|Select|Cascade|Fusion|Workflow)\s+(\d+)%\s+(\d+)\s+(\d+)\s+([\d.]+)\s+(\d+)"
                 r"\s+([\d.]+)\s+([\d.]+)\s+(\d+)%$", line)
    if m:
        k = m.group(1)
        rows[k] = {"acc_pct": int(m.group(2)), "easy": int(m.group(3)), "hard": int(m.group(4)),
                   "cost_usd": float(m.group(5)), "tokens": int(m.group(6)), "p50_s": float(m.group(7)),
                   "p90_s": float(m.group(8)), "left_small_pct": int(m.group(9))}
    m = re.match(r"^cascade: model calls per request -> (\{.*\})$", line)
    if m:
        cascade["calls"] = {int(k): v for k, v in eval(m.group(1)).items()}
    m = re.match(r"^cascade: final model -> (\{.*\})$", line)
    if m:
        cascade["final"] = eval(m.group(1))
need = ["always 2B", "always 9B", "Select", "Cascade", "Fusion", "Workflow"]
missing = [k for k in need if k not in rows]
assert not missing, f"Part 8 table rows missing from the executed notebook: {missing}"
assert cascade.get("calls"), "cascade escalation line missing from the executed notebook"
n = len(json.load(open(os.path.join(ROOT, "data", "mom", "mom_eval.json"))))
out = {"n_questions": n, "rows": rows, "cascade": cascade}
json.dump(out, open(os.path.join(ROOT, "data", "mom", "measured_mom.json"), "w"), indent=1)
print(json.dumps(out, indent=1))
