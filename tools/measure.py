"""Measure what the gateway costs and saves. Writes results/measurements.json."""
import json
import statistics as st
import time
import uuid
from pathlib import Path

import httpx
import jwt

from agents.client import GatewayClient
from services.auth import KEY
from tools.gateway import credentials

N = 300
LLM = "/llm/v1/models/gemini-flash:generateContent"


def ms(call, n=N, pause=0.04):
    """Latencies of n calls, paced so the gateway's own spike arrest does not interfere."""
    out = []
    for _ in range(n):
        t = time.perf_counter()
        r = call()
        out.append(1000 * (time.perf_counter() - t))
        assert r.status_code == 200, r.text
        time.sleep(pause)
    return {"p50_ms": round(st.median(out), 1), "p95_ms": round(st.quantiles(out, n=20)[18], 1), "requests": n}


def main():
    agent = GatewayClient(*credentials("reader-agent"), "fleet.read orders.read llm.invoke")
    direct = httpx.Client()
    claims = {"iss": "apigee-agent-gateway", "aud": "backends", "sub": "measure", "exp": time.time() + 600}
    ident = {"X-Gateway-Identity": jwt.encode(claims, KEY, algorithm="HS256")}
    ms(lambda: agent.request("GET", "/fleet/v1/robots"), 100)  # warm up
    res = {"direct": ms(lambda: direct.get("http://localhost:9001/robots", headers=ident)),
           "through_gateway": ms(lambda: agent.request("GET", "/fleet/v1/robots"))}
    res["added_by_gateway"] = {k: round(res["through_gateway"][k] - res["direct"][k], 1) for k in ("p50_ms", "p95_ms")}

    # 60 LLM calls over 20 distinct prompts: each is asked three times.
    run, spent, asked, miss, hit = uuid.uuid4(), 0, 0, [], []
    before = direct.get("http://localhost:9003/calls").json()["count"]
    for i in range(60):
        text = f"{run} summarise order {i % 20} for the shift lead"
        body = {"contents": [{"role": "user", "parts": [{"text": text}]}]}
        t = time.perf_counter()
        r = agent.request("POST", LLM, json=body)
        took = 1000 * (time.perf_counter() - t)
        assert r.status_code == 200, r.text
        tokens = r.json()["usageMetadata"]["totalTokenCount"]
        asked += tokens
        if r.headers.get("x-cache") == "hit":
            hit.append(took)
        else:
            miss.append(took)
            spent += tokens
        time.sleep(0.05)
    res["llm_cache"] = {"calls": 60, "distinct_prompts": 20, "hits": len(hit),
                        "reached_model": direct.get("http://localhost:9003/calls").json()["count"] - before,
                        "p50_miss_ms": round(st.median(miss), 1),
                        "p50_hit_ms": round(st.median(hit), 1) if hit else None,
                        "tokens_without_cache": asked, "tokens_with_cache": spent}
    Path("results").mkdir(exist_ok=True)
    Path("results/measurements.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
