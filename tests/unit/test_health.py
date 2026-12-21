import pytest
from app.main import create_app
from app.routes import health
from fastapi.testclient import TestClient

from tests.conftest import REDIS_URL
from tests.unit.test_settings import load


def test_health() -> None:
    response = TestClient(create_app(load(redis_url=REDIS_URL))).get("/v1/health")
    assert (response.status_code, response.json()) == (200, {"ok": True})


def test_ready_reports_each_dependency(monkeypatch: pytest.MonkeyPatch) -> None:
    def down(*_: object) -> None:
        raise ConnectionError

    for name in ("check_database", "check_redis", "check_model"):
        monkeypatch.setattr(health, name, lambda *_: None)
    client = TestClient(create_app(load(redis_url=REDIS_URL)))
    assert client.get("/v1/ready").json()["ok"] is True

    monkeypatch.setattr(health, "check_redis", down)
    response = client.get("/v1/ready")
    assert response.status_code == 503
    assert response.json()["ok"] is False
    assert response.json()["checks"]["redis"] is False
    assert response.json()["checks"]["database"] is True
