"""Workshop slides for Parts 7-9: from routing to Mixture of Models (Select / Cascade / Fusion / Workflow).

Executed inside build_deck.py's namespace. Numbers come from data/mom/measured_mom.json, which
scripts/extract_mom_measured.py writes from the executed notebook. Nothing here is typed by hand.
"""
MM = json.load(open(os.path.join(ROOT, "data", "mom", "measured_mom.json")))
R = MM["rows"]
NQ = MM["n_questions"]

# A. From routing to MoM
s = new(); title(s, "From routing to a Mixture of Models")
lead(s, [("Routing picks ", {}), ("one model", {"bold": True, "color": CYAN}),
         (" per request. A Mixture of Models can also make models ", {}),
         ("work together", {"bold": True, "color": ORANGE}), (" on one request.", {})])
modes = [("Select", "vllm-sr/auto", ["Signals pick one model", "1 model call", "Parts 3 to 6"], CYAN),
         ("Cascade", "vllm-sr/cascade", ["2B first; climb to 4B, 9B", "if the answer is not confident", "algorithm: escalate"], ORANGE),
         ("Fusion", "vllm-sr/fusion", ["2B and 4B answer in parallel", "9B judges, writes answer", "algorithm: fusion"], RED),
         ("Workflow", "vllm-sr/flow", ["4B drafts, 9B reviews", "9B writes the final answer", "algorithm: workflows"], ORANGE)]
for i, (h, m, b, c) in enumerate(modes):
    x = 0.64 + i * 3.09
    card(s, x, 2.35, 2.79, 2.55, c, h, [[(m, {"bold": True, "color": c})]] + b, badge=i + 1, body_size=12.5)
callout(s, 5.20, [("Same API, same config file. ", {"bold": True, "color": WHITE}),
                  ("Each mode is a recipe behind its own model name; your app only changes the ", {}),
                  ("model", {"bold": True, "color": CYAN}), (" field. Fusion and Workflow are experimental in v0.5.0.", {})],
        h=0.9, accent=ORANGE)

# B. The config
s = new(); title(s, "Four modes, one config")
lead(s, [("configs/mom-modes.yaml", {"bold": True, "color": CYAN}),
         (" keeps the workshop policy and adds three recipes and three entrypoints.", {})])
terminal(s, 0.64, 2.25, 4.0, 3.6, "Cascade", [
    [("type: escalate", {"color": ORANGE})], "escalate:", "  order: size",
    "  accept:", "    confidence:", "      method: avg_logprob", [("      gte: 0.95", {"color": CYAN})],
    "budget: {max_calls: 3}"], size=12.5)
terminal(s, 4.69, 2.25, 4.0, 3.6, "Fusion", [
    [("type: fusion", {"color": ORANGE})], "fusion:", "  analysis_models:", "    - Qwen/Qwen3.5-2B",
    "    - Qwen/Qwen3.5-4B", "  model: Qwen/Qwen3.5-9B", [("  min_successful_responses: 2", {"color": CYAN})]], size=12.5)
terminal(s, 8.74, 2.25, 3.95, 3.6, "Workflow", [
    [("type: workflows", {"color": ORANGE})], "workflows:", "  mode: static", "  roles:",
    "    - drafter: Qwen3.5-4B", "    - reviewer: Qwen3.5-9B", "  final: Qwen3.5-9B"], size=12.5)
callout(s, 6.05, [("Trap we hit: ", {"bold": True, "color": WHITE}),
                  ("with min_successful_responses: 1, Fusion cancels the slower panel model as soon as one answers, "
                   "and the panel silently becomes one model.", {})], h=0.75, accent=RED)

# C. Measured
s = new(); title(s, "Measured: four modes against two baselines")
lead(s, [(f"{NQ} questions with known answers: 12 easy facts, 12 GSM8K maths problems. ", {}),
         ("Notional prices, one reference run.", {"bold": True, "color": WHITE})], size=15)
cols = [("MODE", 0.64, 2.2), ("CORRECT", 2.9, 1.4), ("EASY / HARD", 4.35, 1.6), ("COST $", 6.0, 1.6),
        ("TOKENS", 7.65, 1.3), ("P50 LATENCY", 9.0, 1.7), ("LEFT THE 2B", 10.75, 1.8)]
for h, x, w in cols:
    txt(s, x + 0.26, 2.02, w, 0.3, [[(h, {"bold": True, "color": GREY})]], size=12.5)
order = ["always 2B", "always 9B", "Select", "Cascade", "Fusion", "Workflow"]
acc = {"always 2B": DIM, "always 9B": DIM, "Select": CYAN, "Cascade": ORANGE, "Fusion": RED, "Workflow": ORANGE}
for i, k in enumerate(order):
    r = R[k]; y = 2.40 + i * 0.55
    rect(s, 0.64, y, 12.05, 0.48, CARD, EDGE); rect(s, 0.64, y, 0.07, 0.48, acc[k])
    vals = [k, f"{r['acc_pct']}%", f"{r['easy']} / {r['hard']}", f"{r['cost_usd']:.5f}", f"{r['tokens']:,}",
            f"{r['p50_s']:.1f} s", f"{r['left_small_pct']}%"]
    for j, ((_h, x, w), v) in enumerate(zip(cols, vals)):
        run = [(v, {"bold": True, "color": WHITE})] if j == 0 else [(v, {})]
        txt(s, x + 0.26, y, w, 0.48, [run], size=13, anchor=MSO_ANCHOR.MIDDLE)
calls = MM["cascade"]["calls"]
esc = sum(v for k, v in calls.items() if int(k) > 1)
callout(s, 5.80, [("Cascade escalated ", {}), (f"{esc} of {sum(calls.values())}", {"bold": True, "color": ORANGE}),
                  (" requests. Token confidence is not correctness: a confident wrong answer is never escalated.", {})],
        h=0.68, accent=ORANGE)

# D. Challenge
s = new(); title(s, "Challenge: design your own routing policy")
lead(s, [("Beat Select on cost without losing accuracy, ", {}), ("or", {"bold": True, "color": ORANGE}),
         (" beat the 9B on accuracy at a lower cost. Score it with the Part 8 cell.", {})])
for i, (h, b, c) in enumerate([
        ("Mix the modes", ["deep prompts to Fusion,", "everything else to Select", "(one decision, higher priority)"], CYAN),
        ("Tune the cascade", ["change accept.confidence.gte", "lower is cheaper,", "where does accuracy stop?"], ORANGE),
        ("Cheaper fusion", ["make the 4B the judge,", "or drop the 2B", "from the panel"], RED),
        ("Workflow roles", ["rewrite the reviewer prompt,", "or add a third step"], ORANGE)]):
    card(s, 0.64 + i * 3.09, 2.35, 2.79, 2.45, c, h, b, badge=i + 1)
callout(s, 5.10, [("20 minutes. ", {"bold": True, "color": WHITE}),
                  ("Edit configs/my-policy.yaml, apply it live, and your row lands in the same table as the baselines.", {})],
        h=0.8)
