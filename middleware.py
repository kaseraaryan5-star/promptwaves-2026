"""Per-IP sliding-window rate limiter & structured JSON observability logs."""
import json
import logging
import sys
import time
import uuid
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from cache import _get_redis

RATE_LIMIT_REQUESTS = 15
RATE_LIMIT_WINDOW_SEC = 60
PROTECTED_PATHS = {"/research", "/research/stream", "/screen"}

_memory_buckets: dict[str, deque[float]] = defaultdict(deque)

def _setup_logger() -> logging.Logger:
    logger = logging.getLogger("signal_desk.api")
    if not logger.handlers:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(h)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger

json_logger = _setup_logger()

def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"

def _is_rate_limited(ip: str) -> tuple[bool, int]:
    client = _get_redis()
    if client:
        try:
            bucket = int(time.time() // RATE_LIMIT_WINDOW_SEC)
            key = f"signaldesk:rl:{ip}:{bucket}"
            count = client.incr(key)
            if count == 1:
                client.expire(key, RATE_LIMIT_WINDOW_SEC)
            if count > RATE_LIMIT_REQUESTS:
                retry = RATE_LIMIT_WINDOW_SEC - int(time.time() % RATE_LIMIT_WINDOW_SEC)
                return True, max(retry, 1)
            return False, 0
        except Exception:
            pass

    now = time.monotonic()
    q = _memory_buckets[ip]
    while q and (now - q[0]) > RATE_LIMIT_WINDOW_SEC:
        q.popleft()
    if len(q) >= RATE_LIMIT_REQUESTS:
        retry = int(RATE_LIMIT_WINDOW_SEC - (now - q[0])) + 1
        return True, max(retry, 1)
    q.append(now)
    return False, 0

class GuardrailObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_id = str(uuid.uuid4())[:8]
        start = time.perf_counter()
        ip = _client_ip(request)
        path = request.url.path

        if path in PROTECTED_PATHS:
            limited, retry_after = _is_rate_limited(ip)
            if limited:
                ms = round((time.perf_counter() - start) * 1000, 2)
                json_logger.info(json.dumps({
                    "event": "rate_limited", "request_id": req_id,
                    "path": path, "client_ip": ip, "status_code": 429, "latency_ms": ms
                }))
                return JSONResponse(
                    status_code=429,
                    content={"detail": f"Rate limit exceeded ({RATE_LIMIT_REQUESTS} req/min). Retry in {retry_after}s."},
                    headers={"Retry-After": str(retry_after), "X-Request-ID": req_id},
                )

        response = await call_next(request)
        ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = req_id
        json_logger.info(json.dumps({
            "event": "http_request", "request_id": req_id, "method": request.method,
            "path": path, "client_ip": ip, "status_code": response.status_code, "latency_ms": ms
        }))
        return response
