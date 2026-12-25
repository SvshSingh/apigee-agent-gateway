"""Stand-in for Gemini: same request and response shape, fixed answers, counted tokens.

It lets the gateway's token quota and cache be tested exactly and for free. Point the `llm` target server
at the real endpoint to replace it.
"""
import asyncio
import os

from fastapi import Depends, FastAPI

from services.auth import gateway_caller

app = FastAPI(title="LLM stub", version="1.0.0")
DELAY_S = float(os.environ.get("LLM_DELAY_S", "0.4"))
calls = {"count": 0}


@app.get("/calls")
def call_count():
    """Test hook: how many prompts really reached the model."""
    return calls


@app.post("/models/{model}:generateContent")
async def generate(model: str, body: dict, _: dict = Depends(gateway_caller)):
    calls["count"] += 1
    await asyncio.sleep(DELAY_S)
    prompt = " ".join(p.get("text", "") for c in body.get("contents", []) for p in c.get("parts", []))
    words = len(prompt.split())
    return {
        "candidates": [{"content": {"role": "model", "parts": [{"text": f"Answer to: {prompt[:60]}"}]},
                        "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": words, "candidatesTokenCount": 40, "totalTokenCount": words + 40},
        "modelVersion": model,
    }
