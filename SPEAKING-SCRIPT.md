# vLLM Semantic Router on Radeon: intro speaking script (max 10 min)

Deck: `docs/vLLM-Semantic-Router-Workshop-Radeon-2026-12-14.pdf` (24 slides). Slide numbers are in [brackets].
Every number below comes from the reference run in the README (MI300X capped to a 48 GB budget).
Re-check timings on a real W7900 before the event.

---

## 0:00 to 1:00 | Welcome and the hook [1, 2]

Good morning everyone, and welcome. I'm [name] from AMD.

Here's the question for the next hour. When you put a language model behind an API, every request
pays the same, whether it's "good morning" or "find the bug in this function". Today you'll put
three models on one Radeon GPU, a small one, a medium one and a large one, and put a router in front
of them that reads each request and sends it to the cheapest model that can answer it well.

By the end you'll have run the router, changed its policy live, and measured what it saved.

## 1:00 to 1:45 | Logistics [3, 4, 5]

Wi-Fi is on the screen. Then please run `rocm-smi` now and raise a hand if you don't see your GPU.
The models are already downloaded on your machine, so nothing big comes over the Wi-Fi.

The agenda: about fifteen minutes of concepts, then the rest of the hour hands-on.

## 1:45 to 3:00 | Why route at all [6, 7]

On the left is the setup most teams start with: one strong model, one endpoint. It works, and it
overpays. A greeting costs the same as a debugging session.

On the right, a router looks at each request first. Easy work goes to a small model, hard work still
goes to the large one. In the workload we'll run later, 40 percent of the requests landed on the
smallest model. That's the money a single-model setup spends on work that doesn't need it.

## 3:00 to 4:30 | What vLLM Semantic Router is [8, 9]

vLLM Semantic Router is part of the vLLM project, Apache 2.0. Your application keeps the OpenAI
API; the only change is the model name, `vllm-sr/auto`.

Read the flow left to right. A request comes in. A small decision model, running on the CPU,
answers two questions about it in one pass: what kind of task is this, and how much reasoning does
it need. Those answers are called **signals**. Then **decisions**, rules over those signals, are
checked from the highest priority down, and the first match names a model.

What does that cost? On our reference run, about 176 milliseconds per request. Keep that number;
it comes back.

## 4:30 to 6:00 | Signals and decisions [10, 11]

Two kinds of signals today. The model-answered ones are questions written in plain English with a
fixed set of answers, and every answer gets a confidence score. The keyword ones are plain regular
expressions: free and fully predictable, which makes them the right tool when you know a pattern
the model gets wrong. You'll write one.

Three decisions. Code, maths or anything deep goes to the 9B at priority 300. Writing and analysis
to the 4B at 200. Everything else falls through to the 2B at 100. In this version, the higher
number wins. That catches people out, so I'll say it twice: higher number wins.

## 6:00 to 7:30 | Three models on one 48 GB card [12, 13]

Our fleet is Qwen3.5 at 2, 4 and 9 billion parameters, each in its own vLLM container with a fixed
slice of memory: 44.1 GiB of the card's 44.7.

One honest note: Qwen3.5 came out in February, older than we'd normally pick. No newer family has a
2, 4 and 9 billion ladder that fits one 48 GB card today.

And why not go even smaller than 2B? We tested the 0.8B on the prompts the router sends to the small
tier. It got 3 of 12 wrong; the 2B got one wrong. It was 20 milliseconds faster, next to 176
milliseconds of routing. Pick the smallest model that is still right, not the smallest model.

## 7:30 to 9:15 | What you'll do [14, 15, 16]

Now you drive. Open the notebook.

You start five containers: three vLLM servers on the GPU, the router, which serves the API on port
8899, and the Dashboard on 8700. The slow part is first: the three model servers take about seven
minutes the first time. Start that cell, and while it runs we'll talk through what comes next.

Then you'll send your first routed requests and read the headers that say which decision fired and
which model answered. You'll tour the Dashboard. You'll ask the router to explain itself with route
preview, and find a question it sends to the big model for no good reason. Your job is to fix that,
with one regex and one rule, applied to the running router with no restart. And at the end you
replay thirty prompts and compare the cost against sending everything to the 9B.

## 9:15 to 10:00 | The payoff and go [21]

On our run that comparison came out at 41.8 percent cheaper. The prices are notional, numbers we
set in the config to keep the ratio between model sizes realistic, so the exact figure is about this
workload and these prices. The point is that you can measure it, per request, for your own traffic.

Let's start. Run the first cell.
