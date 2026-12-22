"""The stand-in run report, from a saved summary and saved raw answers. No database is needed."""

import json
from datetime import date
from pathlib import Path
from typing import Any

from orchestrator.records import digest
from orchestrator.run_report import load, main, render

BAD = '{"verdict": "maybe"}'


def capture(role: str, job: str, status: int, content: str, **extra: Any) -> dict[str, Any]:
    response: Any = {"choices": [{"message": {"content": content}}]} if status == 200 else content
    return {
        "role": role,
        "job": job,
        "subject": "",
        "attempt": 1,
        "repair": False,
        "model_id": f"{role}-model",
        "provider": "stub",
        "standin": True,
        "timestamp": "2026-12-22T10:00:00+00:00",
        "status": status,
        "request_hash": "r",
        "output_hash": digest(content) if status == 200 else None,
        "response": response,
        **extra,
    }


def summary(**changes: Any) -> dict[str, Any]:
    return {
        "run_id": "run-1",
        "concept": "pendulum",
        "depth": 1,
        "status": "completed",
        "failure_reason": None,
        "package_written": True,
        "standin": True,
        "fixture_workers": ["tts", "align"],
        "events": [
            {"seq": 1, "type": "run.status", "payload": {"node": "load_context"}},
            {"seq": 2, "type": "run.completed", "payload": {}},
        ],
        "calls": [
            {
                "role": "storyteller",
                "model_id": "story-model",
                "prompt_version": "p",
                "status": "ok",
                "output_hash": digest("{}"),
            },
            {
                "role": "comparator",
                "model_id": "small-model",
                "prompt_version": "comparator.v1",
                "status": "schema_error",
                "output_hash": digest(BAD),
            },
        ],
        **changes,
    }


def save(folder: Path, data: dict[str, Any], *captures: dict[str, Any]) -> None:
    folder.mkdir(parents=True)
    (folder / "run-run-1.json").write_text(json.dumps(data), encoding="utf-8")
    for index, item in enumerate(captures):
        (folder / item["role"]).mkdir(exist_ok=True)
        (folder / item["role"] / f"{index}.json").write_text(json.dumps(item), encoding="utf-8")


def test_the_report_has_models_validity_failures_events_and_package(tmp_path: Path) -> None:
    folder = tmp_path / "pendulum"
    save(
        folder,
        summary(),
        capture("story", "storyteller", 200, "{}"),
        capture("small", "comparator", 200, BAD),
        capture("review", "r1", 429, "slow down"),
    )
    text = render(*load(folder), date(2026, 12, 22))
    assert text.startswith("# Stand-in run: pendulum, depth 1, 2026-12-22")
    assert "| story | stub | `story-model` | stand-in |" in text
    assert "| comparator | `small-model` | 1 | 0 | 1 | 0 | stand-in |" in text
    assert "| storyteller | `story-model` | 1 | 1 | 0 | 0 | stand-in |" in text
    assert "### comparator: schema error (stand-in)" in text and BAD in text
    assert "### review (r1): HTTP 429 (stand-in)" in text and "slow down" in text
    assert '1. `run.status` {"node": "load_context"}' in text
    assert "2. `run.completed` {}" in text
    assert "A depth 1 package was written: **yes** (stand-in)." in text
    assert "Workers that replayed fixtures: tts, align" in text


def test_a_failed_run_without_answers_says_so(tmp_path: Path) -> None:
    folder = tmp_path / "pendulum"
    failed = summary(status="failed", failure_reason="not_configured", package_written=False)
    save(folder, failed | {"calls": []})
    text = render(*load(folder), date(2026, 12, 22))
    assert "- Failure reason: not_configured (stand-in)" in text
    assert "| none | no answer was saved | | stand-in |" in text
    assert "No call failed." in text
    assert "A depth 1 package was written: **no** (stand-in)." in text


def test_long_raw_text_is_cut(tmp_path: Path) -> None:
    folder = tmp_path / "pendulum"
    long = "x" * 5000
    save(folder, summary(), capture("review", "r1", 500, long))
    text = render(*load(folder), date(2026, 12, 22))
    assert "[... 5000 characters]" in text and "x" * 4001 not in text


def test_the_command_writes_the_dated_file(tmp_path: Path) -> None:
    save(tmp_path / "runs" / "pendulum", summary())
    out = tmp_path / "docs"
    assert main(["pendulum", "--runs", str(tmp_path / "runs"), "--out", str(out)]) == 0
    [report] = out.glob("pendulum_*.md")
    assert "stand-in" in report.read_text(encoding="utf-8")
