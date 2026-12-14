# vLLM-SR workshop on Radeon (W7900 48 GB): build notes

## 2026-12-13 simulation on MI300X (gfx942), VRAM budget capped at 48 GB
Cap method: --gpu-memory-utilization fractions of the 191.69 GiB device summing to 0.23 (about 44 GiB).
Measured total VRAM used with all 3 backends up: 47,854,252,032 B (rocm-smi), 44.57 GiB (sysfs).
NOT proven: gfx1100 (W7900) compatibility of vllm/vllm-openai-rocm:v0.35.0. Rerun on real W7900 before the event.

Stack: vllm-sr 0.5.0 (pip) + ghcr.io/vllm-project/semantic-router/vllm-sr:v0.5.0, --platform cpu --minimal --dashboard
Backends: vllm/vllm-openai-rocm:v0.35.0, --language-model-only --max-model-len 8192 --max-num-seqs 32
  qwen35-2b  :8001 frac 0.05   qwen35-4b :8002 frac 0.07   qwen35-9b :8003 frac 0.11
Decision model: vela3-fast (v0.5 default) on CPU, routing_latency_ms about 157-171.

## Gotchas found
1. gemma-4-E4B-it failed in a 0.08 then 0.10 slice next to the 9B ("Available KV cache memory: -2.75 GiB"). Swapped to Qwen3.5-4B (one family, one reasoning parser).
2. Default decision model vela3-fast answers only choice/noun/span systemone questions. A `type: score` question is refused at serve time (question_type_unsupported). Use choice questions.
3. Host port 3000 was taken (Grafana bind failed) -> use `--minimal --dashboard`.
4. Dashboard first run = 3-step admin setup (name, email, password). Put it in the notebook.
5. ~/.cache/huggingface is root-owned on this host -> dedicated HF_HOME=./hf-cache, mounted read-only into backends.

## Cost use case (30-prompt helpdesk + engineering mix, notional prices)
Routing: 2B 12 (40%), 4B 7 (23%), 9B 11 (37%).
`vllm-sr usage` (36 requests incl. 6 smoke tests): spend 0.004417 USD, net savings 0.003225 USD vs all-9B = 42.2% less.
Misroutes worth discussing on a slide: "What does HTTP status 404 mean?" -> 9B; "Summarize in two sentences..." -> 9B; "Plan a 30-minute agenda" -> 9B.

## 2026-12-13 small-tier A/B: Qwen3.5-0.8B vs Qwen3.5-2B (the 12 prompts the router sent to the 2B)
Only smaller current option found: Qwen/Qwen3.5-0.8B (1.75 GB, 2026-02-28). Qwen3.5-0.6B/1B, gemma-4-1b, Qwen3.8/Qwen4-0.8B do not exist on HF; gemma-4-E2B is 10.25 GB (bigger than the 2B).
0.8B in the same 0.05 slice: weights 1.43 GiB (2B: 3.56), KV 336,896 tok (2B: 226,645). Total VRAM still 47.86 GB (slices fixed).
Mean latency direct, thinking off: 0.8B 0.268 s vs 2B 0.288 s (n=12).
Factual errors 0.8B: Paris = "Europe/London"; "366 days in a non-leap year"; Win10 lock = "Win+P". 2B: PowerPoint ext = "xxppt". 0.8B: 3/12 wrong, 2B: 1/12.
Raw answers: data/ab_08b.json, data/ab_2b.json. Fleet restored to 2B/4B/9B.
DECISION 2026-12-13 (Shailen, option 1): keep Qwen3.5-2B / 4B / 9B. 0.8B rejected (3/12 factual errors vs 1/12).

## 2026-12-14 build complete (repo shailensobhee/vllm-sr-workshop-radeon, private, main 0bc10f9)
- Clean-state notebook run (no backends, no router state): exit 0. Fleet 442 s, serve 13 s, 30/30 requests, split 2B 40% / 4B 23% / 9B 37%, $0.003696 vs $0.006345 = 41.8% saved (notional), 5 over-routes.
- Routing overhead 176 ms median (20 distinct prompts, max_tokens=1, routed vs direct 2B). Same-prompt repeats measured -2 ms: do not use.
- Bonus guardrail notebook (keyword + fast_response, priority 1000) executed: 2 blocked with model None, legit + greeting routed normally, config restored.
- Deck 24 slides, PDF embeds Klavika Regular/Bold only, two vision passes clean.
- Open: real W7900 run (homedev offline), speaker names, Wi-Fi slide values.
