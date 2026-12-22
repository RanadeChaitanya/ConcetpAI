"""The stand-in report on the output of a fixture run: the summary is read from the real tables."""

from collections.abc import Callable
from datetime import date
from typing import Any

from orchestrator.run_real import summarize
from orchestrator.run_report import render


def test_the_report_of_a_fixture_run(orchestra: Callable[..., Any]) -> None:
    run = orchestra()
    assert run.start().status == "completed"
    data = summarize(run.engine, run.run_id)
    assert (data["status"], data["package_written"], data["failure_reason"]) == (
        "completed",
        True,
        None,
    )
    assert [event["seq"] for event in data["events"]] == [event.seq for event in run.events]
    assert len(data["calls"]) == len(run.calls)

    text = render(data, [], date(2026, 12, 22))
    assert "A depth 1 package was written: **yes** (stand-in)." in text
    assert f"1. `{run.events[0].type}`" in text
    assert f"{len(run.events)}. `run.completed`" in text
    assert "| storyteller |" in text
    assert "No call failed." in text
