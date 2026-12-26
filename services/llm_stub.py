"""Stand-in for Gemini: same request and response shape, fixed answers, counted tokens.

It lets the gateway's token quota and cache be tested exactly and for free. Point the `llm` target server
at the real endpoint to replace it.
"""
import asyncio
import json
import os

from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse

from services.auth import gateway_caller

app = FastAPI(title="LLM stub", version="1.0.0")
DELAY_S = float(os.environ.get("LLM_DELAY_S", "0.4"))
calls = {"count": 0}


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


@app.get("/calls")
def call_count():
    """Test hook: how many prompts really reached the model."""
    return calls


def prompt_of(body: dict) -> str:
    return " ".join(p.get("text", "") for c in body.get("contents", []) for p in c.get("parts", []))


@app.post("/models/{model}:streamGenerateContent")
async def stream(model: str, body: dict, _: dict = Depends(gateway_caller)):
    """Server-sent events. As with Gemini, the token count comes with the last event."""
    calls["count"] += 1
    prompt = prompt_of(body)
    words = len(prompt.split())

    async def events():
        for i in range(4):
            await asyncio.sleep(DELAY_S / 2)
            event = {"candidates": [{"content": {"role": "model", "parts": [{"text": f"part {i} "}]}}],
                     "modelVersion": model}
            if i == 3:
                event["usageMetadata"] = {"promptTokenCount": words, "candidatesTokenCount": 40,
                                          "totalTokenCount": words + 40}
            yield f"data: {json.dumps(event)}\n\n"
    return StreamingResponse(events(), media_type="text/event-stream")


@app.post("/models/{model}:generateContent")
async def generate(model: str, body: dict, _: dict = Depends(gateway_caller)):
    calls["count"] += 1
    await asyncio.sleep(DELAY_S)
    prompt = prompt_of(body)
    words = len(prompt.split())
    return {
        "candidates": [{"content": {"role": "model", "parts": [{"text": f"Answer to: {prompt[:60]}"}]},
                        "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": words, "candidatesTokenCount": 40, "totalTokenCount": words + 40},
        "modelVersion": model,
    }
