"""A/B the small tier: send the prompts the router sent to the small model directly to one backend."""
import json, sys, time, urllib.request
port, model, out = sys.argv[1], sys.argv[2], sys.argv[3]
rows = json.load(open("data/workload_results.json"))
prompts = [r["prompt"] for r in rows if r["model"] == "Qwen/Qwen3.5-2B"]
res = []
for p in prompts:
    body = {"model": model, "messages": [{"role": "user", "content": p}], "max_tokens": 256,
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(f"http://localhost:{port}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    d = json.loads(urllib.request.urlopen(req, timeout=300).read())
    res.append({"prompt": p, "answer": d["choices"][0]["message"]["content"], "latency_s": round(time.time() - t0, 3),
                "completion_tokens": d["usage"]["completion_tokens"]})
json.dump(res, open(out, "w"), indent=1)
print(model, "n=", len(res), "mean latency", round(sum(r["latency_s"] for r in res) / len(res), 3))
