"""Per-IP rate limit and daily cap on model-backed endpoints."""
from datetime import datetime, timezone

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.config import settings
from backend.services import rate_limit
from backend.services.rate_limit import LLMRateLimiter, llm_rate_limit


class FakeClock:
    def __init__(self, t: float):
        self.t = t

    def __call__(self) -> float:
        return self.t


NOON = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc).timestamp()


def test_per_ip_limit_and_window_rollover():
    clock = FakeClock(NOON)
    lim = LLMRateLimiter(per_ip=2, window_seconds=60, daily_cap=0, clock=clock)
    assert lim.check("1.1.1.1")[0]
    assert lim.check("1.1.1.1")[0]
    allowed, retry, reason = lim.check("1.1.1.1")
    assert not allowed and reason == "per_ip" and 1 <= retry <= 61
    assert lim.check("2.2.2.2")[0], "another address has its own budget"
    clock.t += 61
    assert lim.check("1.1.1.1")[0], "window rolled over"


def test_daily_cap_across_addresses_resets_at_utc_midnight():
    clock = FakeClock(NOON)
    lim = LLMRateLimiter(per_ip=0, window_seconds=60, daily_cap=3, clock=clock)
    for ip in ("a", "b", "c"):
        assert lim.check(ip)[0]
    allowed, retry, reason = lim.check("d")
    assert not allowed and reason == "daily_cap"
    assert 12 * 3600 - 5 <= retry <= 12 * 3600 + 5
    clock.t += 12 * 3600 + 1
    assert lim.check("d")[0]


def test_refused_requests_are_not_counted():
    clock = FakeClock(NOON)
    lim = LLMRateLimiter(per_ip=1, window_seconds=60, daily_cap=2, clock=clock)
    assert lim.check("a")[0]
    for _ in range(5):
        assert not lim.check("a")[0]
    assert lim.check("b")[0], "refusals for 'a' did not use up the daily cap"


def test_zero_disables_both_limits():
    lim = LLMRateLimiter(per_ip=0, window_seconds=0, daily_cap=0, clock=FakeClock(NOON))
    assert all(lim.check("a")[0] for _ in range(1000))


@pytest.fixture
def app_with_limit(monkeypatch):
    monkeypatch.setattr(rate_limit, "limiter", LLMRateLimiter(per_ip=2, window_seconds=3600, daily_cap=3))
    app = FastAPI()

    @app.post("/llm", dependencies=[Depends(llm_rate_limit)])
    async def llm():
        return {"ok": True}

    @app.get("/free")
    async def free():
        return {"ok": True}

    return app


def test_endpoint_returns_429_with_retry_after(app_with_limit, monkeypatch):
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", False)
    client = TestClient(app_with_limit)
    assert client.post("/llm").status_code == 200
    assert client.post("/llm").status_code == 200
    r = client.post("/llm")
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0
    assert client.get("/free").status_code == 200, "routes without the dependency are not limited"


def test_forwarded_for_used_only_when_trusted(app_with_limit, monkeypatch):
    client = TestClient(app_with_limit)
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", True)
    # The last X-Forwarded-For entry is what the proxy saw; a forged first entry is ignored.
    assert client.post("/llm", headers={"X-Forwarded-For": "9.9.9.9, 10.0.0.1"}).status_code == 200
    assert client.post("/llm", headers={"X-Forwarded-For": "8.8.8.8, 10.0.0.1"}).status_code == 200
    assert client.post("/llm", headers={"X-Forwarded-For": "7.7.7.7, 10.0.0.2"}).status_code == 200
    # Daily cap of 3 reached across addresses.
    r = client.post("/llm", headers={"X-Forwarded-For": "10.0.0.3"})
    assert r.status_code == 429 and "Daily limit" in r.json()["detail"]


def test_model_backed_routes_carry_the_limit():
    from backend.main import app

    paths = {
        route.path
        for route in app.routes
        if getattr(route, "dependant", None) is not None
        and any(d.call is llm_rate_limit for d in route.dependant.dependencies)
    }
    assert "/api/v1/alerts/" in paths
    assert "/api/v1/investigations/{investigation_id}/run" in paths
    assert "/api/v1/sar/generate/{investigation_id}" in paths
    assert "/api/v1/copilot/chat" in paths
