"""Section 2: vLLM Semantic Router deep dive (also usable as support slides).

Executed inside build_deck.py's namespace (uses its helpers and colours).
Every fact here comes from the vllm-project/semantic-router docs at tag v0.5.0
(commit c7973f0, 2026-12-03), from `vllm-sr config schema` on the 0.5.0 CLI, or
from a measurement on the workshop stack. Sources are listed on the last slide.
"""

DD = []          # slides of this section, in order (for the section list)


def dd(layout="Title Only"):
    s = new(layout)
    DD.append(s)
    return s


def code(s, x, y, w, h, label, lines, size=12):
    terminal(s, x, y, w, h, label, lines, size=size)


def table(s, y0, cols, rows, row_h=0.56, head_size=12, size=12.5, accents=(ORANGE, CYAN, RED)):
    for h, x, _w in cols:
        txt(s, x + 0.26, y0, _w, 0.3, [[(h, {"bold": True, "color": GREY})]], size=head_size)
    for i, r in enumerate(rows):
        y = y0 + 0.40 + i * (row_h + 0.10)
        rect(s, 0.64, y, 12.05, row_h, CARD, EDGE)
        rect(s, 0.64, y, 0.07, row_h, accents[i % len(accents)])
        for j, ((_h, x, w), v) in enumerate(zip(cols, r)):
            run = [(v, {"bold": True, "color": WHITE})] if j == 0 else [(v, {})]
            txt(s, x + 0.26, y, w, row_h, [run], size=size, anchor=MSO_ANCHOR.MIDDLE)


# ---------------------------------------------------------------- D1 title
s = dd("Title Slide - No Image")
s.shapes.title.text = "vLLM-SR in depth"
s.placeholders[12].text = "Architecture, policy model and operations, version 0.5.0"
notes(s, """
This section is the long version of the talk, and the reference you can pull single slides from when someone asks how a part works.
Everything here is from the project's own documentation at the v0.5.0 tag, the schema the 0.5.0 command line reports, or a measurement on our workshop stack. The last slide lists the sources.
""")

# ---------------------------------------------------------------- D2 where it sits
s = dd(); title(s, "Where the router sits")
lead(s, [("It chooses the ", {}), ("model", {"bold": True, "color": ORANGE}),
         (". It does not schedule GPUs or pick replicas: that stays with your serving stack.", {})])
layers = [("Agent harness / app", "the task loop, tools, state", WHITE),
          ("AI gateway (optional)", "credentials, rate limits, traffic policy: Agent Router, LiteLLM, agentgateway", GREY),
          ("vLLM Semantic Router", "which model or pool fits this request, by policy", ORANGE),
          ("Inference router", "which healthy replica runs it: llm-d, vLLM Router, AIBrix", CYAN),
          ("Model replica", "vLLM, Ollama or a hosted provider generates the answer", RED)]
for i, (h, b, c) in enumerate(layers):
    y = 2.20 + i * 0.86
    rect(s, 2.2, y, 8.9, 0.66, CARD, EDGE); rect(s, 2.2, y, 0.07, 0.66, c)
    txt(s, 2.5, y, 3.3, 0.66, [[(h, {"bold": True, "color": WHITE})]], size=15, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 5.9, y, 5.1, 0.66, [b], size=12.5, anchor=MSO_ANCHOR.MIDDLE)
    if i < len(layers) - 1:
        arrow(s, 6.65, y + 0.67, 6.65, y + 0.85)
notes(s, """
A request can cross three routing layers. The AI gateway owns client ingress, credentials and rate limits. The Semantic Router picks the model or model pool for the request's intent and policy. The inference router picks a healthy replica inside that pool.
When there is a gateway in front, the router hands its choice over in the x-vsr-route-model header and the gateway routes on it.
In the workshop there is no gateway and no inference router: the router serves the OpenAI API itself and each model has one replica. That is the standalone mode, the default in 0.5.
""")

# ---------------------------------------------------------------- D3 objects
s = dd(); title(s, "Eight objects describe a whole policy")
lead(s, [("One canonical YAML file. Detection, policy and model choice are separate objects, so each can change on its own.", {})])
objs = [("Entrypoint", "public model name, e.g. vllm-sr/auto"),
        ("Recipe", "a complete routing policy with its own state"),
        ("Signal", "a named fact about the request"),
        ("Projection", "a score, partition or band built from signals"),
        ("Decision", "a rule that picks an eligible route and its candidates"),
        ("Algorithm", "how the decision selects or coordinates candidates"),
        ("Plugin", "route-specific behaviour: cache, guard, rewrite, retrieval"),
        ("Provider model", "a physical inference endpoint")]
for i, (h, b) in enumerate(objs):
    col, row = i % 2, i // 2
    x, y = 0.64 + col * 6.1, 2.25 + row * 1.08
    rect(s, x, y, 5.95, 0.92, CARD, EDGE); rect(s, x, y, 0.07, 0.92, (ORANGE, CYAN, RED, ORANGE)[row])
    txt(s, x + 0.3, y + 0.13, 5.5, 0.3, [[(h, {"bold": True, "color": WHITE})]], size=15)
    txt(s, x + 0.3, y + 0.50, 5.5, 0.3, [b], size=12.5)
notes(s, """
These are the eight core objects from the System Overview page.
The useful split: signals only describe the request, they never choose a backend, so one signal can feed many decisions. Decisions are policy. Algorithms are model choice inside a decision. Providers are where the model actually runs.
That separation is what lets you change policy without touching model selection, and swap the models behind a stable public name.
""")

# ---------------------------------------------------------------- D4 lifecycle
s = dd(); title(s, "One request, end to end")
steps = [("1", "Arrive", "Chat Completions, Responses, Messages or Images API"),
         ("2", "Resolve", "model name to entrypoint to recipe"),
         ("3", "Signals", "heuristics in code; model-judged signals in ONE decision-model call"),
         ("4", "Projections", "combine signal results into scores and bands"),
         ("5", "Decide", "match decisions, rank, take the winner's candidates"),
         ("6", "Algorithm", "select one model, or run a bounded multi-model plan"),
         ("7", "Plugins", "at their request, execution or response hook"),
         ("8", "Dispatch", "provider-shaped request out, normalised response back")]
for i, (n, h, b) in enumerate(steps):
    y = 1.45 + i * 0.58
    rect(s, 0.64, y, 7.9, 0.50, CARD, EDGE)
    txt(s, 0.80, y, 0.4, 0.50, [[(n, {"bold": True, "color": ORANGE})]], size=15, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 1.25, y, 1.6, 0.50, [[(h, {"bold": True, "color": WHITE})]], size=14, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 2.85, y, 5.6, 0.50, [b], size=12, anchor=MSO_ANCHOR.MIDDLE)
card(s, 8.85, 1.45, 3.84, 2.15, CYAN, "Direct selection",
     ["A concrete backend name skips signals, decisions, plugins, cache and learning."], body_size=12.5)
card(s, 8.85, 3.80, 3.84, 2.15, RED, "No match",
     ["If no decision matches, the request goes to the configured default model."], body_size=12.5)
notes(s, f"""
The request lifecycle from the System Overview page, in eight steps.
Two details matter in practice. All model-judged signals go to the decision model together, in one call per request, which is why adding a second question in the workshop did not double the routing time. And plugins are not a final step: each one runs at its own hook.
On the right, the two shortcuts. Ask for a concrete model name and you bypass routing completely. Match nothing and you get the default model, which in our config is the 2B.
On our stack the whole routing step measured {M['route_ms']} milliseconds median, with the decision model on the CPU.
""")

# ---------------------------------------------------------------- D5 signals
s = dd(); title(s, "Signals: three ways to name a fact")
table(s, 1.50,
      [("LAYER", 0.64, 3.0), ("HOW IT ANSWERS", 3.8, 4.1), ("EXAMPLES", 8.1, 4.4)],
      [("systemone", "the decision model answers a question you write", "\"Does this request need a tool call?\""),
       ("Application signals", "the decision model answers a built-in question", "domain, complexity, jailbreak, pii, fact_check"),
       ("Heuristic signals", "deterministic code, no model", "keyword, language, context, authz, metadata")],
      row_h=0.72, size=13)
callout(s, 4.15, [("20 signal types in the v0.5 schema. ", {"bold": True, "color": WHITE}),
                  ("All model-judged ones share one call per request. Embeddings no longer feed routing; "
                   "they serve recall only: response cache, memory and RAG.", {})], h=1.05)
callout(s, 5.45, [("Detection is not enforcement. ", {"bold": True, "color": WHITE}),
                  ("A pii signal only reports a match. The decision and its plugins decide whether to block, "
                   "reroute, mask or just observe.", {})], h=1.05, accent=ORANGE)
notes(s, """
The schema the 0.5.0 command line reports lists twenty signal types. They fall into three layers.
The systemone primitive is the one we used in the workshop: you write a plain-English question, and the decision model answers it. Application signals are eleven built-in questions with trained answers, such as domain, complexity, jailbreak and pii. Heuristic signals are code: keywords, language, context length, authorisation, metadata.
Two points people get wrong. First, "semantic" no longer means embeddings: in this version embeddings are only used for recall, the cache, memory and retrieval. Second, a signal never acts on its own. Detecting personal data does nothing until a decision or plugin says what to do about it.
""")

# ---------------------------------------------------------------- D6 decision model
s = dd(); title(s, "The decision model answers, it does not generate")
lead(s, [("A question goes in, a ", {}), ("probability per answer", {"bold": True, "color": ORANGE}),
         (" comes out, from one forward pass. No text to parse.", {})])
card(s, 0.64, 2.25, 3.9, 3.55, CYAN, "vela3-fast (default)",
     ["1.52B parameters, runs on the CPU", "answers choice, noul (yes/no), span",
      "trained for the built-in questions", "about 12 GiB of memory",
      "what this workshop runs"], body_size=15.5)
card(s, 4.72, 2.25, 3.9, 3.55, ORANGE, "Decision 3.0 (d3)",
     ["0.595B to 26.1B parameters, on a GPU", "answers choice, noul, score",
      "reads text, images and video", "zero-shot on your own questions",
      "no span answers"], body_size=15.5)
card(s, 8.80, 2.25, 3.89, 3.55, RED, "Question types",
     ["choice: pick one of 2 to 255", "noul: yes or no", "score: a value on a scale",
      "span: find text in the request (pii)", "set: several labels"], body_size=15.5)
callout(s, 6.0, [("In the workshop: ", {"bold": True, "color": WHITE}),
                 ("vela3-fast answers no score questions, so the depth question is a choice question.", {})],
        h=0.7, size=13.5)
notes(s, """
The decision model is the piece that makes semantic routing cheap. It does not write an answer. It reads the request and the question, and returns a probability for every allowed answer from a single forward pass. So there is nothing to parse, you get a confidence for free, and the same input always gives the same answer.
The default is vela3-fast, 1.52 billion parameters, built to run on the CPU. That is why the whole GPU in the workshop goes to the chat models. The Decision 3.0 family goes from 0.6 to 26 billion parameters and reads images and video as well, but needs a GPU.
The constraint we hit while building the workshop: vela3-fast answers choice, yes-no and span questions, not score questions. A score question stops the router at startup, so we wrote the depth question as a choice.
[Sizes and question types are from the supported-models table in the v0.5.0 docs.]
""")

# ---------------------------------------------------------------- D7 projections
s = dd(); title(s, "Projections: combine weak evidence into one band")
code(s, 0.64, 1.45, 6.3, 5.2, "projections in a recipe", [
    "projections:",
    "  partitions:",
    "    - name: subject-areas",
    "      semantics: exclusive",
    "      members: [computing, business]",
    "  scores:",
    "    - name: request-difficulty",
    "      method: weighted_sum",
    "      inputs:",
    "        - {type: domain, name: computing,",
    "           value_source: confidence, weight: 0.5}",
    "        - {type: context, name: long-context,",
    "           weight: 0.5}",
    "  mappings:",
    "    - name: difficulty-band",
    "      source: request-difficulty",
    "      method: threshold_bands",
    "      outputs:",
    "        - {name: difficulty-high, gte: 0.5}"], size=11.5)
card(s, 7.2, 1.45, 5.49, 1.55, CYAN, "Partition", ["Keep one winner among competing signals."],
     top=False, body_size=13)
card(s, 7.2, 3.15, 5.49, 1.55, ORANGE, "Score", ["A weighted sum of signal values."], top=False, body_size=13)
card(s, 7.2, 4.85, 5.49, 1.80, RED, "Mapping",
     ["Turns a score into named bands. Decisions reference a band with type: projection."],
     top=False, body_size=13)
notes(s, """
Projections sit between signals and decisions. They exist so numeric logic does not leak into every decision.
A partition keeps one winner when several domain signals compete. A score is a weighted sum of signal values. A mapping turns a score into named bands, and a decision refers to a band with type projection, for example "difficulty-high".
The documentation's own warning: weighted sums do not calibrate inputs from different signal families, so tune weights and thresholds together on labelled traffic. Projections make no extra model calls; they reuse signal results already computed.
[The example on the left is the one from the projections overview page, shortened.]
""")

# ---------------------------------------------------------------- D8 decisions + ranking
s = dd(); title(s, "Decisions: rule trees, then a ranking")
code(s, 0.64, 1.45, 5.6, 3.3, "a rule tree", [
    "rules:",
    "  operator: OR",
    "  on_unknown: no_match",
    "  conditions:",
    "    - {type: systemone, name: task,",
    "       label: code}",
    "    - {type: keyword,",
    "       name: explicit_deep_dive}"], size=12)
txt(s, 6.5, 1.45, 6.2, 0.3, [[("WHEN SEVERAL DECISIONS MATCH (strategy: priority)", {"bold": True, "color": GREY})]], size=12)
rank = [("1", "Tier", "a lower tier wins outright"),
        ("2", "Catch-all last", "whatever its priority"),
        ("3", "Priority", "higher number first"),
        ("4", "Confidence", "from model-judged leaves"),
        ("5", "Name", "alphabetical, final tie-break")]
for i, (n, h, b) in enumerate(rank):
    y = 1.85 + i * 0.58
    rect(s, 6.5, y, 6.19, 0.50, CARD, EDGE)
    txt(s, 6.65, y, 0.4, 0.5, [[(n, {"bold": True, "color": ORANGE})]], size=14, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 7.1, y, 2.0, 0.5, [[(h, {"bold": True, "color": WHITE})]], size=13.5, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 9.1, y, 3.5, 0.5, [b], size=12.5, anchor=MSO_ANCHOR.MIDDLE)
callout(s, 5.05, [("Unknown is not false, if you say so. ", {"bold": True, "color": WHITE}),
                  ("A signal that failed or answered late is false by default. on_unknown makes it three-valued and "
                   "resolves to match, no_match or fail_request (a 503).", {})], h=0.82, size=13.5)
callout(s, 6.0, [("Measured on the workshop stack: ", {"bold": True, "color": WHITE}),
                 ("raising the catch-all to priority 900 changed nothing. A code prompt still went to the 9B.", {})],
        h=0.7, accent=ORANGE, size=13.5)
notes(s, """
A decision's rules are a tree of AND, OR and NOT. NOT takes exactly one child. An empty AND is the explicit match-all, the catch-all.
Ranking is separate from matching. Every decision whose rules are true becomes a candidate, and then the ranking runs: tier first, then catch-alls last, then priority, then confidence, then name. Switch the recipe to strategy confidence and confidence moves ahead of priority.
The callout at the bottom is something we checked ourselves: we pushed the catch-all to priority 900 on the live router, and a code prompt still went to the 9B. So a catch-all cannot swallow your specific rules, whatever number you give it. Priority matters between your real rules.
Unknown handling is the production detail. By default a failed signal is just false. With on_unknown you choose: treat it as a match, as no match, or fail the request with a 503 so nothing is silently misrouted.
""")

# ---------------------------------------------------------------- D9 algorithms
s = dd(); title(s, "Algorithms: pick one model, or use several")
card(s, 0.64, 1.45, 5.95, 2.45, CYAN, "Selectors: choose one, then call it",
     ["static: declared order", "random: uniform among eligible", "multi_factor: quality, latency, cost, load",
      "systemone: the decision model picks"], body_size=13)
card(s, 6.74, 1.45, 5.95, 2.45, ORANGE, "Executors: call several, return one",
     ["escalate: small first, larger only if needed", "fusion, remom, ratings: panels",
      "workflows: multi-step plans", "bounded by budget: deadline and max_calls"], body_size=13)
code(s, 0.64, 4.10, 6.4, 2.55, "escalate, from the docs", [
    "algorithm:",
    "  type: escalate",
    "  budget: {deadline: 60s, max_calls: 2}",
    "  escalate:",
    "    order: size",
    "    accept:",
    "      confidence: {method: hybrid, gte: 0.72}"], size=12)
card(s, 7.29, 4.10, 5.40, 2.55, RED, "Capability first",
     ["Before any selector scores, models that cannot take the request are dropped: context size, wire format, declared capabilities."],
     top=False, body_size=13)
notes(s, """
Once a decision matches, its algorithm deals with the candidate models. With one candidate, as in our workshop, you do not need one.
Selectors pick one model before calling it: in declared order, at random, by measured quality, latency and cost, or by asking the decision model.
Executors call several models and return one answer. The interesting one for cost is escalate: try the small model first, check the answer by its token confidence, by an answer-check question, or by a refusal check, and only pay for the larger model when the first answer fails. Every executor has a budget, a deadline and a maximum number of calls.
The documentation's warning: executors add latency and tokens, and intermediate content goes to every model in the run, so apply privacy decisions first.
""")

# ---------------------------------------------------------------- D10 plugins
s = dd(); title(s, "Plugins: behaviour attached to one route")
plug = [("fast_response", "answer without calling a model (our bonus guardrail)"),
        ("system_prompt", "insert or replace route instructions"),
        ("request_params", "enforce parameter limits"),
        ("tools", "allow, block or select tools"),
        ("response_cache", "reuse compatible prior responses"),
        ("prompt_cache", "Anthropic prompt-cache breakpoints"),
        ("context", "retrieval, memory, compression"),
        ("masking", "replace personal data before the provider sees it"),
        ("response_guard", "block or annotate an answer"),
        ("header_mutation", "edit provider-bound headers"),
        ("router_replay", "per-route capture and shadow traffic")]
for i, (h, b) in enumerate(plug):
    col, row = i % 2, i // 2
    x, y = 0.64 + col * 6.1, 1.45 + row * 0.86
    rect(s, x, y, 5.95, 0.74, CARD, EDGE); rect(s, x, y, 0.07, 0.74, (ORANGE, CYAN, RED)[row % 3])
    txt(s, x + 0.3, y + 0.08, 5.5, 0.3, [[(h, {"bold": True, "color": WHITE})]], size=14)
    txt(s, x + 0.3, y + 0.40, 5.5, 0.3, [b], size=12)
notes(s, """
Eleven plugin types in the v0.5 schema. They live on a decision, so the behaviour only applies to the route that needs it; shared stores and services go under global.
The ones people ask about most: fast_response, which our bonus notebook uses to refuse credential requests without any model call; response_cache, which needs the embedding model; masking, which needs a pii signal on a model that answers span questions; and router_replay, which is on by default and is what fills the Dashboard's Requests page.
Plugins that act on content are skipped when the request has nothing for them, and the skip is counted in a metric, not hidden.
""")

# ---------------------------------------------------------------- D11 virtual models
s = dd(); title(s, "One router, several virtual models")
code(s, 0.64, 1.45, 6.6, 4.4, "entrypoints and recipes", [
    "entrypoints:",
    "  - model_names: [vllm-sr/auto]",
    "    recipe: default",
    "    default: true",
    "  - model_names: [vllm-sr/mom-v1-flash]",
    "    recipe: flash",
    "  - model_names: [vllm-sr/mom-v1-ultra]",
    "    recipe: ultra",
    "recipes:",
    "  - name: flash     # lowest latency",
    "  - name: ultra     # highest quality"], size=12.5)
card(s, 7.5, 1.45, 5.19, 2.05, CYAN, "The client picks an objective",
     ["Fast, balanced or best, by model name. It never needs to know which backend answers."], body_size=13)
card(s, 7.5, 3.70, 5.19, 2.15, ORANGE, "Recipes are isolated",
     ["Each owns its signals, decisions, plugins, cache namespace and state. Providers are shared."], body_size=13)
notes(s, """
An entrypoint is the model name a client asks for. A recipe is the policy behind it. One router can publish several names, each with its own policy, over the same pool of models.
This is the example from the docs: vllm-sr/auto for the balanced default, a flash name that prefers the fastest eligible backend, and an ultra name that prefers the most accurate.
With one recipe, as in the workshop, you get vllm-sr/auto for free and need no entrypoints at all. Routed responses carry x-vsr-selected-recipe so you can tell which policy answered.
""")

# ---------------------------------------------------------------- D12 observability
s = dd(); title(s, "Every decision is visible")
table(s, 1.45,
      [("HEADER", 0.64, 4.2), ("TELLS YOU", 5.0, 7.5)],
      [("x-vsr-selected-decision", "which rule won"),
       ("x-vsr-selected-model", "which model answered"),
       ("x-vsr-cost", "what the request cost, from the model's configured pricing"),
       ("x-vsr-response-path", "upstream, cache, fast_response, blocked, fallback, ..."),
       ("x-vsr-trace", "matched signals, confidence, routing latency: only for allowed callers")],
      row_h=0.50, size=13)
callout(s, 5.25, [("Router Replay is on by default. ", {"bold": True, "color": WHITE}),
                  ("It records each request's routing data, not its text, which fills the Dashboard's Requests page "
                   "and powers vllm-sr usage.", {})], h=0.85, size=13.5)
callout(s, 6.2, [("In the workshop: ", {"bold": True, "color": WHITE}),
                 (f"vllm-sr usage reported {M['saved_pct']}% saved against the 9B baseline, over 30 requests.", {})],
        h=0.62, accent=ORANGE, size=13.5)
notes(s, """
Routing you cannot see is routing you cannot trust. Every routed response carries headers that name the decision, the model and the cost, and say how the response was produced: from a model, the cache, a fast response, a block or a fallback.
The full trace, with the matched signals and the routing latency, is only sent to callers the configuration allows, because it reveals your policy. In the workshop we send x-vsr-debug true and the config allows it.
Router Replay is on by default and stores routing data without request text, unless you configure capture. That is what the Dashboard and the usage command read.
""")

# ---------------------------------------------------------------- D13 operations
s = dd(); title(s, "Running it: config as a versioned resource")
code(s, 0.64, 1.45, 6.3, 2.65, "the config lifecycle", [
    "vllm-sr config validate --config my.yaml",
    "vllm-sr config plan --config my.yaml",
    "vllm-sr config apply --config my.yaml",
    "vllm-sr config versions",
    "vllm-sr config rollback",
    "vllm-sr route preview --prompt \"...\""], size=14)
card(s, 7.2, 1.45, 5.49, 2.65, CYAN, "Hot reload, no restart",
     ["apply validates, compare-and-swaps and persists a new version.",
      "A request keeps the version it started on."], body_size=15.5)
table(s, 4.40,
      [("GATEWAY MODE", 0.64, 3.2), ("CLIENT TRAFFIC ENTERS AT", 4.0, 8.4)],
      [("standalone (default)", "the router itself: one host, development, most self-hosting"),
       ("extproc", "Envoy in front: rate limits, mTLS, an existing gateway; Kubernetes via Helm or the Operator")],
      row_h=0.55, size=12.5)
notes(s, """
Configuration is treated like a deployable artifact. Validate checks it against the schema. Plan shows the exact change against what is running. Apply does a compare-and-swap, persists the new version and hot-reloads it, and requests that are already running keep the version they started on. Versions lists the history and rollback goes back to one.
Route preview, which you used in the workshop, shows the routing result without generating an answer.
Two ways in. Standalone, the default since this release, has the router serve the API itself. Extproc puts Envoy in front for gateway features. The same policy runs in Docker and Kubernetes.
""")

# ---------------------------------------------------------------- D14 on AMD
s = dd(); title(s, "On AMD GPUs")
card(s, 0.64, 1.45, 3.9, 3.1, RED, "Chat backends",
     ["vLLM's ROCm image serves the models.", "The project documents an AMD ROCm path for backends and for Vela on AMD GPUs."],
     body_size=15)
card(s, 4.72, 1.45, 3.9, 3.1, ORANGE, "Decision model",
     ["vela3-fast runs on the CPU, so all of the GPU goes to the chat models.", "Larger decision models run on GPUs."],
     body_size=15)
card(s, 8.80, 1.45, 3.89, 3.1, CYAN, "This workshop",
     ["Three Qwen3.5 models in 44.1 GiB.", f"{M['route_ms']} ms routing overhead, median.",
      f"{M['saved_pct']}% saved on 30 prompts (notional prices)."], body_size=15)
callout(s, 4.85, [("Reference run: ", {"bold": True, "color": WHITE}),
                 ("an MI300X held to a 48 GB budget. Re-measure on the Radeon PRO W7900 before quoting numbers.", {})],
        h=0.9, accent=RED, size=15)
notes(s, """
The project's own AMD ROCm guide runs the chat backend with vLLM's ROCm image and the router on the CPU, and includes a recipe for running the Vela routing models on AMD GPUs.
In our workshop the decision model stays on the CPU, so the entire 48 gigabytes goes to the three chat models.
The numbers on the right come from our reference run, which was an MI300X held to a 48 gigabyte memory budget. The real Radeon PRO W7900 run is still to do, so quote these as reference numbers.
""")

# ---------------------------------------------------------------- D15 sources
s = dd(); title(s, "Sources")
src = [("vLLM Semantic Router docs, v0.5.0", "github.com/vllm-project/semantic-router, tag v0.5.0, website/docs",
        "overview, routing pipeline, component architecture, decisions, algorithms, projections, plugins, headers"),
       ("Config schema", "vllm-sr config schema (CLI 0.5.0)", "20 signal, 11 plugin, 9 algorithm, 3 projection types"),
       ("Supported models", "website/docs/model-runtime/supported-models", "decision model sizes and question types"),
       ("Workshop measurements", "data/measured.json, data/route_overhead.json", "reference run, MI300X held to 48 GB")]
for i, (h, u, b) in enumerate(src):
    y = 1.45 + i * 1.25
    rect(s, 0.64, y, 12.05, 1.08, CARD, EDGE); rect(s, 0.64, y, 0.07, 1.08, (ORANGE, CYAN, RED, ORANGE)[i])
    txt(s, 0.9, y + 0.12, 11.5, 0.3, [[(h, {"bold": True, "color": WHITE})]], size=15)
    txt(s, 0.9, y + 0.45, 11.5, 0.3, [[(u, {"color": CYAN})]], size=12.5)
    txt(s, 0.9, y + 0.74, 11.5, 0.3, [b], size=12, color=GREY)
notes(s, """
Where every claim in this section comes from. The documentation was read at the v0.5.0 tag, commit c7973f0. The type counts come from the schema the 0.5.0 command line prints. The numbers are from the workshop's own measurement files in the repository.
The project moves quickly. Re-check model names and sizes against the current docs before presenting.
""")

# ---------------------------------------------------------------- D16 closing
s = dd("Closing logo slide")
notes(s, "Thank you. Questions.")
