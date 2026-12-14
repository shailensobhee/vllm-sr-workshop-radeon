"""Send prompts through vllm-sr and print which model the router picked, and why."""
import json, sys, time, urllib.request

URL = "http://localhost:8899/v1/chat/completions"
PROMPTS = [
    "Hi there! How are you today?",
    "What is the capital of Japan?",
    "Rewrite this to sound more polite: send me the report now.",
    "Write a Python function that checks whether a string is a palindrome.",
    "Solve for x: 3x^2 - 12x + 9 = 0. Show the steps.",
    "Compare PostgreSQL and MongoDB for an order-management system and recommend one.",
]

def ask(prompt, max_tokens=256):
    body = {"model": "vllm-sr/auto", "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "x-vsr-debug": "true"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as r:
        hdrs = {k.lower(): v for k, v in r.headers.items()}
        data = json.loads(r.read())
    return time.time() - t0, hdrs, data

if __name__ == "__main__":
    prompts = sys.argv[1:] or PROMPTS
    for p in prompts:
        dt, h, d = ask(p)
        vsr = {k: v for k, v in h.items() if k.startswith("x-vsr")}
        print(f"\n### {p}\n  model={d.get('model')}  {dt:.2f}s  usage={d.get('usage')}")
        for k, v in sorted(vsr.items()):
            print(f"  {k}: {v[:160]}")
        print("  answer:", (d['choices'][0]['message'].get('content') or '')[:160].replace('\n', ' '))
