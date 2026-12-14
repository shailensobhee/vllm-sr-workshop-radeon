"""Workshop use case: an internal helpdesk + engineering assistant.

A realistic mix of 30 requests: most are easy (greetings, quick facts, how-to),
some are writing jobs, a few are real code/maths. We send them all through the
router and let `vllm-sr usage` compare the actual cost with the baseline of
sending everything to the largest model (Qwen3.5-9B).
"""
import json, time, urllib.request, collections

URL = "http://localhost:8899/v1/chat/completions"
WORKLOAD = [
    # chat / quick facts (expected -> 2B)
    "Hi! Can you help me today?",
    "Thanks, that fixed it!",
    "What does VPN stand for?",
    "What time zone is Paris in?",
    "How many days are in a leap year?",
    "What is the keyboard shortcut to lock a Windows PC?",
    "Who should I contact if I forgot my badge?",
    "What does HTTP status 404 mean?",
    "Is Friday a public holiday in France this week? Just tell me how I can check.",
    "What is the default port for SSH?",
    "Good morning!",
    "What is the file extension for a PowerPoint file?",
    "How do I say 'thank you' in German?",
    "What is RAM?",
    "What does CPU stand for?",
    # writing / light analysis (expected -> 4B)
    "Summarize in two sentences: Our team migrated the build system to a new CI provider, cutting build times by 40% but breaking two nightly jobs that we fixed on Tuesday.",
    "Rewrite this to sound more polite: send me the report now.",
    "Draft a short out-of-office message for next Monday and Tuesday.",
    "Translate to French: The meeting is moved to 3 pm tomorrow.",
    "Write a two-line announcement that the office coffee machine is fixed.",
    "Compare laptops vs desktops for a software developer and recommend one.",
    "Plan a 30-minute agenda for a sprint retrospective.",
    # code / maths / deep reasoning (expected -> 9B)
    "Write a Python function that merges two sorted lists in O(n).",
    "Why does this Python code raise KeyError? d = {'a': 1}; print(d['b'])  Fix it.",
    "Write a bash one-liner that finds the 5 largest files under /var/log.",
    "Solve for x: 3x^2 - 12x + 9 = 0. Show the steps.",
    "Explain step by step why the sum of the first n odd numbers is n^2.",
    "Write a SQL query that returns the top 3 customers by total order value.",
    "Review this function for bugs: def avg(xs): return sum(xs)/len(xs)",
    "Derive the time complexity of binary search.",
]

def run(max_tokens=256):
    rows = []
    for p in WORKLOAD:
        body = {"model": "vllm-sr/auto", "messages": [{"role": "user", "content": p}],
                "max_tokens": max_tokens}
        req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=300) as r:
            h = {k.lower(): v for k, v in r.headers.items()}
            d = json.loads(r.read())
        rows.append({"prompt": p, "model": h.get("x-vsr-selected-model"),
                     "decision": h.get("x-vsr-selected-decision"),
                     "cost": float(h.get("x-vsr-cost", 0)), "latency_s": time.time() - t0,
                     "usage": d.get("usage")})
    return rows

if __name__ == "__main__":
    rows = run()
    json.dump(rows, open("data/workload_results.json", "w"), indent=1)
    c = collections.Counter(r["model"] for r in rows)
    print("requests:", len(rows))
    for m, n in sorted(c.items()):
        print(f"  {m}: {n} ({100*n/len(rows):.0f}%)")
    print(f"routed cost (header sum): ${sum(r['cost'] for r in rows):.6f}")
    print(f"mean latency: {sum(r['latency_s'] for r in rows)/len(rows):.2f}s")
