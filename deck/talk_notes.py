"""Speaker notes for the workshop section, paced for a 12-minute opening talk.

TALK slides (1-15) carry a [m:ss to m:ss] timing cue and are written at about 140 words
per minute. HANDS-ON slides (16-24, incl. the Mixture of Models parts 7-9) are shown while attendees run the notebook, so their
notes say when to put them up. Numbers come from data/measured.json (M).
"""

TALK_BUDGET_MIN = 12


def talk_notes(M):
    import json, os
    M_MOM = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "mom", "measured_mom.json")))
    return {
        1: f"""[0:00 to 0:45] TALK
Good morning, and welcome. Here is the question for the next ninety minutes. When you put a language model behind an API, every request pays the same, whether it is "good morning" or "find the bug in this function".
Today you will put three models on one Radeon PRO W7900, a small one, a medium one and a large one, and put a router in front of them that reads each request and sends it to the cheapest model that can answer it well.
By the end you will have run the router yourself, changed its policy live, and measured what it saved.""",

        2: """[0:45 to 1:30] TALK
[Fill in speaker names and roles before the event.]
Introduce yourselves in one or two sentences each: who you are and why you care about routing.
The QR code opens the vLLM Semantic Router documentation. Everything we show today is in there, so you can take it home.""",

        3: """[1:30 to 2:00] TALK
[Fill in the event Wi-Fi.]
Please get online now. The notebook talks to services on your own GPU machine, but you need the network to open it.""",

        4: """[2:00 to 2:45] TALK
Four things to have ready. First, the GPU, with the ROCm driver loaded. Second, Docker, because every model and the router run in containers. Third, the three Qwen3.5 models, already downloaded on your machine, because pulling 29 gigabytes over event Wi-Fi is not something we want to watch. Fourth, the notebook and the helper file next to it.
Please run rocm-smi in a terminal right now. You should see one GPU and 48 gigabytes. If you do not, raise a hand and one of us will come to you while I keep going.""",

        5: """[2:45 to 3:15] TALK
Eight blocks. The first three are concepts, and they take about twelve minutes, including what you are listening to now. The rest is hands-on, on your GPU: first one model per request, then a Mixture of Models where the models work together, and finally a challenge where you design your own routing policy.
You will start the slow part, the three model servers, before we finish the concepts, so nobody waits.""",

        6: """[3:15 to 3:25] TALK
Quick grounding before we touch the GPU.""",

        7: f"""[3:25 to 4:55] TALK
Look at the left side. This is the setup most teams start with: one strong model behind one endpoint. It is simple and it works. It also overpays. A greeting pays the same as a debugging session, because there is only one price.
Now the right side. A router sits in front of several models. It looks at each request first, and sends easy work to a small model and hard work to a large one. Your application does not change; it still calls one endpoint.
Why does this matter? Because most real traffic is easy. In the thirty-prompt workload you will run later, {M['split_small_pct']} percent of the requests were simple enough for the 2B model. Sending those to the 9B is money spent on nothing.
And it is not only money. A smaller model answers faster and leaves room on the GPU for the requests that need the large model.""",

        8: """[4:55 to 6:10] TALK
vLLM Semantic Router is that router. It is part of the vLLM project, Apache 2.0 licensed, and today we use version 0.5.0, the current stable release.
Four ideas. One: it speaks the OpenAI API, and the model name is vllm-sr/auto. Any client that can talk to OpenAI can talk to it, with no code changes. Two: the routing policy is configuration, a YAML file that is validated against a schema and can be applied to a running router without a restart. Three: a small decision model answers questions about each request, and in this workshop it runs on the CPU. Four: every request is priced, so you can see what routing saves, per request and in total, in a Dashboard.""",

        9: f"""[6:10 to 7:30] TALK
Read this slide left to right, because that is the order things happen.
A request arrives, addressed to vllm-sr/auto. The decision model reads it and answers two questions in a single forward pass on the CPU. What kind of task is this? And how much reasoning does it need? Those answers are called signals.
Then come decisions. A decision is a rule over signals, for example "if the task is code, or the reasoning is deep". Decisions are checked from the highest priority down, and the first one that matches names the model.
What does all this cost in time? On our reference run, routing added about {M['route_ms']} milliseconds per request.""",

        10: """[7:30 to 8:30] TALK
Two kinds of signals in this workshop.
The first kind is answered by the model. You write a question in plain English with a fixed list of answers, like "what kind of work does this request ask for: chat, facts, writing, code, maths or analysis". The decision model scores every answer, so you get a confidence, not just a label, and both questions share one pass.
The second kind is a keyword signal: a regular expression. It costs nothing, it never surprises you, and it is the right tool when you already know a pattern the model gets wrong. You will write one yourself in about twenty minutes.
[Presenter: vela3-fast, the default decision model, answers choice questions. A score question stops the router at startup.]""",

        11: """[8:30 to 9:20] TALK
Here are our three decisions. Code, maths, or anything that needs several steps of reasoning goes to the 9B, at priority 300. Writing and analysis go to the 4B, at 200. Everything else falls through to the 2B, at 100: the catch-all.
One thing catches people out, so I will say it twice: in this version the higher number wins. The higher number wins.
And the catch-all is safe: a rule with no conditions always ranks after every real match, whatever its number. We checked that on the live router.""",

        12: f"""[9:20 to 10:20] TALK
How do three models share one 48 gigabyte card? Each runs in its own vLLM server with a fixed slice of memory: 9.6, 13.4 and 21.1 gibibytes, 44.1 of the 44.7 the card offers.
The weights are only part of that: {M['w_2b']}, {M['w_4b']} and {M['w_9b']} gibibytes. The rest is KV cache, the memory each model needs to hold conversations in flight.
The decision model runs on the CPU, so the whole GPU goes to the three models.
[Disclosure if asked: Qwen3.5 came out in February 2026, older than our usual three-month rule. No newer family has a 2B, 4B and 9B ladder that fits one 48 GB card today. Gemma 4 E4B did not fit its slice.]""",

        13: """[10:20 to 10:30] TALK
That is the theory. Now you drive. Open the notebook.""",

        14: """[10:30 to 11:10] TALK
Here is what you are about to start, all on your own machine. Three vLLM servers on the GPU, one per model. The router, which serves the OpenAI API on port 8899 and runs the decision model on the CPU. And the Dashboard on 8700, which shows and edits the router's configuration.
Your notebook only ever talks to the router, with model vllm-sr/auto.""",

        15: f"""[11:10 to 11:50] TALK, then hands-on starts
Nine parts. The slow one is first: the three model servers take about {M['fleet_min']} minutes the first time while they compile and warm up. So run Part 1 and Part 2 now, and read the next cells while they start. The router itself starts in under a minute.
[END OF TALK. Leave this slide up until most of the room has Part 2 running, then switch to the hands-on slides as the room reaches each part.]""",

        16: """[HANDS-ON: show when the room reaches Part 3]
The left box is real output from the notebook. A greeting lands on the 2B, a polite rewrite on the 4B, code and maths on the 9B.
Send the header x-vsr-debug true and the router adds these headers to every response. Your app can log them; that is how you audit routing in production.""",

        17: """[HANDS-ON: show when the room reaches Part 4]
Open the Dashboard. Walk through Decisions first: the screenshot is that page, with the three rules, their priorities and how many requests each one has handled. Then Signals, then Topology, which draws the whole policy as a graph. Requests lists every call with its decision, model and cost.""",

        18: """[HANDS-ON: show when the room reaches Part 5]
This is the most useful command in the toolkit. Route preview shows every signal score and the winning decision without calling a model.
"What does HTTP status 404 mean" is a lookup. The task signal knows that. But the depth signal leans deep, so the hard rule fires and a one-line answer goes to the 9B. That is your exercise.""",

        19: """[HANDS-ON: Part 5 exercise, give the room 5 to 8 minutes]
They edit one cell: a regex keyword signal and a decision at priority 400, so it is checked before the hard rule.
The cell validates the config and applies it to the running router. Then route preview proves the fix and proves nothing else moved.
[Solution: configs/exercise-solution.yaml. The notebook restores the workshop config afterwards so everyone measures the same policy in Part 6.]""",

        20: f"""[HANDS-ON: show when the room reaches Part 6]
The router records, for every request, what it spent and what the same tokens would have cost on the baseline model. Over 30 prompts it spent {M['actual_usd']:.4f} dollars against {M['baseline_usd']:.4f}: {M['saved_pct']} percent less. These are notional prices we put in the config, chosen to keep the ratio between model sizes realistic.
Look at the over-routes too. Each one is money left on the table and a rule you could add, exactly like the one you wrote.""",

        21: """[HANDS-ON: show when the room reaches Part 7, about 2 minutes]
So far the router picked one model per request. Now the models work together. Same API, same config file: each mode is a recipe behind its own model name.
Select is what you already ran. Cascade tries the 2B first and climbs to the 4B and the 9B when the answer is not confident. Fusion asks the 2B and the 4B in parallel and lets the 9B judge and write the final answer. Workflow gives the models roles: the 4B drafts, the 9B reviews and finalizes.
Be honest about one thing: Fusion and Workflow are marked experimental in v0.5.0.""",

        22: """[HANDS-ON: Part 7, while the room loads configs/mom-modes.yaml]
Three new recipes. The cascade accepts an answer when the model's average token probability clears a threshold. Fusion names a panel and a judge. Workflow names roles.
The red line is a trap we hit building this: with min_successful_responses set to 1, Fusion cancels the slower panel model the moment one answers, so the panel silently becomes one model. Look at the fusion trace in the response body to check.""",

        23: f"""[HANDS-ON: show when the room reaches Part 8, the run takes about 3 to 5 minutes]
Twenty-four questions with known answers, scored for every mode and for the two baselines: always the 2B and always the 9B.
On our reference run the 2B alone got {M_MOM['rows']['always 2B']['acc_pct']} percent and the 9B {M_MOM['rows']['always 9B']['acc_pct']} percent. Select got {M_MOM['rows']['Select']['acc_pct']} percent. Fusion and Workflow cost several times more per request because every request makes about three model calls.
The cascade is the teaching point: token confidence is how sure the model is, not whether it is right. A confident wrong answer from the 2B is never escalated.""",

        24: """[HANDS-ON: Part 9 challenge, give the room 20 minutes]
Their goal: beat Select on cost without losing accuracy, or beat the 9B on accuracy for less. Four starting ideas on the slide. Every change is config, applied live, and the challenge cell puts their row in the same table as the baselines.
[Walk the room. The most common win is mixing modes: Fusion only for deep prompts, Select for the rest.]""",

        25: """[SUPPORT: leave up when people are stuck]
Every row here is something we hit while building this workshop. If a cell fails, check this slide first.""",

        26: """[WRAP-UP, about 1 minute]
Where to go next. The docs site has recipes for guardrails, semantic caching and multi-model plans that we did not cover today. People who finish early can open bonus_guardrail.ipynb.""",

        27: """[WRAP-UP]
Thank you. Questions.""",
    }
