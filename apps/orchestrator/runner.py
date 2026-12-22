"""Moves one run forward: start it, resume it after a wait or a crash, and end it."""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from traceback import format_tb
from typing import Any
from uuid import UUID

import structlog
from app.settings import Settings
from app.sse import FINISHED
from app.tables import Run, RunAnswer, RunEventRow
from contracts.models.request import ConceptRequest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg import Connection
from psycopg.rows import dict_row
from sqlalchemy import Engine, exists, func, make_url, or_, select, text, update
from sqlalchemy.orm import Session

from orchestrator.clients.base import Clients, NotConfigured, RateLimited, TransientError
from orchestrator.context import Context
from orchestrator.graph import build_graph, initial_state, serializer
from orchestrator.guards.isolation import IsolationViolation
from orchestrator.records import Records
from orchestrator.state import RunCancelled, RunFailed
from orchestrator.store import ObjectStore

# Far above the longest valid path, which revises twice and speaks one segment again.
MAX_STEPS = 60

# A run that has not moved for this long has lost its worker or its message.
STALLED_S = 300

log = structlog.get_logger()


class RunBusy(Exception):
    """Another worker is running this run right now."""


@dataclass
class Runner:
    settings: Settings
    engine: Engine
    store: ObjectStore
    clients: Callable[[ConceptRequest], Clients]
    sleep: Callable[[float], None] | None = None

    @contextmanager
    def checkpointer(self) -> Iterator[PostgresSaver]:
        url = make_url(self.settings.database_url.get_secret_value())
        dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
        with Connection.connect(
            dsn, autocommit=True, prepare_threshold=0, row_factory=dict_row
        ) as connection:
            yield PostgresSaver(connection, serde=serializer())

    def prepare(self) -> None:
        with self.checkpointer() as saver:
            saver.setup()
        self.store.prepare()

    @contextmanager
    def lock(self, run_id: UUID) -> Iterator[None]:
        """One worker per run. Postgres drops the lock if the worker dies."""
        key = {"key": int.from_bytes(run_id.bytes[:8], signed=True)}
        with self.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            if not connection.scalar(text("select pg_try_advisory_lock(:key)"), key):
                raise RunBusy
            try:
                yield
            finally:
                connection.execute(text("select pg_advisory_unlock(:key)"), key)

    def execute(self, run_id: str) -> None:
        """Run until the run ends or waits for the learner. Safe to call at any time."""
        with self.lock(UUID(run_id)):
            records = Records(self.engine, run_id)
            run = records.run()
            if run is None or run.status in FINISHED:
                return
            try:
                if run.status == "awaiting_answers":
                    records.apply_timeout(timedelta(minutes=self.settings.answer_timeout_min))
                self.advance_with_pauses(run_id, run.learner_id, ConceptRequest(**run.request_json))
            except RunCancelled:
                log.info("run_cancelled", run_id=run_id)
            except RunFailed as error:
                self.fail(records, run_id, error.reason)
            except IsolationViolation:
                self.fail(records, run_id, "isolation_violation")
            except TransientError:
                self.fail(records, run_id, "model_unavailable")
            except NotConfigured:
                self.fail(records, run_id, "not_configured")
            except Exception as error:
                # Without the message, which can hold learner or story text.
                trace = "".join(format_tb(error.__traceback__))
                log.error("run_crashed", run_id=run_id, error=type(error).__name__, trace=trace)
                self.fail(records, run_id, "internal")

    def advance_with_pauses(
        self, run_id: str, learner_id: UUID | None, request: ConceptRequest
    ) -> None:
        """A rate-limited provider pauses the run. It resumes after its last finished node."""
        clients = self.clients(request)  # one set per run, so the client's call cap holds
        for pause in range(self.settings.rate_limit_max_pauses + 1):
            try:
                self.advance(run_id, learner_id, request, clients)
                return
            except RateLimited as error:
                if pause == self.settings.rate_limit_max_pauses:
                    raise TransientError("still rate limited") from error
                log.warning("run_paused", run_id=run_id, wait_s=error.wait_s, pause=pause + 1)
                (self.sleep or time.sleep)(error.wait_s)

    def advance(
        self, run_id: str, learner_id: UUID | None, request: ConceptRequest, clients: Clients
    ) -> None:
        options = {"sleep": self.sleep} if self.sleep else {}
        context = Context.build(run_id, self.settings, self.engine, self.store, clients, **options)
        config: RunnableConfig = {
            "configurable": {"thread_id": run_id},
            "recursion_limit": MAX_STEPS,
            "max_concurrency": self.settings.gpu_concurrency,
        }
        with self.checkpointer() as saver:
            graph = build_graph(context, saver)
            snapshot = graph.get_state(config)
            start: Any = None  # goes on after the last finished node
            if not snapshot.created_at:
                start = initial_state(run_id, str(learner_id) if learner_id else None, request)
            elif snapshot.interrupts:
                if not context.records.answers():
                    return
                start = Command(resume=True)
            # Sync: a node's result is stored before the next node starts.
            graph.invoke(start, config, durability="sync")

    def fail(self, records: Records, run_id: str, reason: str) -> None:
        log.warning("run_failed", run_id=run_id, reason=reason)
        try:
            records.fail(reason)
        except RunCancelled:
            log.info("run_cancelled", run_id=run_id)


def due_runs(engine: Engine, settings: Settings) -> list[str]:
    """Runs somebody has to continue: answered, out of time to answer, or stalled."""
    now = func.now()
    answered = exists().where(RunAnswer.run_id == Run.id)
    expired = exists().where(
        RunEventRow.run_id == Run.id,
        RunEventRow.type == "architect.questions",
        RunEventRow.created_at <= now - timedelta(minutes=settings.answer_timeout_min),
    )
    stalled = Run.updated_at < now - timedelta(seconds=STALLED_S)
    with Session(engine) as session, session.begin():
        waiting = session.scalars(
            select(Run.id).where(Run.status == "awaiting_answers", or_(answered, expired))
        )
        # Touching the row spaces out the attempts, so a full queue is not flooded.
        lost = session.scalars(
            update(Run)
            .where(Run.status.in_(("queued", "running")), stalled)
            .values(updated_at=now)
            .returning(Run.id)
        )
        return [str(run_id) for run_id in (*waiting, *lost)]
