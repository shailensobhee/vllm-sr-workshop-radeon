# Agent routing workshop: build notes

## 2026-12-14 build on MI300X (gfx942), VRAM budget capped at 44.1 GiB

Stack: vllm-sr 0.5.0 (pip) + ghcr.io/vllm-project/semantic-router/vllm-sr:v0.5.0, `--platform cpu --minimal --dashboard`.
Backends: vllm/vllm-openai-rocm:v0.29.0, `--language-model-only --max-model-len 32768 --max-num-seqs 16
--max-num-batched-tokens 4096 --enable-prefix-caching --enable-auto-tool-choice --tool-call-parser qwen3_coder
--reasoning-parser qwen3`.
NOT proven: gfx1100 (W7900); vLLM v0.35.0 (the event image).

## Findings

1. **The decision model reads the latest user message.** Preview of a tool-loop request (system, user, assistant
   tool call, tool result) gave the same `task` and `depth` answers as the user message alone. Step-to-step
   differences must come from conversation signals.
2. **Conversation signals that work for agents** (source types copied from the bundled mom-v1 config,
   /app/cli/model_assets/v0.5/mom-v1/config.yaml in the router image): `active_tool_loop` (exists),
   `tool_definition` (count), `tool_choice_required`, `tool_choice_none`, `message` with a role,
   `flow_tool_state`. `route preview` takes `--messages` but no tools, so `has_tools` only shows on live requests.
3. **Per task = conversation protection.** `global.router.learning.protection: {enabled: true, scope: conversation}`
   plus `x-session-id` / `x-conversation-id` headers. Trace actions seen: `suppress_sampling` (no identity),
   `establish_baseline` (first request), `hold_current` (tool cycle running), `allow_switch` with
   `previous_model_not_in_candidates` when the matched decision did not list the earlier model. Fix: every
   decision lists its first choice and then the models it may keep; `static` picks the first.
4. **VRAM on vLLM 0.29.0.** 9B at 21.1 GiB: KV cache -1.39 GiB (default max_num_batched_tokens 16384), -0.77 GiB
   with 4096. Final split 7.6 / 13.0 / 23.5 GiB: KV 0.92 / 1.37 / 1.62 GiB = 71,893 / 39,891 / 47,489 tokens,
   so each backend holds at least one 32K conversation. rocm-smi total with all three up: 43.3 GB.
5. **Depth threshold (Part 8).** "Which language models does this machine serve?" scored depth multi_step 0.60
   and went 9B-9B via hard-to-9b. With `predicate: {gte: 0.7}` on depth it goes plan-tools (9B) then
   tool-results (4B). Calculation prompts score 0.75 to 0.94 and stay on hard-to-9b.
6. **`list_models` tool.** The router's /v1/models lists only `vllm-sr/auto`; the tool asks each backend in the
   config instead.
7. **Hermes Agent v0.23.3** through the router with `HERMES_HOME=./hermes-home`: needs `context_length: 65536`
   in its config (MINIMUM_CONTEXT_LENGTH = 64000 in agent/model_metadata.py). With toolsets terminal + file,
   about 3,800 prompt tokens per step. "How much free disk space..." = plan-tools-to-9b (ran df -h), then
   tool-results-to-4b, 7 s. First run in a new HERMES_HOME prepares an isolated runtime (about 500 MB,
   needs network); it also starts a gateway process with `--idle-exit`.
8. **`vllm-sr connect pi --dry-run`** writes `~/.pi/agent/models.json` with `sendSessionAffinityHeaders: true`
   (Pi gets per-task routing by default) and `contextWindow: 32768` from `context_window_size`.
9. **Disk.** `vllm-sr serve` downloads vela3-fast into `configs/models/` (5.7 GB) on first start.

10. **Routing time per step.** First step of a task: median 167 ms (n=24, decision model on the CPU). Later
    steps: median 1.3 ms (n=31): same user message, so the decision-model answers are reused. One
    decision-model call per task, not per step. (scripts/measure_routing_time.py)

## Reference run (fourth clean execution, after the read_file fix; Part 8 solution applied for Part 9)

Fleet 477 s, serve 16 s, 40.3 GiB VRAM in use. 8 tasks: all-9B 8/8, per-task 8/8 (-7%), per-step 8/8 (-33%;
16 calls: 2B 2, 4B 6, 9B 8). Routing time: first step 158 ms, later steps 1.2 ms. Notional prices.
Across four clean executions: per-step -32% / -36% / -35% / -33%, per-task -8% / -10% / -8% / -7%, 8/8 each time.
The sizing task varies between 9B-4B-4B and 9B-4B-4B-4B (the 4B decides how many calculator calls it needs).

11. **`vllm-sr serve` reuses the last active config.** The second clean run started with the exercise solution
    still active (applied in Part 9 of the run before), so Part 8's mistake did not reproduce. The notebook now
    starts the router with `--replace-active-config`. Verified on the third run.

12. **Sessions without headers.** With no session header the router derives a session id from the start of the
    conversation (`cc-start-<hash>`), so all steps of a per-step task share one session in the replay and the
    Dashboard. Protection still reports `missing_identity`: only the explicit x-session-id / x-conversation-id
    turns it on. Per-task runs carry the harness's id (`task-<hex>`).

## Unseen tasks (data/tasks_holdout.json, written after the policy and threshold were fixed)

12 new tasks, same tools, final policy (exercise-solution.yaml). scripts/holdout.py.
- First run: all-9B 11/12, per-task 11/12 (-4%), per-step 10/12 (+6%, 27 calls instead of 22). Two failures
  came from read_file cutting files at 4000 characters: the answers were past the cut in agent-routing.yaml
  and README.md, and the 4B kept re-reading until the 6-step limit. That made per-step MORE expensive.
  Harness bug, fixed: read_file now returns 12000 characters (every workshop file is under 11 KB).
- After the fix: all-9B 11/12 (the 9B computed 50,000 tokens x $0.05/1M as $2.50 without the calculator),
  per-task 12/12 (-3%), per-step 11/12 (-42%). The per-step miss: the 4B counted 9 tasks in data/tasks.json
  instead of 8, in both runs. A consistent 4B weakness, worth showing rather than hiding.
- Repeated three more times after the fix (four runs in all): all-9B 12/12 three times and 11/12 once; per-task
  12/12 every time (-3%); per-step 11/12 three times and 12/12 once (-42% every time). The per-step miss is
  always the 4B miscounting data/tasks.json (says 9, the file has 8).
- Lesson for the talk: a cheaper model that needs more steps can cost more than the big one. Count calls, not
  only the price per token.

## Presenter notes: expected exercise outcomes

- **Exercise 1** (tool-results-to-4b at priority 350, on top of the Part 8 solution), per step, 8 tasks: 8/8 still
  pass, 16 calls instead of 15, notional cost -19% against the solution policy. price and math move their second
  step from the 9B to the 4B and stay correct. Watch "thanks": the 2B made an unneeded tool call, so the task
  became 2B-4B. A good moment to talk about small models over-using tools.

## First comparison (before the Part 8 fix, before the list_models fix)

8 tasks: all-9B 7/8, per-task 7/8 (-10%), per-step 7/8 (-23%). The failure in every mode was the
models task (tool returned only vllm-sr/auto). Fixed in harness.py.

## Open

- Real W7900 run; vLLM v0.35.0; offline image for Radeon Cloud in China (models, both images, configs/models/,
  Hermes runtime).
- Deck not rendered here (no LibreOffice on this host); check the layout in PowerPoint.
- Speaker names, Wi-Fi.
