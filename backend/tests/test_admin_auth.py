"""Admin endpoints need X-Admin-Token; with ADMIN_TOKEN unset they are disabled."""
from fastapi.testclient import TestClient

import backend.seed
from backend.config import settings
from backend.main import app


def _client(monkeypatch):
    calls = []

    async def fake_seed():
        calls.append(1)

    monkeypatch.setattr(backend.seed, "seed_database", fake_seed)
    # No lifespan (it would connect to Postgres): use the client without a context manager.
    return TestClient(app), calls


def test_seed_disabled_when_token_unset(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "")
    client, calls = _client(monkeypatch)
    r = client.post("/api/v1/seed", headers={"X-Admin-Token": "anything"})
    assert r.status_code == 403 and "disabled" in r.json()["detail"]
    assert calls == []


def test_seed_rejects_missing_or_wrong_token(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "s3cret-token")
    client, calls = _client(monkeypatch)
    assert client.post("/api/v1/seed").status_code == 403
    assert client.post("/api/v1/seed", headers={"X-Admin-Token": "wrong"}).status_code == 403
    assert calls == []


def test_seed_runs_with_the_right_token(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "s3cret-token")
    client, calls = _client(monkeypatch)
    r = client.post("/api/v1/seed", headers={"X-Admin-Token": "s3cret-token"})
    assert r.status_code == 200 and calls == [1]
