"""The per-run limits of spec 12.1 and the cost cap of 12.3, enforced by code."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from app.settings import Settings
from contracts.models.reviewer import TermReviewInput, TermReviewResult
from orchestrator import runner as runner_module
from orchestrator.budget import Budget
from orchestrator.clients.base import ModelReply, ModelRequest
from orchestrator.context import Context
from orchestrator.state import BudgetLedger, RunFailed

from tests.integration.orchestration import Orchestra, fixture_reply, reply

Build = Callable[..., Orchestra]


def failure(run: Orchestra) -> object:
    assert run.run.status == "failed"
    return run.events[-1].payload["reason"]


def test_storyteller_output_over_12000_tokens_fails_the_run(orchestra: Build) -> None:
    def long(request: ModelRequest) -> ModelReply:
        return fixture_reply(run, request, tokens_out=12_001)

    run = orchestra("", {"storyteller": long})
    run.start()
    assert failure(run) == "budget_exceeded"
    assert "validate_story" not in run.nodes()


def test_storyteller_is_not_called_with_no_tokens_left(orchestra: Build) -> None:
    def exact(request: ModelRequest) -> ModelReply:
        return fixture_reply(run, request, tokens_out=12_000)

    run = orchestra("revision", {"storyteller": exact})
    run.start()
    assert failure(run) == "budget_exceeded"
    assert run.jobs("revise") == []


def test_storyteller_calls_are_capped_at_the_tokens_left(orchestra: Build) -> None:
    run = orchestra("revision")
    run.start()
    assert run.jobs("storyteller")[0].max_tokens == 12_000
    assert run.jobs("revise")[0].max_tokens == 12_000 - 1_400


def test_reviewer_is_called_at_most_40_times(orchestra: Build) -> None:
    """Parallel reviews share the limit, so exactly 40 of 60 get through."""
    run = orchestra("", {"r3": lambda _: reply({"verdict": "pass", "issues": []})})
    runner = run.runner()
    clients: Any = runner.clients(type("Request", (), {"concept": "pendulum"}))
    context = Context.build(run.create(), run.settings, run.engine, run.store, clients)

    def review(number: int) -> bool:
        payload = TermReviewInput(
            term_id=f"term-{number}",
            sense_label="",
            sense_definition="",
            example_sentence="",
            definition_script="",
            gloss="",
        )
        stamp = {"term_id": payload.term_id}
        try:
            context.caller.call("r3", payload, TermReviewResult, log=[], stamp=stamp)
        except RunFailed as error:
            assert error.reason == "budget_exceeded"
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(review, range(60))) == 40
    assert len(run.jobs("r3")) == 40
    # A worker that takes over counts the same calls from the audit rows.
    assert context.records.used_budget().reviewer_calls == 40


def test_too_many_reviewer_calls_fail_the_run(orchestra: Build) -> None:
    run = orchestra(max_reviewer_calls_per_run=1)
    run.start()
    assert failure(run) == "budget_exceeded"
    assert len(run.jobs("r1", "r2", "r3", "r4")) == 1


QUESTION = {
    "term": "period",
    "candidate_senses": [
        {"label": "geological period", "definition": "A long span of time."},
        {"label": "period of a swing", "definition": "The time of one cycle."},
    ],
    "default_sense": "geological period",
    "scope": "term",
    "segment_id": "seg-003",
}


def test_third_followup_gets_the_default_sense(orchestra: Build) -> None:
    def curious(request: ModelRequest) -> ModelReply | None:
        if len(request.tool_results) < 3:
            return reply(tools=[("ask_followup", QUESTION)])
        return None

    run = orchestra("", {"storyteller": curious})
    assert run.start().status == "completed"
    turns = run.jobs("storyteller")[-1].tool_results
    senses = [turn["results"][0]["result"]["sense"] for turn in turns]
    # The architect resolved this term. The third question no longer reaches its answer.
    assert senses == ["period of a swing", "period of a swing", "geological period"]
    assert run.state["followups_used"] == 2
    assert len(run.state["story"].tool_calls) == 2
    assert [error.code for error in run.state["errors"]] == ["followup_limit"]


def test_fourth_web_search_is_refused(orchestra: Build, monkeypatch: pytest.MonkeyPatch) -> None:
    initial = runner_module.initial_state
    monkeypatch.setattr(
        runner_module, "initial_state", lambda *args: {**initial(*args), "fact_sensitive": True}
    )

    def search(request: ModelRequest) -> ModelReply | None:
        turn = len(request.tool_results)
        if turn < 4:
            return reply(tools=[("web_search", {"query": f"swing {turn}", "max_results": 1})])
        return None

    run = orchestra("", {"r2": search, "web_search": lambda _: reply({"results": []})})
    assert run.start().status == "completed"
    assert len(run.jobs("web_search")) == 3
    turns = run.jobs("r2")[-1].tool_results
    assert turns[-1]["results"][0]["result"] == {"error": "search is disabled"}
    assert run.state["searches_used"] == 3
    assert [error.code for error in run.state["errors"]] == ["search_limit"]


def test_search_is_only_offered_for_fact_sensitive_concepts(orchestra: Build) -> None:
    def search(request: ModelRequest) -> ModelReply | None:
        if not request.tool_results:
            return reply(tools=[("web_search", {"query": "swing"})])
        return None

    run = orchestra("", {"r2": search})
    run.start()
    assert run.jobs("web_search") == []


def test_a_widget_is_made_at_most_3_times(orchestra: Build) -> None:
    run = orchestra("sim_fallback")
    assert run.start().status == "completed_with_review"
    assert [request.attempt for request in run.jobs("maker")] == [1, 2, 3]
    assert run.state["sim_artifacts"]["seg-003"].attempts == 3


def test_cost_cap_stops_at_the_next_node_boundary(orchestra: Build) -> None:
    def slow(request: ModelRequest) -> ModelReply:
        return fixture_reply(run, request, latency_ms=3_600_001)

    run = orchestra("", {"tts": slow})
    run.start()
    assert failure(run) == "cost_cap"
    assert run.nodes()[-1] == "synthesize"  # the node that went over the cap still finished
    assert run.jobs("align") == []


def test_output_tokens_alone_can_reach_the_cost_cap(orchestra: Build) -> None:
    run = orchestra(run_cost_cap_gpu_s=20)  # the fixture story has 1400 output tokens
    run.start()
    assert failure(run) == "cost_cap"
    assert run.nodes()[-1] == "storyteller"
    assert run.jobs("r1") == []


def test_tokens_count_towards_the_cost(settings: Settings) -> None:
    budget = Budget(settings, BudgetLedger(tokens_out=3600 * 50))
    budget.check_cost()
    budget.count_output("reviewer", 1)
    with pytest.raises(RunFailed, match="cost_cap"):
        budget.check_cost()
