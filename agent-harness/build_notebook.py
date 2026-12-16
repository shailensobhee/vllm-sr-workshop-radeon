"""Build agent_routing_workshop.ipynb. Run with .venv/bin/python build_notebook.py

Code cells must stay in step with docs/agent_routing_workshop-executed-*.ipynb; after a
markdown-only change, scripts/sync_executed.py copies the new text into the executed copy.
"""
import nbformat as nbf

nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip("\n")))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip("\n")))

# ---------------------------------------------------------------- introduction
md(r"""
# Route every step of an agent: vLLM Semantic Router on AMD Radeon

**Hardware:** one AMD Radeon PRO W7900 (48 GB, gfx1100) per attendee  
**Software:** ROCm, Docker, vLLM (ROCm image), vLLM Semantic Router `v0.5.0`, Hermes Agent  
**Models:** Qwen3.5-2B, Qwen3.5-4B and Qwen3.5-9B with tool calling, side by side on the one GPU

An AI agent calls its model many times to finish one task: once to choose a tool, again to read what the tool returned, again to write the answer. Choosing the tool is the hard part; reading a number back is easy. If every call goes to your biggest model, the easy calls cost as much as the hard ones. The **vLLM Semantic Router** (`vllm-sr`) sits between the agent and your models and picks a model for **each call**: the big one where it matters, a smaller one where it does not.

In this notebook you will:

1. Start three vLLM backends (2B, 4B, 9B) with tool calling on one 48 GB GPU
2. Install and start the vLLM Semantic Router with a policy written for agents
3. Run a small agent and see which model handled each of its steps
4. Keep one model for a whole task with two HTTP headers
5. Explore the router's Dashboard
6. Route a real agent, Hermes, without changing its code
7. Fix a routing mistake yourself, live, without restarting anything
8. Measure what routing saves, and check that the answers are still right

> Prices in this notebook are **notional**: we set them in the config to make cost visible. They are not quotes for any real service.
""")

md(r"""
## What an agent does

An **agent** is a program that uses a language model to finish a task with the help of **tools**: functions such as "run a command" or "read a file". The program that runs the agent is its **agent harness**, and its loop is short:

1. Send the conversation and the list of tools to the model.
2. If the model replies with a **tool call**, run the tool and add the **tool result** to the conversation.
3. Repeat until the model replies with a plain answer.

Each pass through the loop is one **step**, and each step is a separate request to the model. That is what lets a router choose a model per step.

![app vs agent](docs/diagrams/01-app-vs-agent.png)

You will use two harnesses: `harness.py`, a small one written for this notebook so you can watch every step, and **Hermes Agent**, a ready-made open-source one, to show that a real agent needs no code changes.
""")

md(r"""
## How semantic routing works for an agent

The router does three things for every request, which for an agent means every step:

| Step | What happens | In this workshop |
|---|---|---|
| **Signals** | Small facts about the request, found fast | `has_tools` and `tool_loop` read the request's shape: are tools offered, is the latest message a tool result. `task` and `depth` are answered by a small decision model on the **CPU**. One regex keyword signal. |
| **Decisions** | Rules over signals, checked from the highest priority down; the first match wins | `hard-to-9b` (300), `tool-results-to-4b` (250), `plan-tools-to-9b` (200), `easy-to-2b` (100, the catch-all) |
| **Model** | The decision names the backend | 2B, 4B or 9B, each a normal vLLM server |

> **The decision model** is a small model inside the router (`vela3-fast`), separate from the three Qwen models. It never answers the user. It only answers the multiple-choice questions written in the router's config, such as "what kind of task is this?", and gives each choice a confidence score. It runs on the CPU, and `vllm-sr` downloads it the first time the router starts.

This is one agent step through the router:

![request lifecycle per step](docs/diagrams/02-lifecycle-per-step.png)

Your agent keeps using the OpenAI API. The only change is its address, the router, and the model name: `vllm-sr/auto`.
""")

md(r"""
## What runs where

![topology](docs/diagrams/04-topology.png)

The decision model runs on the CPU, so the whole GPU goes to the three backends: 7.6 + 13.0 + 23.5 = 44.1 GiB of the 48 GB card.

| Service | Port | Runs on |
|---|---|---|
| Qwen3.5-2B, 4B, 9B (vLLM) | 8001, 8002, 8003 | GPU |
| vLLM Semantic Router, OpenAI API | 8899 | CPU |
| Router management API | 8080 | CPU |
| Dashboard | 8700 | CPU |
| Decision model `vela3-fast` | inside the router | CPU |

### Files next to this notebook

| File | What it is | Used in |
|---|---|---|
| `agent_utils.py` | The plumbing: Docker commands, health checks, the `vllm-sr` command. Loaded as `sr`. | All parts |
| `configs/agent-routing.yaml` | The routing policy: models, signals, decisions. | Part 3 |
| `harness.py` | Our small agent: four tools and the agent loop. | Parts 4, 5, 8 |
| `workload.py` | Runs tasks, checks the answers, prints the results. Loaded as `w`. | Parts 4, 5, 8, 9 |
| `hermes-home/config.yaml` | Settings that point Hermes Agent at the router. | Part 7 |
| `configs/exercise-solution.yaml` | The answer to the exercise. | Parts 8, 9 |
| `data/tasks.json` | Eight test tasks, each with a check for a correct answer. | Part 9 |

You do not need to read the Python files to follow along; each part says what it uses.
""")

# ---------------------------------------------------------------- part 1
md(r"""
---
# Part 1: Check the GPU

**Goal:** see that the GPU is visible and empty. **Time:** a few seconds.

`agent_utils.py`, next to this notebook, holds the plumbing. We load it as `sr`. Open it any time: it is plain Python.
""")
code(r"""
import time, json
import agent_utils as sr
sr.gpu_report();
""")

# ---------------------------------------------------------------- part 2
md(r"""
---
# Part 2: Start three models on one GPU

**Goal:** three models running on the GPU, each on its own port. **Time:** about 8 minutes.

Each model runs in its own vLLM container, with a fixed share of the GPU:

| Container | Model | Port | VRAM budget | Handles |
|---|---|---|---|---|
| `qwen35-2b` | Qwen3.5-2B | 8001 | 7.6 GiB | small talk: greetings, thanks |
| `qwen35-4b` | Qwen3.5-4B | 8002 | 13.0 GiB | reading tool results, writing the answer |
| `qwen35-9b` | Qwen3.5-9B | 8003 | 23.5 GiB | choosing tools, multi-step reasoning |

Flags worth knowing:

- `--enable-auto-tool-choice --tool-call-parser qwen3_coder`: lets the model answer with a tool call, which an agent needs.
- `--max-model-len 32768`: agent requests carry the tool list and every earlier step, so they get long.
- `--language-model-only`: Qwen3.5 checkpoints include a vision part. We only send text, so we skip it and keep the memory for the KV cache.

The cell prints the plan (`sr.FLEET`), then `sr.start_fleet()` starts the models **one at a time**: vLLM measures free GPU memory when it starts, so starting them together can go wrong.

While it runs, read ahead to "The policy" in Part 3.
""")
code(r"""
for b in sr.FLEET:
    print(f"{b['name']:10s} {b['model']:18s} {b['vram_gib']:5.1f} GiB  {b['role']}")
print()
fleet_s = sr.start_fleet()
sr.gpu_report();
""")

# ---------------------------------------------------------------- part 3
md(r"""
---
# Part 3: Start the router

**Goal:** the router running in front of the three models, with a policy for agents. **Time:** about a minute.

The router comes as a pip package, `vllm-sr`. Its command starts the router, the decision model and the Dashboard in Docker. It does not start the models: it sends requests to the three you just started.
""")
code(r"""
%pip install -q vllm-sr==0.5.0
!{sr.vllm_sr()} --version
""")

md(r"""
### The policy

The router's behaviour lives in one file, `configs/agent-routing.yaml`. The plan in one line: **the 9B plans and picks tools, the 4B reads tool results, the 2B handles small talk.**

To do that, the router reads these signals:

| Signal | Kind | What it reads | Changes during a task? |
|---|---|---|---|
| `has_tools` | conversation | the request declares tools | no |
| `tool_loop` | conversation | the latest message is a tool result | **yes** |
| `task` (chat, lookup, writing, analysis) | decision model | the user's message | no |
| `depth` (instant, light, multi_step) | decision model | the user's message | no |
| `explicit_deep_dive` | keyword | "step by step", "prove", "derive" | no |

The user's message is the same at every step of a task, so `task` and `depth` do not change. What changes is the request itself: later steps carry tool results. `tool_loop` sees that, and it needs no model, only the shape of the request. This is how the two conversation signals look in the file:

```yaml
conversation:
  - name: has_tools
    description: The request declares at least one tool.
    feature:
      type: count
      source:
        type: tool_definition
    predicate:
      gte: 1
  - name: tool_loop
    description: The agent is inside a tool cycle; the latest message is a tool result.
    feature:
      type: exists
      source:
        type: active_tool_loop
```

`task` and `depth` are questions for the decision model, written in plain English in the same file:

```yaml
systemone:
  - name: depth
    description: How much reasoning the request needs.
    question:
      type: choice
      instructions: How much reasoning does a strong expert need to answer this request well?
      choices:
        - key: instant
          description: Answer immediately, with no thinking
        - key: light
          description: A little thought, one or two simple steps
        - key: multi_step
          description: Multi-step reasoning, a calculation or a careful check
```

The decision model picks one choice and gives it a confidence score. You will use that score in Part 8.

Four decisions turn the signals into a model:

| Priority | Decision | Rule | Model |
|---|---|---|---|
| 300 | `hard-to-9b` | depth is multi_step, or a deep-dive keyword | 9B |
| 250 | `tool-results-to-4b` | the agent is reading a tool result | 4B |
| 200 | `plan-tools-to-9b` | tools are available and this is not small talk | 9B |
| 100 | `easy-to-2b` | everything else | 2B |

And this is how a decision looks:

```yaml
- name: tool-results-to-4b
  priority: 250
  rules:
    operator: AND
    conditions:
      - type: conversation
        name: tool_loop
  modelRefs:
    - model: "Qwen/Qwen3.5-4B"
    - model: "Qwen/Qwen3.5-9B"
    - model: "Qwen/Qwen3.5-2B"
```

The next cell reads the file with Python and prints each decision with its models:
""")
code(r"""
import yaml
cfg = yaml.safe_load(open("configs/agent-routing.yaml"))
rec = cfg["recipes"][0]
for d in rec["decisions"]:
    models = [m["model"].split("-")[-1] for m in d["modelRefs"]]
    print(f"{d['priority']:4d}  {d['name']:20s} first choice {models[0]:3s}  may keep {models[1:]}")
""")

md(r"""
The router always sends to the **first** model. The others are models the decision **may keep** when a task is already running on them. Part 5 shows when that happens.

### Start it

`sr.cli(...)` runs the `vllm-sr` command from this folder. The options:

- `--platform cpu`: the decision model runs on the CPU, so the GPU stays with the three models.
- `--minimal --dashboard`: the router and the Dashboard, without the monitoring stack.
- `--replace-active-config`: always start from `agent-routing.yaml`, even if an earlier run left another policy loaded.
""")
code(r"""
t0 = time.time()
r = sr.cli("serve", "--config", "configs/agent-routing.yaml", "--platform", "cpu",
           "--minimal", "--dashboard", "--replace-active-config", timeout=2400)
sr.wait_router()
print(f"router up in {time.time() - t0:.0f} s")
""")

# ---------------------------------------------------------------- part 4
md(r"""
---
# Part 4: Meet the agent

**Goal:** run an agent task and see which model handled each step. **Time:** about 2 minutes.

`harness.py` is a small agent harness, about 160 lines, written for this workshop so you can see every step. It has four tools that only read this machine: GPU memory, the models being served, files in this folder, and a calculator.

Its loop is short. Send the conversation to the model. If the reply is a tool call, run the tool, add the result to the conversation, and send again. Stop when the reply is plain text.

The next cell prints that loop. Look for `model = "vllm-sr/auto"`: it is the only place the router appears.
""")
code(r"""
import inspect, harness
print(inspect.getsource(harness.run))
""")

md(r"""
Now give the agent a task. `workload.py`, loaded as `w`, has a helper `w.show_steps()` that prints one line per step: the decision, the model, and what the model did.
""")
code(r"""
import workload as w
res = harness.run("How much GPU memory is free right now?", verbose=False)
w.show_steps(res)
""")

md(r"""
The task took two steps:

- **Step 1** goes to the **9B** (`plan-tools-to-9b`). Tools are available and the user wants a lookup, so the strong model chooses the tool. Its reply is a `gpu_memory` tool call, not text.
- **Step 2** goes to the **4B** (`tool-results-to-4b`). The harness ran the tool and sent the result back, so `tool_loop` is now true. A cheaper model reads the number and writes the answer.

One task, one user message, two models.

### Look inside one step

The router adds `x-vsr-*` headers to every reply. Here are the headers of step 2. `x-vsr-trace` lists the signals that matched and how long routing took:
""")
code(r"""
step = res["steps"][1]
for k in ("x-vsr-selected-decision", "x-vsr-selected-model", "x-vsr-selected-recipe", "x-vsr-cost"):
    print(f"{k:26s} {step['headers'].get(k)}")
print()
for part in step["headers"]["x-vsr-trace"].split(", "):
    print("  ", part)
""")

md(r"""
Two lines to read:

- `ranking`: two decisions matched, `tool-results-to-4b` and `plan-tools-to-9b`. The higher priority won.
- `routing_latency_ms`: about **1 ms**. The user's message is the same as in step 1, so the router reused the decision model's answers. Only the first step of a task waits for the decision model, about 170 ms on the CPU.

A greeting needs no tools, so it should be a single step on the 2B:
""")
code(r"""
w.show_steps(harness.run("Hi! What can you help me with?", verbose=False))
""")

# ---------------------------------------------------------------- part 5
md(r"""
---
# Part 5: Per step or per task

**Goal:** keep one model for a whole task, without changing the policy. **Time:** under a minute.

Changing models in the middle of a task saves money, but the new model must read the whole conversation again, and two models may use tools slightly differently. Sometimes you want **one model for the whole task**.

The router can do both. Its **conversation protection** keeps a conversation on the model it started with. It only acts when the agent says which conversation a request belongs to, with two headers:

```
x-session-id: task-1234
x-conversation-id: task-1234
```

No headers: every step is routed on its own. With headers: the first model stays. Our harness sends them when you pass `mode="per-task"`.

![per step vs per task](docs/diagrams/03-per-step-vs-per-task.png)

The next cell runs the same task in both modes:
""")
code(r"""
for mode in ("per-step", "per-task"):
    w.show_steps(harness.run("How much GPU memory is free right now?", mode=mode, verbose=False), signals=False)
""")

md(r"""
In `per-task` mode, step 2 still matches `tool-results-to-4b`, but the model is the **9B**. The trace says `hold_current`: the router kept the model the task started with. Step 1 says `establish_baseline`: the first request of a new conversation.

This is why each decision lists extra models after its first choice. Protection can only keep a model that the matched decision lists.
""")

# ---------------------------------------------------------------- part 6
md(r"""
---
# Part 6: Tour the Dashboard

**Goal:** see everything you just ran in the router's web UI. **Time:** about 5 minutes.

Open **http://localhost:8700** in your browser. On a remote machine, forward the port first: `ssh -L 8700:localhost:8700 <host>`. The Dashboard asks for a login; the next cell creates one and prints it.
""")
code(r"""
sr.register_admin()
""")

md(r"""
Look at these pages, in this order:

1. **Requests** (under Observe): one row per request. Every agent step you ran is its own row, with its decision, model, latency and cost. Find the GPU-memory task from Part 4: two rows, two models.
2. The **Requests / Sessions** switch groups the rows of one task together. The `per-task` run from Part 5 shows the harness's own id, `task-...`. Also open the **Agent runs** tab.
3. **Decisions**: the four rules from `agent-routing.yaml`, with their priorities and models.
4. **Signals**: `has_tools` and `tool_loop` next to the decision-model questions `task` and `depth`, and the keyword rule.
5. **Topology**: request, signals, decisions and models as one picture.
6. **Backend models**: the three models and their prices.

Keep the Requests page open for the next part.
""")

# ---------------------------------------------------------------- part 7
md(r"""
---
# Part 7: A real agent, no code changes

**Goal:** route an agent we did not write. **Time:** about a minute.

`harness.py` is ours, so of course it works. But people use ready-made harnesses, and we cannot change their code. Does routing still work?

**Hermes Agent** is an open-source agent harness from Nous Research. It runs in a terminal, has its own tools (shell commands, files) and its own loop. We use it because it is free, runs locally, and works with any OpenAI-compatible server. The only change is its model settings, which point at the router:

```yaml
model:
  default: "vllm-sr/auto"
  provider: "custom"
  base_url: "http://localhost:8899/v1"
```

These settings are in `hermes-home/config.yaml`. The cell sets `HERMES_HOME` to that folder, so any Hermes setup of your own is untouched. It asks Hermes one question, prints its answer, and then prints what the router decided for each of Hermes's steps, read from the router's log.

> Hermes has to be installed beforehand (see the README). Without it, the cell prints a note, and you can read what happens below.
""")
code(r"""
import os, shutil, subprocess
if not shutil.which("hermes"):
    print("Hermes is not installed on this machine: skip this part.")
else:
    time.sleep(2)                  # keep the earlier cells' requests out of the window
    t0 = time.time()
    env = dict(os.environ, HERMES_HOME=os.path.abspath("hermes-home"))
    q = "How much free disk space does this machine have? Use a terminal command."
    out = subprocess.run(["hermes", "chat", "-q", q, "--oneshot", "-Q"], env=env,
                         capture_output=True, text=True, timeout=300).stdout
    print(out.strip().splitlines()[0])
    print(f"\n{time.time() - t0:.0f} s. What the router did with Hermes's steps:")
    for row in sr.router_decisions(t0):
        print(f"  {row['time']}  {row['decision']:20s} {row['model']}")
""")

md(r"""
Hermes shows the same pattern as our agent. The first step goes to the 9B, which decides to run a command such as `df -h`. The step that reads the command's output goes to the 4B. Hermes never knew; the router only saw requests with tools and tool results.

Other harnesses work the same way. `vllm-sr connect --help` lists the ones the command can set up for you: Claude Code, Codex and Pi.
""")

# ---------------------------------------------------------------- part 8
md(r"""
---
# Part 8: Your turn: fix a routing mistake

**Goal:** find why a simple task goes to the big model, and fix the policy. **Time:** about 10 minutes.

Ask the agent a simple question:
""")
code(r"""
w.show_steps(harness.run("Which language models does this machine serve?", verbose=False))
""")

md(r"""
It is one lookup with one tool, yet **both** steps can go to the 9B through `hard-to-9b`, the rule for hard reasoning. Why?

The next cell defines a small helper, `depth_scores`. It uses `vllm-sr route preview`, which asks the router what it **would** decide for a prompt, without running any model. It prints the decision and the decision model's score for each `depth` answer. We try our simple question and a real calculation:
""")
code(r"""
def depth_scores(prompt):
    d = json.loads(sr.cli("route", "preview", "--prompt", prompt, "--json").stdout)
    conf = d.get("signal_confidences") or {}
    scores = {k.split(":")[-1]: round(v, 2) for k, v in conf.items() if k.startswith("systemone:depth:")}
    print(f"{d['decision_result']['decision_name']:12s} depth {scores}   <- {prompt}")

depth_scores("Which language models does this machine serve?")
depth_scores("What is (17 * 23) + (144 / 12)? Use the calculator.")
""")

md(r"""
The decision model is unsure about the simple question: it picks `multi_step`, but only with about **0.60** confidence. The router uses the top answer even when it is a weak guess, so `hard-to-9b` fires.

**Your task:** in `configs/agent-routing.yaml`, make `depth` count only when the decision model is at least 70% sure. A signal accepts a `predicate` for that, like the `gte: 1` you saw on `has_tools`.

Then run the next cell. `sr.apply_config` checks the file and loads it into the running router, with no restart. It then repeats both previews: the simple question should leave `hard-to-9b`, and the calculation should stay.
""")
code(r"""
sr.apply_config("configs/agent-routing.yaml")
depth_scores("Which language models does this machine serve?")
depth_scores("What is (17 * 23) + (144 / 12)? Use the calculator.")
""")

md(r"""
<details><summary>Solution</summary>

Add a `predicate` under the `depth` question, at the same level as `question`:

```yaml
        - name: depth
          description: How much reasoning the request needs.
          question:
            type: choice
            ...
          predicate:
            gte: 0.7
```

`configs/exercise-solution.yaml` is the full file. To load it: `sr.apply_config("configs/exercise-solution.yaml")`.
</details>
""")

# ---------------------------------------------------------------- part 9
md(r"""
---
# Part 9: What does routing save?

**Goal:** compare cost and success with and without routing. **Time:** about 2 minutes.

`data/tasks.json` holds eight tasks: two pieces of small talk, five tool tasks and one calculation. Each task has a check, such as "the answer contains 403" or "the agent used the `gpu_memory` tool", so we know whether the agent really did the job.

The next cell loads the exercise solution, so everyone measures the same policy. Then `w.run_mode` runs all eight tasks in each of three modes:

- **all on 9B**: the agent asks for `Qwen/Qwen3.5-9B` by name. Naming a model skips routing.
- **per task**: routed, with session headers, so each task keeps its first model.
- **per step**: routed, each step on its own.

`w.print_table` then prints how many tasks passed, the number of steps, and the cost of each mode.
""")
code(r"""
sr.apply_config("configs/exercise-solution.yaml")
tasks = w.load_tasks()
t_start = time.time()
runs = {}
for mode in ("Qwen/Qwen3.5-9B", "per-task", "per-step"):
    runs[mode] = w.run_mode(tasks, mode)
    print(f"{mode}: done")
print()
w.print_table(runs)
""")

md(r"""
The costs are **notional**: local models bill nothing. The per-token prices in the config are made up, chosen so that the gap between model sizes looks realistic. The same numbers as a chart:
""")
code(r"""
import matplotlib.pyplot as plt
summary = w.summarize(runs)
labels = ["all on 9B", "per task", "per step"]
fig, ax = plt.subplots(figsize=(7, 3))
bars = ax.barh(labels[::-1], [s["cost_usd"] * 1e3 for s in summary][::-1], color=["#00A3BF", "#F26522", "#7f7f7f"])
for bar, s in zip(bars, summary[::-1]):
    ax.text(bar.get_width(), bar.get_y() + bar.get_height() / 2, f"  {s['passed']} passed, {s['vs_first']}", va="center")
ax.set_xlabel("notional cost for 8 tasks (USD x 1000)")
ax.set_title("Same tasks, three ways to pick the model")
for side in ("top", "right"):
    ax.spines[side].set_visible(False)
plt.tight_layout(); plt.show()
""")

md(r"""
### Reading the result

- **Per step is the cheapest.** Steps that only read a tool result run on the 4B, and small talk runs on the 2B.
- **Per task is in between.** Small talk still goes to the 2B, but a tool task stays on the 9B to the end.
- **Check the passed column, not only the cost.** A cheaper mode is only better if the tasks still succeed.
- **Count the steps too.** A small model that needs extra steps (retrying a tool, re-reading a file) can cost more than the big model finishing in two.

Which model handled how many steps in each mode:
""")
code(r"""
from collections import Counter
for mode, rows in runs.items():
    c = Counter(m for r in rows for m in r["models"].split("-"))
    print(f"{mode:16s} " + "  ".join(f"{k}: {c.get(k, 0)}" for k in ("2B", "4B", "9B")))
""")

# ---------------------------------------------------------------- wrap-up
md(r"""
---
# Summary

- An agent makes **one request per step**, so a router in front of it can pick a model **per step**. The agent only changes its model address.
- **Conversation signals** (`has_tools`, `tool_loop`) show where the agent is in its loop. **Decision-model signals** show what the user asked. Together they tell "choose a tool" apart from "read the result".
- Two headers switch between **per step** and **per task**.
- A real harness, Hermes, is routed the same way, with no code changes.
- Always measure **success and cost together**.

# Exercises

1. **Trust the 4B more.** Raise `tool-results-to-4b` to priority 350, above `hard-to-9b`, and rerun Part 9. The calculation tasks get cheaper. Do they still pass?
2. **Longer tasks.** Write a task that needs three tools in a row. Compare per step and per task: when does keeping one model pay off?
3. **A coding lane.** Add a `code` choice to the `task` question and a decision that sends code steps to the 9B.
4. **Another harness.** `vllm-sr connect pi --dry-run --config configs/agent-routing.yaml` prints the settings the command would write for the Pi coding agent. Look for `sendSessionAffinityHeaders: true`: Pi sends session headers, so it gets per-task routing.

### Clean up

Remove the `#` from these lines and run the cell to stop everything.
""")
code(r"""
# sr.cli("stop")      # router and Dashboard
# sr.stop_fleet()     # the three backends
""")

nb["cells"] = C
nb.metadata["kernelspec"] = {"name": "vllm-sr-agent-workshop", "display_name": "Python (vllm-sr agent workshop)",
                             "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
nbf.write(nb, "agent_routing_workshop.ipynb")
print("cells:", len(C))
