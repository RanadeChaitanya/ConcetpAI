"""Why a review failed, and which segments that affects (docs/DECISIONS.md)."""

from collections.abc import Callable
from typing import Any

import pytest
from contracts.models import ALL_MODELS
from orchestrator.clients.base import ModelReply, ModelRequest
from orchestrator.records import digest

from tests.integration.orchestration import Orchestra, fixture_reply, reply

Build = Callable[..., Orchestra]


def reviewer_errors(run: Orchestra) -> dict[str, str]:
    return {
        error.subject: error.raw_output_hash
        for error in run.state["errors"]
        if error.code == "reviewer_error"
    }


def test_content_failure_keeps_the_reviewers_issues(orchestra: Build) -> None:
    run = orchestra("human_review")
    run.start()
    state = run.state
    assert state["review_failure_reason"] == {"seg-003": "content_failed"}
    [issue] = [i for i in state["review"].issues if i.segment_id == "seg-003"]
    assert issue.severity == "blocking"
    assert reviewer_errors(run) == {}


def test_invalid_main_review_affects_every_segment_in_the_call(orchestra: Build) -> None:
    run = orchestra("reviewer_invalid")
    assert run.start().status == "completed_with_review"
    state = run.state
    segments = [f"seg-00{number}" for number in range(1, 6)]
    assert state["review_failure_reason"] == dict.fromkeys(segments, "reviewer_error")
    assert state["segment_status"] == dict.fromkeys(segments, "human_review")
    # One repair call, then people take over: the writer cannot repair the reviewer.
    assert [request.repair for request in run.jobs("r2")] == [False, True]
    assert run.jobs("revise") == []
    assert reviewer_errors(run) == dict.fromkeys(segments, digest("this is not JSON"))


def test_invalid_comparator_affects_only_its_segment(orchestra: Build) -> None:
    run = orchestra("comparator_invalid")
    assert run.start().status == "completed_with_review"
    state = run.state
    assert state["review_failure_reason"] == {"seg-004": "reviewer_error"}
    others = {id_: status for id_, status in state["segment_status"].items() if id_ != "seg-004"}
    assert set(others.values()) == {"passed"}
    assert state["segment_status"]["seg-004"] == "human_review"
    assert [request.repair for request in run.jobs("comparator")] == [False, True]
    assert reviewer_errors(run) == {"seg-004": digest('{"verdict": "perhaps"}')}
    invalid = [call.output_hash for call in run.calls if call.status == "schema_error"]
    assert invalid == [digest('{"verdict": "perhaps"}')] * 2


def test_invalid_review_of_a_patch_leaves_passed_segments_alone(orchestra: Build) -> None:
    answers = {"r2": lambda r: reply("nonsense") if r.attempt == 2 else None}
    run = orchestra("revision", answers)
    run.start()
    assert run.state["review_failure_reason"] == {"seg-003": "reviewer_error"}
    assert run.state["segment_status"]["seg-001"] == "passed"


def test_a_repaired_review_counts(orchestra: Build) -> None:
    run = orchestra("", {"r2": lambda r: None if r.repair else reply({"overall": "maybe"})})
    assert run.start().status == "completed"
    assert run.jobs("r2")[1].feedback != []


def test_an_equation_mismatch_is_a_content_failure(orchestra: Build) -> None:
    mismatch = {"verdict": "mismatch", "mismatch_kind": ["direction"], "detail": "Reversed."}
    run = orchestra("human_review", {"comparator": lambda _: reply(mismatch), "revise": both})
    run.start()
    assert run.state["review_failure_reason"]["seg-004"] == "content_failed"
    assert "Reversed." in run.jobs("revise")[0].input["prompt_text"]


def both(request: ModelRequest) -> ModelReply | None:
    """A patch for every requested segment, taken from the recorded story."""
    import json

    from orchestrator.clients.fixtures import FIXTURES

    path = FIXTURES / "pendulum/scenarios/human_review/storyteller.json"
    story = json.loads(path.read_text(encoding="utf-8"))["replies"][0]["response"]
    ids = [item["segment_id"] for item in request.input["feedback_block"]]
    return reply({"segments": [s for s in story["segments"] if s["segment_id"] in ids]})


def test_latex_in_the_review_input_stops_the_run(orchestra: Build) -> None:
    leak = {"restatements": [{"segment_id": "seg-004", "restatement": r"T is \frac{L}{g} rooted"}]}
    run = orchestra("", {"r1": lambda _: reply(leak)})
    assert run.start().status == "failed"
    assert run.events[-1].payload == {"reason": "isolation_violation"}
    assert run.jobs("r2") == []


def test_reviewers_only_receive_their_own_fields(orchestra: Build) -> None:
    run = orchestra()
    run.start()
    assert set(run.jobs("r1")[0].input) == {"run_id", "equations"}
    for request in run.jobs("comparator"):
        assert set(request.input) == {"segment_id", "restatement", "narration_excerpt"}


@pytest.mark.parametrize("scenario", ["reviewer_invalid", "human_review"])
def test_internal_types_do_not_leave_the_orchestrator(orchestra: Build, scenario: str) -> None:
    run = orchestra(scenario)
    run.start()
    outside = str([event.model_dump() for event in run.events]) + run.package.model_dump_json()
    for name in ("review_failure_reason", "reviewer_error", "content_failed", "raw_output_hash"):
        assert name not in outside
    internal = {"BudgetLedger", "RunError", "ProvenanceLog", "SegmentStatus"}
    assert not internal & set(ALL_MODELS)


def test_a_story_that_stays_invalid_fails_the_run(orchestra: Build) -> None:
    def unknown_term(request: ModelRequest) -> ModelReply:
        import json

        recorded = fixture_reply(run, request)
        story: dict[str, Any] = json.loads(recorded.text)
        story["segments"][0]["terms_introduced"] = ["not-in-the-glossary"]
        return reply(story)

    run = orchestra("", {"storyteller": unknown_term})
    assert run.start().status == "failed"
    assert run.events[-1].payload == {"reason": "storyteller_schema"}
    first, second = run.jobs("storyteller")
    assert first.feedback == []
    assert second.feedback == ["not-in-the-glossary is not in the glossary"]
