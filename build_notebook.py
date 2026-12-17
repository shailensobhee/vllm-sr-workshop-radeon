"""Build vllm_sr_workshop.ipynb from source cells. Run with .venv-build/bin/python build_notebook.py"""
import nbformat as nbf

nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip("\n")))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip("\n")))

md(r"""
# Route every prompt to the right model: vLLM Semantic Router on AMD Radeon

**Hardware:** one AMD Radeon PRO W7900 (48 GB, gfx1100) per attendee
**Software:** ROCm, Docker, vLLM `v0.35.0` (ROCm image), vLLM Semantic Router `v0.5.0`
**Models:** Qwen3.5-2B, Qwen3.5-4B, Qwen3.5-9B, served side by side on the one GPU

Most chat traffic is easy: greetings, quick facts, short rewrites. Send all of it to your biggest model and you pay big-model prices for work a small model could do. The vLLM Semantic Router (`vllm-sr`) sits in front of your models, reads each request and sends it to the cheapest model that can answer it well.

In this notebook you will:

1. Start three vLLM backends (2B, 4B, 9B) on one 48 GB GPU
2. Install and start the vLLM Semantic Router and its Dashboard
3. See which signals fire for a prompt, which decision wins and which model answers
4. Fix a routing mistake on the running router, without a restart
5. Replay a 30-prompt workload and measure what routing saves
6. Go from routing to a Mixture of Models: Select, Cascade, Fusion and Workflow
7. Score all four modes against two baselines (always 2B, always 9B) on questions with known answers
8. Design your own routing policy and score it

> The prices in this notebook are notional estimates we set in the config so cost shows up in the numbers. They are not quotes for any real service.
""")

md(r"""
## How semantic routing works

![one model vs a routed fleet](docs/diagrams/01-one-model-vs-fleet.png)

The router does three things for every request:

| Step | What happens | In this workshop |
|---|---|---|
| **Signals** | Small questions about the prompt, answered fast | `task` (chat, facts, writing, code, stem, analysis) and `depth` (instant, light, multi_step, deep), answered by a small decision model on the **CPU**; one regex keyword signal |
| **Decisions** | Rules over signals, checked from highest priority down; first match wins | `hard-to-large` (300), `medium-to-4b` (200), `easy-to-small` (100, the catch-all) |
| **Model** | The decision names the backend model | 2B, 4B or 9B, each a normal vLLM server |

![signals, decisions, models](docs/diagrams/02-signals-decisions-models.png)

Your app keeps using the OpenAI API. The only change is the model name: `vllm-sr/auto`.
""")

md(r"""
## What runs where

![workshop topology](docs/diagrams/03-workshop-topology.png)

The decision model runs on the CPU, so the whole GPU goes to the three backends. Each backend gets a fixed VRAM budget (measured on the reference run, see the README): 9.6 + 13.4 + 21.1 = 44.1 GiB of the card's 44.7 GiB (48 GB).
""")

md(r"""
---
# Part 1: Check the GPU

`sr_utils.py`, next to this notebook, holds the plumbing: Docker commands, health checks and HTTP calls. Open it whenever you want to see what a cell does.

**Expected output:** your GPU name, its ISA (`gfx1100` on a Radeon PRO W7900) and roughly 44.7 GiB of VRAM.
""")
code(r"""
import json, time
import sr_utils as sr

gpu = sr.gpu_report()
""")

md(r"""
---
# Part 2: Start three models on one GPU

Each model runs in its own vLLM container. The budget in GiB is turned into vLLM's `--gpu-memory-utilization` fraction for *your* card, so the same fleet fits a 48 GB W7900.

| Container | Model | Port | VRAM budget | Gets |
|---|---|---|---|---|
| `qwen35-2b` | Qwen3.5-2B | 8001 | 9.6 GiB | chat, greetings, quick facts |
| `qwen35-4b` | Qwen3.5-4B | 8002 | 13.4 GiB | writing, summaries, light analysis |
| `qwen35-9b` | Qwen3.5-9B | 8003 | 21.1 GiB | code, maths, multi-step reasoning |

Two of the vLLM flags matter here:
- `--language-model-only`: Qwen3.5 checkpoints ship a vision tower. We only send text, so we skip it and keep its memory for the KV cache.
- `--max-model-len 8192`: long enough for chat, short enough that three models share one card.

We start them one at a time. vLLM measures free memory when it starts, so two servers starting together can both claim the same memory.

**Expected output:** three `started ...` lines, then three `ready after N s` lines. The first start on a fresh machine takes a few minutes (compiling kernels and capturing CUDA graphs); later starts are faster.
""")
code(r"""
t0 = time.time()
for b in sr.FLEET:
    sr.start_backend(b)
    sr.wait_backend(b)
print(f"\nfleet up in {time.time() - t0:.0f} s")
sr.gpu_report();
""")

md(r"""
Quick check: ask every model the same question directly, with no router in the way.

**Expected output:** three short answers, all correct, with the 2B fastest.
""")
code(r"""
for b in sr.FLEET:
    r = sr.chat_direct(b, "In one sentence: what is a GPU?", max_tokens=48)
    print(f"{r['model']:18s} {r['latency_s']:.2f}s  {r['answer'].strip()[:90]}")
""")

md(r"""
---
# Part 3: Install and start the vLLM Semantic Router

The router is a pip package (`vllm-sr`) that drives a few containers. We pin `0.5.0`, the version this notebook was tested with.
""")
code(r"""
%pip install -q vllm-sr==0.5.0
!{sr.vllm_sr()} --version
""")

md(r"""
### The router config

`configs/workshop.yaml` is the whole routing policy. Three parts matter:

- **`providers.models`**: the three backends, where they listen, and a **notional** price per million tokens (2B: \$0.05 in / \$0.20 out, 4B: \$0.10 / \$0.40, 9B: \$0.30 / \$1.20).
- **`signals`**: the `task` and `depth` questions, plus one regex keyword signal.
- **`decisions`**: priority-ordered rules that pick a model.

`cost_baseline_model: Qwen/Qwen3.5-9B` tells the router what to compare against: "what would this request have cost on the big model?"

The next two cells print the decisions and validate the file.
""")
code(r"""
import yaml
cfg = yaml.safe_load(open("configs/workshop.yaml"))
for d in cfg["recipes"][0]["decisions"]:
    conds = [f"{c['type']}:{c['name']}" + (f"={c['label']}" if "label" in c else "")
             for c in d["rules"]["conditions"]] or ["(always)"]
    print(f"priority {d['priority']}  {d['name']:15s} -> {d['modelRefs'][0]['model']:16s}  if {' OR '.join(conds)}")
""")
code(r"""
print(sr.cli("config", "validate", "--config", "configs/workshop.yaml").stdout[-600:])
""")

md(r"""
### Start it

`vllm-sr serve` starts the router (OpenAI API on **:8899**) and the Dashboard (**:8700**), then waits until both are ready.

- `--platform cpu`: run the decision model on the CPU, so the GPU stays with the backends.
- `--minimal --dashboard`: skip the Grafana and Prometheus stack and keep the Dashboard.

If the router images and the decision model are already on the machine (they are on workshop machines), this takes about 15 seconds. On a machine that has never run it, the first run downloads them first. When the command returns, the stack is up.

**Expected output:** the tail of the startup summary, then `router + dashboard ready`.
""")
code(r"""
t0 = time.time()
r = sr.cli("serve", "--config", "configs/workshop.yaml", "--platform", "cpu",
           "--minimal", "--dashboard", timeout=2400)
print("\n".join(r.stdout.splitlines()[-12:]))
sr.wait_router()
print(f"serve took {time.time() - t0:.0f} s")
""")

md(r"""
### First routed request

Same OpenAI API, model `vllm-sr/auto`. We send the debug header `x-vsr-debug: true`, so the router tells us what it decided in the `x-vsr-*` response headers.

**Expected output:** the capital of Japan question goes to `easy-to-small` and `Qwen/Qwen3.5-2B`.
""")
code(r"""
res = sr.ask("What is the capital of Japan?")
sr.show(res)
print()
for k in ("x-vsr-selected-decision", "x-vsr-selected-model", "x-vsr-cost"):
    print(f"{k}: {res['headers'].get(k)}")
""")

md(r"""
Next, four prompts of different difficulty.

**Expected output:** the casual and factual prompts land on the 2B, the rewrite on the 4B, and the code and maths prompts on the 9B. Routing itself adds roughly 0.15 s (one CPU pass of the decision model).
""")
code(r"""
prompts = [
    "Good morning! How are you today?",
    "Rewrite this to sound more polite: send me the report now.",
    "Write a Python function that checks whether a string is a palindrome.",
    "Solve for x: 2x^2 - 8x + 6 = 0. Show the steps.",
]
for p in prompts:
    sr.show(sr.ask(p, max_tokens=200)); print()
""")

md(r"""
---
# Part 4: Tour the Dashboard

Open **http://localhost:8700** in your browser (on a remote machine, forward the port: `ssh -L 8700:localhost:8700 <host>`).

On first visit the Dashboard asks you to create an admin account. The next cell does it for you over the Dashboard's own API and prints the login.
""")
code(r"""
sr.register_admin()
""")

md(r"""
Things to look at, in this order:

1. **Decisions**: the three rules, their priorities, and the model each one picks.
2. **Signals**: the `task` and `depth` questions and the `explicit_deep_dive` keyword regex.
3. **Topology**: request -> signals -> decisions -> models, as a graph.
4. **Backend models**: the three vLLM servers and their notional prices.
5. **Requests**: every request you just sent, with the decision, model and cost.

![Dashboard: decisions](docs/screens/decisions.png)

### Why did it pick that model?

The Dashboard shows what happened. `vllm-sr route preview` shows why: it runs only the signals and decisions, calls no model and prints every signal score.

**Expected output:** each prompt with its top `task` and `depth` scores, the matched signals, and the chosen decision.
""")
code(r"""
for p in ["What is the capital of Japan?",
          "Summarize the key points of our CI pipeline in three bullets.",
          "Write a Python function that checks whether a string is a palindrome."]:
    sr.show_preview(sr.preview(p))
""")

md(r"""
---
# Part 5: Your turn: fix a routing mistake

Look at this one:
""")
code(r"""
sr.show_preview(sr.preview("What does HTTP status 404 mean?"))
""")

md(r"""
`task` is correctly `facts`, but the decision model also scores `depth` as `deep`, so `hard-to-large` wins and a one-line lookup goes to the 9B. The answer is fine; it just costs about six times what the 2B would charge.

**Your task:** add a rule that sends short "what does X mean?" questions to the 2B, without touching the decision model.

1. Add a **keyword signal** called `definition_lookup` with a regex that matches `what does ... mean?` (and `define ...`).
2. Add a **decision** called `definition-to-small` that fires on that signal and picks `Qwen/Qwen3.5-2B`.
3. Give it a priority **above** `hard-to-large` (300), because the highest priority wins.

Edit the cell below, then run it. It writes `configs/my-workshop.yaml`, validates it and applies it to the running router without a restart.

*(The solution is in `configs/exercise-solution.yaml`.)*
""")
code(r"""
import copy
my = copy.deepcopy(cfg)
recipe = my["recipes"][0]

# 1. The signal: a case-insensitive regex. Fill in the pattern.
recipe["signals"]["keywords"].append({
    "name": "definition_lookup",
    "operator": "OR",
    "method": "regex",
    "case_sensitive": False,
    "keywords": [r"^what (does|is) .{1,60}\bmean\??$", r"^define\b"],   # <- your regex here
})

# 2. The decision. Pick a priority that beats hard-to-large (300).
recipe["decisions"].append({
    "name": "definition-to-small",
    "description": "Short 'what does X mean' lookups go to the 2B.",
    "priority": 400,                                                     # <- your priority here
    "rules": {"operator": "AND",
              "conditions": [{"type": "keyword", "name": "definition_lookup"}]},
    "modelRefs": [{"model": "Qwen/Qwen3.5-2B", "use_reasoning": False}],
})

yaml.safe_dump(my, open("configs/my-workshop.yaml", "w"), sort_keys=False)
print(sr.cli("config", "validate", "--config", "configs/my-workshop.yaml").stdout[-300:])
print(sr.cli("config", "apply", "--config", "configs/my-workshop.yaml").stdout[-300:])
""")

md(r"""
Check it. **Expected output:** both definition questions now match `keyword:definition_lookup` and go to `definition-to-small` and the 2B. The Japan and palindrome prompts route exactly as before.
""")
code(r"""
time.sleep(3)
for p in ["What does HTTP status 404 mean?", "What does idempotent mean?",
          "What is the capital of Japan?",
          "Write a Python function that checks whether a string is a palindrome."]:
    sr.show_preview(sr.preview(p))
sr.show(sr.ask("What does HTTP status 404 mean?", max_tokens=80))
""")

md(r"""
Open **Decisions** in the Dashboard again: `definition-to-small` is there, at priority 400.

Now put the workshop config back, so Part 6 measures the same policy for everyone.
""")
code(r"""
print(sr.cli("config", "apply", "--config", "configs/workshop.yaml").stdout[-200:])
time.sleep(3)
sr.show_preview(sr.preview("What does HTTP status 404 mean?"))
""")

md(r"""
---
# Part 6: What does routing save?

`data/workload.json` holds 30 prompts that look like a day of internal chat traffic: 15 easy, 7 medium, 8 hard. We send all 30 through `vllm-sr/auto`. For every request the router records what it **spent** on the model it picked, and what the same tokens would have cost on the **baseline** 9B.

**Expected output:** a count of requests per model, and spend vs baseline from `vllm-sr usage`.
""")
code(r"""
from collections import Counter
workload = sr.load_workload()
t_start = time.time()
rows = sr.run_workload(workload)
elapsed = time.time() - t_start

per_model = Counter(r["model"] for r in rows)
for m, n in sorted(per_model.items()):
    print(f"{m:18s} {n:2d} requests  ({n / len(rows):.0%})")
""")
code(r"""
time.sleep(2)                      # let the router flush its replay records
u = sr.usage(time.time() - t_start)
assert u["requests"]["completed"] == len(rows), f"usage window caught {u['requests']['completed']} requests, expected {len(rows)}"
c = next(x for x in u["cost"] if x["currency"] == "USD")
print(f"requests        : {u['requests']['completed']} completed, {u['requests']['failed']} failed")
print(f"actual spend    : ${c['actual_spend']:.6f}   (notional prices)")
print(f"9B baseline     : ${c['baseline_spend']:.6f}")
print(f"saved           : ${c['total_saved']:.6f}  = {c['total_saved'] / c['baseline_spend']:.1%}")
""")

md(r"""
The same numbers as a chart. Per-request cost is the router's own `x-vsr-cost`; the baseline bar prices the same requests at the 9B rate.
""")
code(r"""
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(7, 3))
ax.barh(["all on Qwen3.5-9B", "routed (vllm-sr/auto)"], [c["baseline_spend"] * 1e3, c["actual_spend"] * 1e3],
        color=["#7f7f7f", "#ED1C24"])
ax.set_xlabel("notional cost for 30 requests (USD x 1000)")
ax.set_title(f"Routing saved {c['total_saved'] / c['baseline_spend']:.0%} on this workload (estimate)")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
plt.tight_layout(); plt.show()
""")

md(r"""
### Where did the router get it wrong?

A saving only counts if the answers stay good, so check the mismatches: prompts we labelled `small` that went to a bigger model (over-routing costs money), and prompts we labelled `large` that went to a smaller one (under-routing costs quality).

**Expected output:** a short list. Over-routes of simple lookups (like the 404 question) are the usual pattern; Part 5 showed how to fix them with a keyword rule.
""")
code(r"""
tier_of = {"Qwen/Qwen3.5-2B": "small", "Qwen/Qwen3.5-4B": "medium", "Qwen/Qwen3.5-9B": "large"}
rank = {"small": 0, "medium": 1, "large": 2}
for r in rows:
    got = tier_of.get(r["model"], "?")
    if got != r["expected_tier"]:
        kind = "over-route " if rank[got] > rank[r["expected_tier"]] else "under-route"
        print(f"{kind}  expected {r['expected_tier']:6s} got {got:6s}  {r['prompt'][:70]}")
""")

md(r"""
Open **Requests** in the Dashboard: all 30 are there with decision, model and cost.

---
# Part 7: From routing to Mixture of Models

So far the router has picked one model per request. In a Mixture of Models (MoM), several models can also work on the same request. vLLM-SR has four ways to do this, and each one is a recipe in the same config:

| Mode | `model` you send | What happens | Algorithm in the config |
|---|---|---|---|
| **Select** | `vllm-sr/auto` | Signals pick one model (Parts 3-6) | decisions + `vela3-fast` |
| **Cascade** | `vllm-sr/cascade` | Try the 2B; if it is not confident, try the 4B, then the 9B | `escalate` |
| **Fusion** | `vllm-sr/fusion` | 2B and 4B answer in parallel; the 9B compares them and writes the final answer | `fusion` |
| **Workflow** | `vllm-sr/flow` | The 4B drafts; the 9B reviews and finalizes | `workflows` |

Fusion and Workflow are marked experimental upstream (v0.5.0). From the app's side, only the `model` field changes.

Load the MoM config: it keeps everything from `workshop.yaml` and adds three recipes behind three new entrypoints.

**Expected output:** `/v1/models` lists four names.
""")
code(r"""
import requests
print(sr.cli("config", "apply", "--config", "configs/mom-modes.yaml").stdout[-200:])
time.sleep(3)
print([m["id"] for m in requests.get(f"{sr.ROUTER}/v1/models").json()["data"]])
""")

md(r"""
Here are the new parts of the config. The cascade accepts an answer when the model's average token probability is at least `gte`; otherwise it moves to the next size up.
""")
code(r"""
import yaml
mom = yaml.safe_load(open("configs/mom-modes.yaml"))
for r in mom["recipes"]:
    if r["name"] in ("cascade", "fusion", "flow"):
        print(f"--- recipe {r['name']}")
        print(yaml.safe_dump(r["decisions"][0]["algorithm"], sort_keys=False))
""")

md(r"""
### One request, four modes

The Fusion and Workflow responses carry a trace (`fusion` / `flow` in the JSON body), so you can see every model's contribution.

**Expected output:** the same correct answer from each mode, with very different numbers of model calls and costs.
""")
code(r"""
items = sr.load_mom_eval()
q = items[12]           # a GSM8K maths problem
print(q["q"], "\nknown answer:", q["a"], "\n")
for mode in ["vllm-sr/auto", "vllm-sr/cascade", "vllm-sr/fusion", "vllm-sr/flow"]:
    r = sr.ask_mom(q, mode)
    print(f"{mode:16s} correct={r['correct']!s:5s} final={r['final_model']:16s} calls={r['calls']!s:4s} "
          f"cost=${r['cost_usd']:.6f}  {r['latency_s']:.1f}s")
""")
code(r"""
d = requests.post(f"{sr.ROUTER}/v1/chat/completions", timeout=300, json={
    "model": "vllm-sr/fusion", "messages": [{"role": "user", "content": q["q"] + sr.MOM_SUFFIX}],
    "max_tokens": 1024, "temperature": 0, "chat_template_kwargs": {"enable_thinking": False}}).json()
for p in d["fusion"]["responses"]:
    print(f"== panel {p['model']}:\n{p['content'][-300:]}\n")
print(f"== judge {d['fusion']['judge_model']} (final):\n{d['choices'][0]['message']['content'][-300:]}")
""")

md(r"""
---
# Part 8: Measure the modes against two baselines

`data/mom/mom_eval.json` has 24 questions with known answers: 12 easy facts and 12 multi-step maths problems from the GSM8K test set. We score every mode plus two baselines, always the 2B (cheapest) and always the 9B (strongest).

- **acc**: correct answers out of 24 (the last `ANSWER:` line, numbers compared exactly).
- **cost**: the router's own `x-vsr-cost`, summed (notional prices from Part 3).
- **left 2B**: share of requests whose final answer came from a model bigger than the 2B. For the cascade this is the **escalation rate**.

This takes about 3 to 5 minutes; Fusion and Workflow make 3 model calls per request.
""")
code(r"""
t_mom = time.time()
modes = {"always 2B": sr.SMALL, "always 9B": sr.LARGE, "Select": "vllm-sr/auto",
         "Cascade": "vllm-sr/cascade", "Fusion": "vllm-sr/fusion", "Workflow": "vllm-sr/flow"}
results = {label: sr.run_mom(items, m) for label, m in modes.items()}
summary = sr.mom_table(results)
""")
code(r"""
final, attempts = sr.cascade_escalations(time.time() - t_mom)
print("cascade: final model ->", dict(final))
print("cascade: model calls per request ->", dict(sorted(attempts.items())))
""")
code(r"""
fig, ax = plt.subplots(figsize=(7, 4))
for label, s in summary.items():
    ax.scatter(s["cost"] * 1e3, s["accuracy"] * 100, s=80)
    ax.annotate(label, (s["cost"] * 1e3, s["accuracy"] * 100), textcoords="offset points", xytext=(6, 4))
ax.set_xlabel("notional cost for 24 requests (USD x 1000)")
ax.set_ylabel("correct (%)")
ax.set_title("Quality vs cost: four MoM modes and two baselines")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
plt.tight_layout(); plt.show()
""")

md(r"""
### Read the result

- **Select** should match the 9B on quality while sending easy questions to smaller models.
- **Cascade** is the cheapest way to fix the 2B's misses, but only when the confidence signal is right. Check its wrong answers below: a confident wrong answer is never escalated, because token probability measures how sure the model is, not whether it is correct.
- **Fusion** and **Workflow** make roughly 3 model calls per request. The extra calls help most on hard questions and add nothing on easy ones.
""")
code(r"""
for r in results["Cascade"]:
    if not r["correct"]:
        print(f"[{r['kind']}] final={r['final_model']}  {r['q'][:70]}\n    ...{r['answer'][-90:]!r}")
""")

md(r"""
---
# Part 9: Challenge: design your own routing policy

**Goal:** beat Select on cost without losing accuracy, or beat the 9B on accuracy at lower cost.

Ideas, all of them config changes in a copy of `configs/mom-modes.yaml`:

1. **Mix the modes:** send `depth: deep` prompts to Fusion and everything else to Select (one decision whose `algorithm` is `fusion`, at a higher priority than `hard-to-large`).
2. **Tune the cascade:** change `accept.confidence.gte` (we use 0.95). Lower is cheaper, higher escalates more. Where does accuracy stop improving?
3. **Cheaper fusion:** make the 4B the judge, or drop the 2B from the panel.
4. **Workflow roles:** change the reviewer prompt, or add a third step.

The cell below saves your config, applies it, scores it and adds it to the table. Restore with `configs/workshop.yaml` afterwards.
""")
code(r"""
import shutil
shutil.copy("configs/mom-modes.yaml", "configs/my-policy.yaml")   # edit configs/my-policy.yaml, then rerun from here
print(sr.cli("config", "apply", "--config", "configs/my-policy.yaml").stdout[-200:])
time.sleep(3)
MY_MODEL = "vllm-sr/auto"      # or vllm-sr/cascade, vllm-sr/fusion, vllm-sr/flow, or your own entrypoint
results["my policy"] = sr.run_mom(items, MY_MODEL)
_ = sr.mom_table(results)
""")
code(r"""
print(sr.cli("config", "apply", "--config", "configs/workshop.yaml").stdout[-200:])
""")

md(r"""
---
# Summary

- Your app calls one model name, `vllm-sr/auto`, and the router picks the backend for each request.
- Signals are cheap questions about the prompt (here, a small decision model on the CPU plus a regex). Decisions are rules over signals, and the highest matching priority wins.
- Three current models fit on one 48 GB Radeon PRO W7900 with fixed VRAM budgets.
- The routing policy is a config file. You changed it on the running router with `vllm-sr config apply` and checked it with `vllm-sr route preview`, without restarts or code changes.
- The router records actual and baseline spend for every request, so you can read the saving from `vllm-sr usage` or the Dashboard.
- The same router runs a Mixture of Models. Select picks one model, Cascade escalates on low confidence, Fusion has a judge merge a panel's answers and Workflow chains roles. Each is a recipe behind its own `model` name, and you measured all four against always-2B and always-9B.

# Exercises

1. Lower `easy-to-small`'s scope: make greetings and thanks go to the 2B even when `depth` says `light`. Check with `route preview`.
2. Add a `writing` keyword signal for "translate" and route translations to the 4B. Does it change the Part 6 savings?
3. Send `"model": "Qwen/Qwen3.5-9B"` instead of `vllm-sr/auto`. What do the `x-vsr-*` headers say? When would an app want to bypass routing?
4. Change the notional prices in `configs/workshop.yaml` to the real prices your team pays, `config apply`, and rerun Part 6.

### Clean up
""")
code(r"""
# Uncomment to stop everything this notebook started.
# print(sr.cli("stop").stdout[-300:])
# sr.stop_fleet()
""")

nb["cells"] = C
nb.metadata["kernelspec"] = {"name": "vllm-sr-workshop", "display_name": "Python (vllm-sr workshop)", "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
nbf.write(nb, "vllm_sr_workshop.ipynb")
import subprocess, sys
subprocess.run([sys.executable, "scripts/embed_notebook_images.py", "vllm_sr_workshop.ipynb"], check=True)
print("cells:", len(C))
