import pytest
import redis
from app.routes import health
from contracts.models.api import ApiError
from redis.exceptions import ConnectionError as RedisConnectionError

from tests.conftest import ClientFactory

LIMIT_HEADERS = ("RateLimit-Limit", "RateLimit-Remaining", "RateLimit-Reset")


def test_unknown_route_and_method_use_api_error(make_client: ClientFactory) -> None:
    client = make_client()
    missing, wrong_method = client.get("/v1/nothing"), client.delete("/v1/health")
    assert ApiError.model_validate(missing.json()).error.code == "not_found"
    assert (missing.status_code, wrong_method.status_code) == (404, 405)
    assert ApiError.model_validate(wrong_method.json()).error.code == "invalid_request"


def test_validation_error_names_the_field_but_not_the_value(make_client: ClientFactory) -> None:
    response = make_client().post("/v1/learners", json={"under_13": "private text"})
    error = ApiError.model_validate(response.json()).error
    assert (response.status_code, error.code) == (422, "invalid_request")
    assert error.field_errors and error.field_errors[0]["field"] == "body.under_13"
    assert "private text" not in response.text


def test_unhandled_error_is_hidden(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(_: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(health, "ThreadPoolExecutor", crash)
    response = make_client().get("/v1/ready")
    assert response.status_code == 500
    assert ApiError.model_validate(response.json()).error.code == "internal"
    assert "secret detail" not in response.text
    assert response.headers["X-Request-Id"]


def test_every_response_has_request_id_and_rate_limit_headers(make_client: ClientFactory) -> None:
    client = make_client()
    responses = [client.get("/v1/health"), client.get("/v1/nothing"), client.post("/v1/learners")]
    for response in responses:
        assert all(name in response.headers for name in LIMIT_HEADERS)
    assert len({response.headers["X-Request-Id"] for response in responses}) == 3


def test_without_redis_writes_are_refused_and_health_still_answers(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*_: object, **__: object) -> None:
        raise RedisConnectionError

    client = make_client()
    monkeypatch.setattr(redis.Redis, "evalsha", down)
    assert client.get("/v1/health").status_code == 200
    response = client.post("/v1/learners")
    assert (response.status_code, response.json()["error"]["code"]) == (503, "not_ready")
