import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class SlidingWindowRateLimiter(BaseHTTPMiddleware):
    """Lightweight per-IP sliding-window rate limiter protecting auth & compute endpoints."""

    def __init__(self, app, max_requests: int = 180, window_seconds: int = 60, auth_max: int = 30) -> None:
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.auth_max = auth_max
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        if path == "/api/health" or path.startswith("/api/projects/") and "/preview/proxy/" in path:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        is_auth = path.startswith("/api/auth/")
        bucket_key = f"{client_ip}:{'auth' if is_auth else 'api'}"
        limit = self.auth_max if is_auth else self.max_requests

        now = time.monotonic()
        cutoff = now - self.window_seconds
        q = self._hits[bucket_key]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please wait before retrying."},
                headers={"Retry-After": str(self.window_seconds)},
            )
        q.append(now)
        return await call_next(request)
