"""Simple in-memory rate limiter: 30 requests/minute per IP on POST predict routes."""
from __future__ import annotations

import time
from collections import defaultdict

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

PREDICT_PATHS = {"/predict/rank", "/predict/colleges"}
MAX_REQUESTS = 30
WINDOW_SECONDS = 60


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:
        super().__init__(app)
        self._hits: dict[str, list[float]] = defaultdict(list)

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method == "POST" and request.url.path in PREDICT_PATHS:
            client = request.client.host if request.client else "unknown"
            now = time.monotonic()
            window_start = now - WINDOW_SECONDS
            hits = [t for t in self._hits[client] if t >= window_start]
            if len(hits) >= MAX_REQUESTS:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded: 30 requests/minute per IP"},
                )
            hits.append(now)
            self._hits[client] = hits
        return await call_next(request)
