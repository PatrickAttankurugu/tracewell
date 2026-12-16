"""Request limits for endpoints that can trigger model calls on a public demo.

Two limits, both set from the environment (see ``backend/config.py``):

* per client IP: at most ``LLM_RATE_LIMIT_PER_IP`` requests in any rolling window of
  ``LLM_RATE_LIMIT_WINDOW_SECONDS``
* across all clients: at most ``LLM_DAILY_CAP`` requests per UTC day

A value of 0 disables that limit. Counters are kept in process memory, which is right
for the single uvicorn process the API runs as; several processes would each keep
their own counters. A request over a limit gets HTTP 429 with a ``Retry-After`` header.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Callable

from fastapi import HTTPException, Request

from backend.config import settings


class LLMRateLimiter:
    def __init__(
        self,
        per_ip: int,
        window_seconds: int,
        daily_cap: int,
        clock: Callable[[], float] = time.time,
    ):
        self.per_ip = per_ip
        self.window_seconds = window_seconds
        self.daily_cap = daily_cap
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}
        self._day: str | None = None
        self._day_count = 0

    def _utc_day(self, now: float) -> str:
        return datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%d")

    def _seconds_to_midnight(self, now: float) -> int:
        dt = datetime.fromtimestamp(now, tz=timezone.utc)
        midnight = (dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return max(1, int((midnight - dt).total_seconds()) + 1)

    def check(self, ip: str) -> tuple[bool, int, str]:
        """Count a request from ``ip`` if it is allowed.

        Returns ``(allowed, retry_after_seconds, reason)``. A refused request is not
        counted against either limit.
        """
        now = self._clock()
        with self._lock:
            day = self._utc_day(now)
            if day != self._day:
                self._day, self._day_count = day, 0
            if self.daily_cap > 0 and self._day_count >= self.daily_cap:
                return False, self._seconds_to_midnight(now), "daily_cap"

            hits = None
            if self.per_ip > 0 and self.window_seconds > 0:
                hits = self._hits.setdefault(ip, deque())
                cutoff = now - self.window_seconds
                while hits and hits[0] <= cutoff:
                    hits.popleft()
                if len(hits) >= self.per_ip:
                    retry = max(1, int(hits[0] + self.window_seconds - now) + 1)
                    return False, retry, "per_ip"
                hits.append(now)
                # Drop idle clients so the table does not grow without bound.
                if len(self._hits) > 10_000:
                    for key in [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]:
                        del self._hits[key]
            self._day_count += 1
            return True, 0, "ok"

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._day, self._day_count = None, 0


limiter = LLMRateLimiter(
    per_ip=settings.LLM_RATE_LIMIT_PER_IP,
    window_seconds=settings.LLM_RATE_LIMIT_WINDOW_SECONDS,
    daily_cap=settings.LLM_DAILY_CAP,
)


def client_ip(request: Request) -> str:
    """The caller's IP. Behind a trusted proxy, the last X-Forwarded-For entry is the
    address the proxy saw; earlier entries are client-supplied and can be forged."""
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[-1]
    return request.client.host if request.client else "unknown"


async def llm_rate_limit(request: Request) -> None:
    """FastAPI dependency for routes that can trigger model calls."""
    allowed, retry_after, reason = limiter.check(client_ip(request))
    if not allowed:
        detail = (
            "Daily limit for model-backed requests reached. Try again tomorrow (UTC)."
            if reason == "daily_cap"
            else "Too many model-backed requests from this address. Try again later."
        )
        raise HTTPException(status_code=429, detail=detail, headers={"Retry-After": str(retry_after)})
