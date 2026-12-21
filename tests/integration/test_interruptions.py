"""Runs that wait, time out, lose their worker or are cancelled."""

import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

import pytest
from app.tables import Run, RunAnswer
from fastapi.testclient import TestClient
from orchestrator.clients.base import ModelReply, ModelRequest
from orchestrator.runner import RunBusy, due_runs
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from tests.conftest import ENV_EXAMPLE, REDIS_URL, sign_up
from tests.integration.orchestration import S3, Orchestra
from tests.integration.test_paths import answer_questions

Build = Callable[..., Orchestra]
ROOT = Path(__file__).parents[2]


class WorkerDied(BaseException):
    """Not an Exception, so nothing in the orchestrator can handle it, as with a real kill."""


@contextmanager
def celery_worker(database_url: str, scenario: str) -> Iterator[subprocess.Popen[bytes]]:
    example = dict(
        line.split("=", 1)
        for line in ENV_EXAMPLE.read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    changes = {
        "DATABASE_URL": database_url,
        "REDIS_URL": REDIS_URL,
        "S3_ENDPOINT": S3["s3_endpoint"],
        "S3_BUCKET": S3["s3_bucket"],
        "FIXTURE_SCENARIO": scenario,
        "PYTHONPATH": os.pathsep.join(str(ROOT / p) for p in ("apps/api", "apps", "packages")),
    }
    command = [sys.executable, "-m", "celery", "-A", "workers.tasks_cpu", "worker", "-P", "solo"]
    process = subprocess.Popen(
        command,
        cwd=ROOT,
        env={**os.environ, **example, **changes},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield process
    finally:
        process.kill()
        process.wait()


def wait_for(client: TestClient, run_id: str, status: str) -> None:
    deadline = time.monotonic() + 60
    while (current := client.get(f"/v1/runs/{run_id}").json()["status"]) != status:
        assert current in ("queued", "running", "awaiting_answers"), current
        assert time.monotonic() < deadline, f"still {current}"
        time.sleep(0.1)


def test_killed_worker_resumes_during_await_answers(
    make_client: Callable[..., TestClient], database_url: str
) -> None:
    client = make_client()
    sign_up(client)
    run_id = client.post("/v1/runs", json={"concept": "pendulum"}).json()["run_id"]
    with celery_worker(database_url, "concept_ambiguous"):
        wait_for(client, run_id, "awaiting_answers")
    # The worker is gone now. The API still works, and the answer waits in the queue.
    questions = client.get(f"/v1/runs/{run_id}/questions").json()
    answers = [
        {"field": q["field"], "value": q["options"][1]["value"], "source": "student"}
        for q in questions
    ]
    accepted = client.post(f"/v1/runs/{run_id}/answers", json={"answers": answers})
    assert accepted.status_code == 202
    assert client.get(f"/v1/runs/{run_id}").json()["status"] == "awaiting_answers"
    with celery_worker(database_url, "concept_ambiguous"):
        wait_for(client, run_id, "completed")

    status = client.get(f"/v1/runs/{run_id}").json()
    package = client.get(f"/v1/concepts/{status['concept_id']}/packages/1").json()
    assert package["provenance"]["answers"]["answers"] == answers
    stream = client.get(f"/v1/runs/{run_id}/events").text
    assert stream.count('"node":"architect_a"') == 1  # nothing before the wait ran again
    assert stream.count('"type":"architect.questions"') == 1
    assert stream.rstrip().splitlines()[-1].count('"type":"run.completed"') == 1


def test_unanswered_questions_time_out_with_defaults(orchestra: Build) -> None:
    run = orchestra("concept_ambiguous")
    run.start()
    assert due_runs(run.engine, run.settings) == []  # the learner still has time

    with Session(run.engine) as session:
        session.execute(
            text("update run_events set created_at = created_at - interval '30 minutes'")
        )
        session.commit()
    assert due_runs(run.engine, run.settings) == [run.run_id]
    assert run.execute().status == "completed"
    answers = run.package.provenance.answers.answers
    assert [(a.field, a.value, a.source) for a in answers] == [
        ("concept_sense", "a simple swinging weight", "timeout"),
        ("example_domain", "playground", "timeout"),
    ]


def test_a_worker_that_dies_mid_run_loses_only_one_node(orchestra: Build) -> None:
    def die(request: ModelRequest) -> ModelReply:
        raise WorkerDied

    run = orchestra("", {"align": die})
    run.create()
    with pytest.raises(WorkerDied):
        run.execute()
    assert run.run.status == "running"
    before = len(run.requests)

    run.answers.clear()
    assert run.execute().status == "completed"
    again = [request.job for request in run.requests[before:]]
    assert sorted(again) == ["align", "image", "image", "mermaid"]
    assert run.nodes().count("synthesize") == run.nodes().count("align") == 1


def test_a_stalled_run_is_picked_up_again_once(orchestra: Build) -> None:
    run = orchestra()
    run.create()
    assert due_runs(run.engine, run.settings) == []
    with Session(run.engine) as session:
        old = text("updated_at - interval '6 minutes'")
        session.execute(update(Run).values(updated_at=old))
        session.commit()
    assert due_runs(run.engine, run.settings) == [run.run_id]
    assert due_runs(run.engine, run.settings) == []


def test_only_one_worker_runs_a_run(orchestra: Build) -> None:
    def interfere(request: ModelRequest) -> None:
        with pytest.raises(RunBusy):
            run.runner().execute(run.run_id)

    run = orchestra("", {"storyteller": interfere})
    assert run.start().status == "completed"
    assert len(run.jobs("storyteller")) == 1


def test_cancel_stops_at_the_next_node_boundary(
    orchestra: Build, make_client: Callable[..., TestClient]
) -> None:
    client = make_client()
    sign_up(client)
    created = client.post("/v1/runs", json={"concept": "pendulum"}).json()["run_id"]

    def cancel(request: ModelRequest) -> None:
        assert client.post(f"/v1/runs/{created}/cancel").status_code == 202

    run = orchestra("", {"storyteller": cancel})
    run.run_id = created
    assert run.execute().status == "cancelled"
    # The storyteller call that was under way ended, and nothing followed it.
    assert run.requests[-1].job == "storyteller"
    assert run.events[-1].type == "run.cancelled"
    assert "storyteller" not in run.nodes()
    run.execute()
    assert run.requests[-1].job == "storyteller"


def test_cancel_while_waiting_for_answers(orchestra: Build) -> None:
    run = orchestra("concept_ambiguous")
    run.start()
    with Session(run.engine) as session:
        session.execute(update(Run).where(Run.id == UUID(run.run_id)).values(status="cancelled"))
        session.commit()
    answer_questions(run, example_domain="clocks")
    assert run.execute().status == "cancelled"
    assert run.jobs("storyteller") == []


def test_a_new_run_is_put_in_the_queue(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    sign_up(client)
    run_id = client.post("/v1/runs", json={"concept": "pendulum"}).json()["run_id"]
    queue = client.app.state.limiter.client  # type: ignore[attr-defined]
    [message] = queue.lrange("runs", 0, -1)
    assert "runs.execute" in message
    assert client.get(f"/v1/runs/{run_id}").json()["status"] == "queued"


def test_a_broken_queue_does_not_lose_the_run(
    make_client: Callable[..., TestClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    from kombu.exceptions import OperationalError

    client = make_client()
    sign_up(client)

    def refuse(*_: object, **__: object) -> None:
        raise OperationalError

    monkeypatch.setattr(client.app.state.celery, "send_task", refuse)  # type: ignore[attr-defined]
    assert client.post("/v1/runs", json={"concept": "pendulum"}).status_code == 202
    engine = client.app.state.engine  # type: ignore[attr-defined]
    with Session(engine) as session:
        assert session.scalars(select(Run.status)).all() == ["queued"]
        assert session.scalars(select(RunAnswer)).all() == []
