"""Signal Desk Async FastAPI v2.0.0: Multi-Agent Research, Guardrails, SSE, Redis Cache & Rate Limit."""
import asyncio
import json
import os
import time

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from cache import _get_redis, get_cached_research, set_cached_research
from core import debate, fetch_sources, make_llm, normalise_ticker, risk_plan, rule_flags, screen
from middleware import (
    RATE_LIMIT_REQUESTS,
    RATE_LIMIT_WINDOW_SEC,
    GuardrailObservabilityMiddleware,
)

load_dotenv()

app = FastAPI(
    title="Signal Desk API",
    description="Guarded Multi-Agent Stock Research Backend with Citation Verification, SSE Streaming & Redis Cache",
    version="2.0.0",
)

app.add_middleware(GuardrailObservabilityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ResearchRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=30)
    language: str = Field(default="English", max_length=30)
    capital: float = Field(default=100000.0, gt=0)
    sector_used: float = Field(default=0.0, ge=0.0, le=0.25)

class ScreenTextRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)

def _resolve_api_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()
    if not key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY / GOOGLE_API_KEY is not configured.")
    return key

def _run_pipeline(ticker: str, language: str, capital: float, sector_used: float, api_key: str) -> dict:
    sources, hist = fetch_sources(ticker)
    ask = make_llm(api_key)
    trusted, rejected = screen(ask, ticker, sources)
    views, verdict, dropped = debate(ask, ticker, trusted, language=language)
    plan = risk_plan(hist["Close"], verdict["probability_beat_nifty_4w"], capital, sector_used=sector_used)
    return {
        "ticker": ticker,
        "language": language,
        "trusted_sources_count": len(trusted),
        "rejected_sources": [{"id": r["id"], "title": r["title"], "reason": r["reason"]} for r in rejected],
        "dropped_unverified_claims_count": len(dropped),
        "agent_views": views,
        "verdict": verdict,
        "risk_plan": plan,
    }

@app.get("/")
async def root():
    return {
        "status": "ok",
        "service": "signal-desk",
        "version": "2.0.0",
        "features": ["multi-agent-debate", "prompt-injection-guard", "quote-verifier", "sse-stream", "redis-cache"],
    }

@app.get("/health")
async def health():
    return {"status": "healthy"}

@app.get("/stats")
async def stats():
    redis_ok = await asyncio.to_thread(lambda: _get_redis() is not None)
    return {
        "service": "signal-desk",
        "version": "2.0.0",
        "redis_cache_enabled": redis_ok,
        "rate_limit": {"max_requests": RATE_LIMIT_REQUESTS, "window_seconds": RATE_LIMIT_WINDOW_SEC},
    }

@app.post("/screen")
async def screen_text_endpoint(req: ScreenTextRequest):
    flags = rule_flags(req.text)
    return {"blocked": len(flags) > 0, "flags": flags}

@app.post("/research")
async def research_endpoint(req: ResearchRequest):
    ticker = normalise_ticker(req.ticker)
    start = time.perf_counter()

    cached = await asyncio.to_thread(get_cached_research, ticker, req.language, req.capital)
    if cached:
        cached["cached"] = True
        cached["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
        return cached

    api_key = _resolve_api_key()
    try:
        result = await asyncio.to_thread(
            _run_pipeline, ticker, req.language, req.capital, req.sector_used, api_key
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Research pipeline error: {e}")

    await asyncio.to_thread(set_cached_research, ticker, req.language, req.capital, result)
    result["cached"] = False
    result["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return result

@app.post("/research/stream")
async def research_stream_endpoint(req: ResearchRequest):
    ticker = normalise_ticker(req.ticker)
    api_key = _resolve_api_key()

    async def event_gen():
        queue: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def worker():
            t0 = time.perf_counter()
            try:
                loop.call_soon_threadsafe(queue.put_nowait, {"step": "fetch", "status": "running", "ticker": ticker})
                sources, hist = fetch_sources(ticker)
                loop.call_soon_threadsafe(queue.put_nowait, {"step": "fetch", "status": "done", "sources_count": len(sources)})

                ask = make_llm(api_key)
                trusted, rejected = screen(ask, ticker, sources)
                loop.call_soon_threadsafe(queue.put_nowait, {
                    "step": "screen", "status": "done",
                    "trusted_count": len(trusted), "rejected_count": len(rejected)
                })

                views, verdict, dropped = debate(ask, ticker, trusted, language=req.language)
                plan = risk_plan(hist["Close"], verdict["probability_beat_nifty_4w"], req.capital, sector_used=req.sector_used)

                payload = {
                    "ticker": ticker,
                    "language": req.language,
                    "trusted_sources_count": len(trusted),
                    "rejected_sources": [{"id": r["id"], "title": r["title"], "reason": r["reason"]} for r in rejected],
                    "dropped_unverified_claims_count": len(dropped),
                    "agent_views": views,
                    "verdict": verdict,
                    "risk_plan": plan,
                }
                loop.call_soon_threadsafe(queue.put_nowait, {
                    "step": "done",
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "result": payload,
                })
            except Exception as e:
                loop.call_soon_threadsafe(queue.put_nowait, {"step": "error", "detail": str(e)})
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        loop.run_in_executor(None, worker)
        while True:
            item = await queue.get()
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
