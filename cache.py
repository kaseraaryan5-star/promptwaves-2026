"""Optional Upstash Redis cache for Signal Desk research reports."""
import hashlib
import json
import os

CACHE_TTL_SEC = 3600

def _get_redis():
    url = os.getenv("UPSTASH_REDIS_REST_URL", "").strip()
    token = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip()
    if not url or not token:
        return None
    try:
        from upstash_redis import Redis
        return Redis(url=url, token=token)
    except Exception:
        return None

def _make_key(ticker: str, language: str, capital: float) -> str:
    raw = f"{ticker.upper()}|{language.lower()}|{round(capital, 2)}"
    digest = hashlib.sha256(raw.encode()).hexdigest()[:16]
    return f"signaldesk:v2:{digest}"

def get_cached_research(ticker: str, language: str, capital: float):
    client = _get_redis()
    if not client:
        return None
    try:
        data = client.get(_make_key(ticker, language, capital))
        if not data:
            return None
        return json.loads(data) if isinstance(data, str) else data
    except Exception:
        return None

def set_cached_research(ticker: str, language: str, capital: float, payload: dict):
    client = _get_redis()
    if not client:
        return False
    try:
        client.set(_make_key(ticker, language, capital), json.dumps(payload), ex=CACHE_TTL_SEC)
        return True
    except Exception:
        return False
