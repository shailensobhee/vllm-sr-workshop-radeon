# Route every prompt to the right model: vLLM Semantic Router on AMD Radeon

A hands-on workshop. Each attendee runs three language models side by side on one
**AMD Radeon PRO W7900 (48 GB)**, puts the **vLLM Semantic Router** (`vllm-sr`) in front of them,
tours the routing **signals** and **decisions** in its Dashboard, fixes a routing mistake live,
and measures what routing saves against sending everything to the biggest model.

| | Version |
|---|---|
| vLLM Semantic Router | `vllm-sr==0.5.0` (router image `ghcr.io/vllm-project/semantic-router/vllm-sr:v0.5.0`) |
| vLLM | `vllm/vllm-openai-rocm:v0.35.0` |
| Models | `Qwen/Qwen3.5-2B`, `Qwen/Qwen3.5-4B`, `Qwen/Qwen3.5-9B` (Apache-2.0) |
| Decision model | `vela3-fast` (the v0.5.0 default), on the **CPU** |

## Files

| File | Contents |
|---|---|
| `vllm_sr_workshop.ipynb` | The main notebook: GPU check, three backends, router + Dashboard, route preview, the "your turn" fix, the cost run |
| `sr_utils.py` | The plumbing the notebook imports: Docker, health checks, HTTP calls, `vllm-sr` CLI wrappers |
| `bonus_guardrail.ipynb` | Bonus (about 10 minutes): a keyword guardrail with `fast_response` that refuses before any model runs |
| `configs/workshop.yaml` | The routing policy (3 decisions, 2 decision-model signals, 1 regex signal, notional prices) |
| `configs/exercise-solution.yaml` | Solution to the "your turn" exercise |
| `configs/bonus-guardrail.yaml` | Config used by the bonus notebook |
| `data/workload.json` | The 30-prompt workload with the tier a human would pick for each |
| `docs/vLLM_SR_masterclass.pptx`, `.pdf` | The deck, 40 slides in two PowerPoint sections: **Workshop presentation** (slides 1 to 24, a 12 to 13 minute opening talk plus hands-on support slides) and **vLLM Semantic Router in depth** (slides 25 to 40, a longer talk; each slide also works on its own as a support slide) |
| `docs/` | Also: executed copies of both notebooks, diagrams, Dashboard screenshots |
| `SPEAKING-SCRIPT.md` | The opening talk, slide by slide with timings. Generated from the deck's speaker notes |
| `build_notebook.py`, `build_bonus_notebook.py`, `deck/build_deck.py`, `docs/diagrams/build_diagrams.py` | The notebooks, deck and diagrams are generated; edit these, not the outputs |

## Reference run (measured)

Every number here comes from a clean, top-to-bottom execution of the notebook
(`docs/vllm_sr_workshop-executed-mi300x-48gb.ipynb`) with no backends, no router state and models already in the cache.

| Step | Measured |
|---|---|
| Three vLLM backends up (first start, cold compile) | 442 s (about 7 min) |
| `vllm-sr serve` (images and decision model already present) | 13 s |
| Routing overhead per request (median of 20, `max_tokens=1`, routed vs direct to the 2B) | 176 ms |
| Model weights in VRAM | 2B 3.56 GiB, 4B 7.92 GiB, 9B 16.71 GiB |
| VRAM budget for the three backends | 9.6 + 13.4 + 21.1 = 44.1 GiB of 44.7 GiB (48 GB) |
| 30-prompt workload split | 2B 40%, 4B 23%, 9B 37% |
| Cost, routed vs all-on-9B (**notional prices**) | $0.003696 vs $0.006345, **41.8% saved** |
| Over-routes (sent to a bigger tier than a human would pick) | 5 of 30 |

**Prices are notional.** Local models bill nothing. The per-1M-token prices in `configs/workshop.yaml`
are illustrative numbers chosen so that cost differences between model sizes are realistic; they are
not quotes for any service. The savings percentage depends on them and on the workload.

### How this was validated, and what was not

- The reference run was done on an **AMD Instinct MI300X capped to a 48 GB budget**: each backend gets
  `--gpu-memory-utilization` = its GiB budget divided by the card's total, so the three together use
  exactly the W7900's share. `sr_utils.py` computes this from the card it finds, so the same notebook
  runs unchanged on a W7900.
- **Not yet verified on a physical Radeon PRO W7900 (gfx1100).** Timings on the W7900 will differ,
  and `vllm/vllm-openai-rocm:v0.35.0` support for gfx1100 has to be confirmed before the event.
- Qwen3.5 was released in February 2026. We picked it because no newer family has a 2B / 4B / 9B ladder
  that fits one 48 GB card; `google/gemma-4-E4B-it` was tried and left negative KV cache memory in its budget.
- The 2B is the small tier because the 0.8B answered 3 of 12 small-tier prompts wrongly (2B: 1 of 12),
  and saved only about 20 ms (0.268 s vs 0.288 s mean) next to the router's 176 ms.

## Run it

Prerequisites: ROCm with `/dev/kfd` and `/dev/dri`, Docker, Python 3.12, about 40 GB free disk.

```bash
git clone https://github.com/shailensobhee/vllm-sr-workshop-radeon.git
cd vllm-sr-workshop-radeon
python3.12 -m venv .venv-sr && . .venv-sr/bin/activate
pip install jupyterlab ipykernel requests pyyaml matplotlib huggingface_hub
python -m ipykernel install --user --name vllm-sr-workshop --display-name "Python (vllm-sr workshop)"

# Pre-load the models (about 29 GB). Do this before the event, not over event Wi-Fi.
export HF_HOME=$PWD/hf-cache
for m in Qwen/Qwen3.5-2B Qwen/Qwen3.5-4B Qwen/Qwen3.5-9B; do hf download $m; done
docker pull vllm/vllm-openai-rocm:v0.35.0
docker pull ghcr.io/vllm-project/semantic-router/vllm-sr:v0.5.0

jupyter lab vllm_sr_workshop.ipynb
```

The notebook installs `vllm-sr==0.5.0` itself (Part 3). Ports used: 8001-8003 (backends),
8899 (router, OpenAI API), 8700 (Dashboard), 8080 (router management). The router starts with
`--minimal --dashboard`, so it does not need port 3000.

To regenerate everything:

```bash
.venv-build/bin/python build_notebook.py
.venv-build/bin/python build_bonus_notebook.py
.venv-build/bin/python docs/diagrams/build_diagrams.py
(cd deck && ./make_template.sh)                        # AMD .potx -> amd_native.pptx (only if the template changes)
(cd deck && ../.venv-build/bin/python build_deck.py)   # reads data/measured.json -> deck/vLLM_SR_masterclass.pptx
(cd deck && ../.venv-build/bin/python build_script.py) # speaker notes -> SPEAKING-SCRIPT.md
soffice --headless --convert-to pdf --outdir docs deck/vLLM_SR_masterclass.pptx
./scripts/execute_notebook.sh                           # clean run -> docs/vllm_sr_workshop-executed-mi300x-48gb.ipynb
```

`.venv-build` needs `python-pptx pillow qrcode nbformat playwright`. The deck uses the AMD Klavika fonts;
the PDF in `docs/` embeds them, so present from the PDF on machines that do not have Klavika.
The `.pptx` is checked with the Open XML SDK validator (0 schema errors); talk timings live in `deck/talk_notes.py`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| vLLM exits with negative KV cache memory | The VRAM budget is too small for the model; raise it in `sr_utils.FLEET` or pick a smaller model |
| Router fails to bind port 3000 | Start with `--minimal --dashboard` (the notebook does) |
| `question_type_unsupported ... score` at router start | `vela3-fast` answers choice questions only; use `type: choice` |
| Everything goes to one model | Run `vllm-sr route preview --prompt "..."` to see every signal and the winner. Higher `priority` wins among real rules; a catch-all (empty `AND`) always ranks last |
| Dashboard asks for setup | Run the notebook's Part 4 cell; it registers the admin account |
| Router slow to start the first time | It pulls its images and the decision model; later starts take about 15 s |
