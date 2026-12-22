"""Retries, repair, cache and audit of model calls (spec 7.4 and 9.1)."""

from collections.abc import Callable

import pytest
from contracts.models.audio import TtsRequest, TtsResult
from orchestrator.calls import GPU, JOBS, LARGE_LLM, MAKER, SANDBOX, SMALL_LLM, SchemaError
from orchestrator.clients.base import (
    ModelReply,
    ModelRequest,
    NotConfigured,
    RateLimited,
    TransientError,
)
from orchestrator.clients.real import real_clients
from orchestrator.context import Context
from orchestrator.records import digest

from tests.integration.orchestration import Orchestra, reply

Build = Callable[..., Orchestra]


@pytest.mark.parametrize(
    ("policy", "attempts", "backoff", "timeout", "jobs"),
    [
        (SMALL_LLM, 2, (2, 4), 60, ["architect_a", "comparator", "sanitizer", "term_writer"]),
        (LARGE_LLM, 2, (5, 10), 240, ["storyteller", "revise", "r1", "r2", "r3", "r4"]),
        (MAKER, 1, (5,), 300, ["maker"]),
        (GPU, 2, (10,), 600, ["tts", "align", "image"]),
        (SANDBOX, 2, (3,), 180, ["sandbox"]),
    ],
)
def test_policies_match_section_7_4(
    policy: object, attempts: int, backoff: tuple[int, ...], timeout: int, jobs: list[str]
) -> None:
    for name in jobs:
        used = JOBS[name].policy
        assert used is policy
        assert (used.attempts, used.backoff_s, used.timeout_s) == (attempts, backoff, timeout)


def fail_once() -> Callable[[ModelRequest], ModelReply | None]:
    failed: set[str] = set()

    def answer(request: ModelRequest) -> ModelReply | None:
        key = f"{request.job}:{request.subject}:{request.attempt}"
        if key in failed:
            return None
        failed.add(key)
        raise TransientError("503")

    return answer


@pytest.mark.parametrize(
    ("job", "wait"),
    [
        ("architect_a", 2),
        ("storyteller", 5),
        ("r2", 5),
        ("comparator", 2),
        ("tts", 10),
        ("align", 10),
        ("sandbox", 3),
    ],
)
def test_a_transient_error_is_retried_after_a_pause(orchestra: Build, job: str, wait: int) -> None:
    run = orchestra("", {job: fail_once()})
    assert run.start().status == "completed"
    assert run.slept == [wait]
    first, second = run.jobs(job)
    assert first == second
    assert first.timeout_s == JOBS[job].policy.timeout_s
    failed = [call for call in run.calls if call.status == "transient_error"]
    assert [call.output_hash for call in failed] == [None]


def unavailable(request: ModelRequest) -> ModelReply:
    raise TransientError("timeout")


def test_a_model_that_stays_away_fails_the_run(orchestra: Build) -> None:
    run = orchestra("", {"storyteller": unavailable})
    assert run.start().status == "failed"
    assert run.events[-1].payload == {"reason": "model_unavailable"}
    assert len(run.jobs("storyteller")) == 2


def test_the_maker_is_retried_by_the_graph(orchestra: Build) -> None:
    run = orchestra("", {"maker": unavailable})
    assert run.start().status == "completed_with_review"
    assert run.slept == [5, 5]
    assert [request.attempt for request in run.jobs("maker")] == [1, 2, 3]
    assert run.jobs("maker")[1].input["previous_failure"]["stage"] == "timeout"


def test_an_invalid_answer_is_repaired_once_with_the_errors(orchestra: Build) -> None:
    run = orchestra("", {"architect_a": lambda r: None if r.repair else reply({"verdict": "?"})})
    assert run.start().status == "completed"
    first, second = run.jobs("architect_a")
    assert first.feedback == []
    assert any("verdict" in problem for problem in second.feedback)
    # Nothing else about the request may change.
    assert (first.model_id, first.temperature, first.max_tokens) == (
        second.model_id,
        second.temperature,
        second.max_tokens,
    )


def test_a_second_invalid_answer_is_a_schema_error(orchestra: Build) -> None:
    run = orchestra("", {"storyteller": lambda _: reply("no story")})
    assert run.start().status == "failed"
    assert len(run.jobs("storyteller")) == 2
    calls = [call for call in run.calls if call.role == "storyteller"]
    assert [(c.status, c.output_hash) for c in calls] == [("schema_error", digest("no story"))] * 2


def test_an_invalid_architect_means_no_questions(orchestra: Build) -> None:
    run = orchestra("", {"architect_a": lambda _: reply({"verdict": "?"})})
    run.start()
    result = run.state["architect_a"]
    assert (result.verdict, result.questions) == ("clear", [])
    assert result.skipped_reasons[0].reason == "model_error"
    assert [error.code for error in run.state["errors"]][0] == "schema_error"


def test_worker_results_are_not_repaired(orchestra: Build) -> None:
    run = orchestra("", {"tts": lambda _: reply({"duration_s": "long"})})
    assert run.start().status == "failed"
    assert len(run.jobs("tts")) == 1


def test_a_finished_call_is_never_made_twice(orchestra: Build) -> None:
    run = orchestra()
    clients = run.runner().clients(type("Request", (), {"concept": "pendulum"}))
    run.create()
    payload = TtsRequest(run_id=run.run_id, depth=1, voice_id="v", segments=[])
    stamp = {"run_id": run.run_id, "depth": 1}
    for _ in range(2):  # the second worker finds the first one's answer
        context = Context.build(run.run_id, run.settings, run.engine, run.store, clients)
        result = context.caller.call("tts", payload, TtsResult, log=[], stamp=stamp)
        assert result.run_id == run.run_id
    assert len(run.requests) == len(run.calls) == 1


def test_real_clients_refuse_to_pretend(orchestra: Build) -> None:
    run = orchestra()
    run.create()
    clients = real_clients(run.settings)
    context = Context.build(run.run_id, run.settings, run.engine, run.store, clients)
    payload = TtsRequest(run_id=run.run_id, depth=1, voice_id="v", segments=[])
    # Diagram validation and search need no model, so their real clients work
    # (tests/unit/test_visuals.py, tests/unit/test_search.py).
    built = ("mermaid", "web_search")
    for job in (name for name in JOBS if not JOBS[name].is_llm and name not in built):
        with pytest.raises(NotConfigured):
            context.caller.call(job, payload, TtsResult, log=[])
    assert run.calls == []


def test_schema_error_carries_the_hash_but_no_text() -> None:
    assert str(SchemaError("r2", digest("secret"))) == "r2: invalid output"


def limited_once() -> Callable[[ModelRequest], ModelReply | None]:
    calls: list[str] = []

    def answer(request: ModelRequest) -> ModelReply | None:
        calls.append(request.job)
        if len(calls) == 1:
            raise RateLimited(45)
        return None

    return answer


def test_a_rate_limited_run_pauses_and_resumes_from_its_checkpoint(orchestra: Build) -> None:
    run = orchestra("", {"r2": limited_once()})
    assert run.start().status == "completed"
    assert run.slept == [45]
    # Resumed after the last finished node: the story is not written again.
    assert len(run.jobs("storyteller")) == 1
    assert len(run.jobs("r2")) == 2
