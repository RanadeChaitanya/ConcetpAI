"""The provider-agnostic client against a local stub server. No provider is contacted."""

from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from app.settings import Settings
from contracts.models.reviewer import ComparatorVerdict
from orchestrator.calls import JOBS, answer_schema
from orchestrator.clients.base import ModelRequest, NotConfigured, TransientError
from orchestrator.clients.openai_compatible import (
    Endpoint,
    OpenAICompatibleClient,
    endpoints,
    role_of,
)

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
