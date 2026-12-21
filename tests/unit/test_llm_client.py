"""The model client against a local stand-in server. No model is involved."""

import json
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import httpx
import pytest
from app.settings import Settings
from contracts.models.reviewer import ComparatorVerdict
from contracts.models.story import StoryDraft
from orchestrator.calls import JOBS, answer_schema
from orchestrator.clients.base import ModelRequest, NotConfigured, ToolSpec, TransientError
from orchestrator.clients.llm import LlmClient

from tests.conftest import ENV_EXAMPLE
from tests.llm_server import Server, serve


@pytest.fixture
def server() -> Iterator[Server]:
    with serve() as state:
        yield state


def settings(server: Server) -> Settings:
    return Settings(_env_file=ENV_EXAMPLE, model_small_url=server.url)


def request(**changes: Any) -> ModelRequest:
    job = JOBS["comparator"]
    base = ModelRequest(
        run_id="run",
        job="comparator",
        subject="seg-001",
        attempt=1,
        repair=False,
        model_id=Settings(_env_file=ENV_EXAMPLE).model_small_id,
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


def test_request_and_reply(server: Server) -> None:
    config = settings(server)
    reply = LlmClient(config).call(request())
    [body] = server.bodies
    assert server.paths == ["/v1/chat/completions"]
    assert body["model"] == f"{config.model_small_id}@{config.model_small_revision}"
    assert (body["temperature"], body["top_p"], body["max_tokens"]) == (0, 1, 300)
    assert body["response_format"]["json_schema"]["schema"] == request().schema
    assert [message["role"] for message in body["messages"]] == ["system", "user"]
    assert json.dumps(request().schema) in body["messages"][0]["content"]
    assert "tools" not in body
    assert reply.text == '{"ok": true}'
    assert reply.model_version == config.model_small_revision
    assert (reply.tokens_in, reply.tokens_out) == (11, 7)


def test_problems_are_added_to_the_user_message(server: Server) -> None:
    LlmClient(settings(server)).call(request(repair=True, feedback=["verdict is missing"]))
    system, user = server.bodies[0]["messages"]
    assert "- verdict is missing" in user["content"]
    assert "verdict is missing" not in system["content"]


TOOL = ToolSpec("web_search", "Search.", {"type": "object"})


def test_tools_replace_the_response_format_until_the_repair(server: Server) -> None:
    client = LlmClient(settings(server))
    client.call(request(tools=[TOOL]))
    client.call(request(tools=[TOOL], repair=True))
    first, repair = server.bodies
    assert first["tools"][0]["function"]["name"] == "web_search"
    assert "response_format" not in first
    assert "response_format" in repair
    assert "tools" not in repair


def test_tool_calls_and_their_results(server: Server) -> None:
    calls = [
        {"function": {"name": "web_search", "arguments": '{"query": "swing"}'}},
        {"function": {"name": "web_search", "arguments": "not json"}},
    ]
    server.message = {"content": None, "tool_calls": calls}
    client = LlmClient(settings(server))
    reply = client.call(request(tools=[TOOL]))
    assert reply.text == ""
    assert [call.args for call in reply.tool_calls] == [{"query": "swing"}, {}]

    result = {"name": "web_search", "args": {"query": "swing"}, "result": {"results": []}}
    client.call(request(tools=[TOOL], tool_results=[{"results": [result]}]))
    *_, asked, answered = server.bodies[1]["messages"]
    assert asked["tool_calls"][0]["id"] == answered["tool_call_id"] == "call00000"
    assert answered["content"] == '<<<DATA\n{"results": []}\nDATA>>>'


@pytest.mark.parametrize("status", [429, 500, 503])
def test_a_busy_server_is_a_transient_error(server: Server, status: int) -> None:
    server.status = status
    with pytest.raises(TransientError, match=str(status)):
        LlmClient(settings(server)).call(request())


def test_a_slow_or_missing_server_is_a_transient_error(server: Server) -> None:
    server.delay_s = 0.5
    with pytest.raises(TransientError, match="ReadTimeout"):
        LlmClient(settings(server)).call(request(timeout_s=0.1))
    server.url = "http://127.0.0.1:1/v1"
    with pytest.raises(TransientError, match="Connect"):
        LlmClient(settings(server)).call(request())


@pytest.mark.parametrize("status", [400, 404])
def test_a_refused_request_is_not_retried(server: Server, status: int) -> None:
    server.status = status
    with pytest.raises(httpx.HTTPStatusError):
        LlmClient(settings(server)).call(request())


def test_an_unknown_model_has_no_server(server: Server) -> None:
    with pytest.raises(NotConfigured):
        LlmClient(settings(server)).call(request(model_id="other"))


def test_the_model_is_not_asked_for_fields_that_code_fills_in() -> None:
    schema = answer_schema(StoryDraft, {"run_id": "", "depth": 1, "tool_calls": []})
    written = {"title", "summary", "intuition_map", "segments"}
    assert set(schema["properties"]) == set(schema["required"]) == written
    assert "Provenance" not in schema["$defs"]
