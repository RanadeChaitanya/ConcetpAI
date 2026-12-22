"""The provider-agnostic client against a local stub server. No provider is contacted."""

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from app.settings import Settings
from contracts.models.reviewer import ComparatorVerdict
from orchestrator.calls import JOBS, answer_schema
from orchestrator.clients.base import ModelRequest, NotConfigured, RateLimited, TransientError
from orchestrator.clients.openai_compatible import (
    Endpoint,
    OpenAICompatibleClient,
    backoff_s,
    endpoints,
    retry_after_s,
    role_of,
)
from orchestrator.records import digest
from orchestrator.state import RunFailed

from tests.conftest import ENV_EXAMPLE
from tests.llm_server import Server, serve

KEY_ENV = "TEST_STANDIN_KEY"
KEY = "test-key-value-0000"


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    monkeypatch.setenv(KEY_ENV, KEY)
    with serve() as state:
        yield state


def endpoint(server: Server, **changes: Any) -> Endpoint:
    return replace(Endpoint("stub", "mistral-small-test", server.url, KEY_ENV), **changes)


def client(server: Server, **changes: Any) -> OpenAICompatibleClient:
    return OpenAICompatibleClient({"small": endpoint(server, **changes)})


def request(**changes: Any) -> ModelRequest:
    job = JOBS["comparator"]
    base = ModelRequest(
        run_id="run",
        job="comparator",
        subject="seg-001",
        attempt=1,
        repair=False,
        model_id="mistral-small-test",
        prompt_version=job.prompt_version,
        input={"segment_id": "seg-001", "restatement": "r", "narration_excerpt": "n"},
        feedback=[],
        tool_results=[],
        temperature=job.temperature,
        top_p=job.top_p,
        max_tokens=job.max_tokens,
        timeout_s=5,
        schema=answer_schema(ComparatorVerdict, {"segment_id": "seg-001"}),
    )
    return replace(base, **changes)


def test_every_job_has_a_role() -> None:
    llm_jobs = [name for name, job in JOBS.items() if job.is_llm]
    assert {role_of(name) for name in llm_jobs} == {"story", "maker", "review", "small"}
    assert role_of("term_writer") == "story"


def test_request_goes_to_the_role_endpoint_with_its_key(server: Server) -> None:
    reply = client(server).call(request())
    [body] = server.bodies
    assert server.paths == ["/v1/chat/completions"]
    assert body["model"] == "mistral-small-test"
    assert body["response_format"]["json_schema"]["schema"] == request().schema
    assert server.headers[0]["Authorization"] == f"Bearer {KEY}"
    assert (reply.text, reply.model_version, reply.tokens_out) == (
        '{"ok": true}',
        "mistral-small-test",
        7,
    )


def test_a_role_without_a_provider_is_not_configured(server: Server) -> None:
    with pytest.raises(NotConfigured, match="no provider"):
        client(server, provider="fixtures").call(request())
    with pytest.raises(NotConfigured, match="no provider"):
        OpenAICompatibleClient({}).call(request())
    assert server.bodies == []


def test_a_missing_key_is_named_and_nothing_is_sent(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(KEY_ENV)
    with pytest.raises(NotConfigured, match=f"^{KEY_ENV} is not set$"):
        client(server).call(request())
    assert server.bodies == []


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_refused_key_or_unknown_model_is_not_retried(server: Server, status: int) -> None:
    server.status = status
    with pytest.raises(NotConfigured, match=str(status)) as error:
        client(server).call(request())
    assert KEY not in str(error.value)


def test_server_errors_are_transient(server: Server) -> None:
    server.status = 502
    with pytest.raises(TransientError, match="502"):
        client(server).call(request())


def test_the_real_path_is_off_by_default() -> None:
    assert Settings(_env_file=ENV_EXAMPLE).model_clients == "fixtures"


def test_stand_in_roles_default_to_no_provider_and_no_model() -> None:
    settings = Settings(_env_file=ENV_EXAMPLE)
    for role in ("story", "maker", "review", "small"):
        model = settings.standin(role)
        assert (model.provider, model.model_id, model.standin) == ("fixtures", "", True)
        assert model.key_env == f"STANDIN_{role.upper()}_API_KEY"


def test_stand_in_roles_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL_CLIENTS", "openai_compatible")
    monkeypatch.setenv("STANDIN_REVIEW__PROVIDER", "stub")
    monkeypatch.setenv("STANDIN_REVIEW__MODEL_ID", "mistral-large-test")
    monkeypatch.setenv("STANDIN_REVIEW__BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("STANDIN_REVIEW__KEY_ENV", KEY_ENV)
    settings = Settings(_env_file=ENV_EXAMPLE)
    assert endpoints(settings)["review"] == Endpoint(
        "stub", "mistral-large-test", "http://127.0.0.1:1/v1", KEY_ENV
    )
    # Jobs report the stand-in model, and the pinned one is left alone.
    assert settings.model_for("model_review_id") == "mistral-large-test"
    assert settings.model_for("model_story_id") == ""
    assert settings.model_for("tts_model_id") == settings.tts_model_id
    assert settings.model_review_id == "mistralai/Mistral-Large-Instruct-2411"


def test_pinned_models_are_used_outside_stand_in_mode() -> None:
    settings = Settings(_env_file=ENV_EXAMPLE)
    assert settings.model_for("model_review_id") == settings.model_review_id


def limited(status: int = 429, **headers: str) -> tuple[int, dict[str, Any], dict[str, str]]:
    return (status, {"content": "busy"}, headers)


def slept_client(server: Server, slept: list[float], **options: Any) -> OpenAICompatibleClient:
    return OpenAICompatibleClient(
        {"small": endpoint(server)}, sleep=slept.append, jitter=lambda: 0.5, **options
    )


def test_backoff_doubles_from_2_s_with_jitter_up_to_60_s() -> None:
    assert [backoff_s(retry, 1.0) for retry in range(7)] == [2, 4, 8, 16, 32, 60, 60]
    assert [backoff_s(retry, 0.0) for retry in range(3)] == [1, 2, 4]


@pytest.mark.parametrize("status", [429, 503])
def test_rate_limits_back_off_and_then_succeed(server: Server, status: int) -> None:
    server.queue = [limited(status), limited(status)]
    slept: list[float] = []
    reply = slept_client(server, slept).call(request())
    assert reply.text == '{"ok": true}'
    assert slept == [1.5, 3.0]
    assert len(server.bodies) == 3


def test_retry_after_is_honoured(server: Server) -> None:
    server.queue = [limited(**{"Retry-After": "7"})]
    slept: list[float] = []
    slept_client(server, slept).call(request())
    assert slept == [7.0]


def test_retry_after_may_be_a_date() -> None:
    assert retry_after_s("Wed, 21 Oct 2015 07:28:00 GMT") == 0.0
    assert retry_after_s("12") == 12.0
    assert retry_after_s("soon") is None
    assert retry_after_s(None) is None


def test_after_6_retries_the_run_pauses_instead_of_failing(server: Server) -> None:
    server.queue = [limited() for _ in range(7)]
    slept: list[float] = []
    with pytest.raises(RateLimited) as error:
        slept_client(server, slept).call(request())
    assert error.value.wait_s == 60
    assert len(slept) == 6 and len(server.bodies) == 7


def test_a_long_retry_after_pauses_the_run_at_once(server: Server) -> None:
    server.queue = [limited(**{"Retry-After": "600"})]
    slept: list[float] = []
    with pytest.raises(RateLimited) as error:
        slept_client(server, slept).call(request())
    assert (error.value.wait_s, slept) == (600, [])


def test_the_call_cap_counts_retries_and_stops_the_run(server: Server) -> None:
    server.queue = [limited()]
    client = slept_client(server, [], max_calls=3)
    client.call(request())  # two requests
    client.call(request(run_id="other"))  # another run has its own count
    client.call(request())
    with pytest.raises(RunFailed, match="call_cap_reached"):
        client.call(request())
    assert len(server.bodies) == 4


def test_every_answer_is_saved_without_headers_or_key(
    server: Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server.queue = [limited(**{"Retry-After": "1"})]
    client = OpenAICompatibleClient(
        {"small": endpoint(server)},
        concept="Simple Pendulum",
        capture_dir=tmp_path,
        sleep=list().append,
    )
    client.call(request())
    files = sorted((tmp_path / "simple-pendulum" / "small").glob("*.json"))
    assert len(files) == 2
    first, second = (json.loads(path.read_text(encoding="utf-8")) for path in files)
    assert (first["status"], second["status"]) == (429, 200)
    assert second["role"] == "small" and second["job"] == "comparator"
    assert (second["model_id"], second["provider"], second["standin"]) == (
        "mistral-small-test",
        "stub",
        True,
    )
    assert second["request_hash"] == digest(server.bodies[1])
    assert second["output_hash"] == digest('{"ok": true}')
    assert second["response"]["choices"][0]["message"]["content"] == '{"ok": true}'
    assert datetime.fromisoformat(second["timestamp"]).tzinfo is not None
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "authorization" not in text.lower()
        assert "bearer" not in text.lower()
        assert KEY not in text


def test_nothing_is_saved_without_a_capture_folder(server: Server, tmp_path: Path) -> None:
    client(server).call(request())
    assert list(tmp_path.iterdir()) == []
