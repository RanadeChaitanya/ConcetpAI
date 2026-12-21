"""Runs the orchestrator with fixture clients, on the real Postgres and MinIO."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import UUID

from app.settings import Settings
from app.sse import read_events
from app.tables import ModelCall, Package, Run
from contracts.models.api import RunEvent
from contracts.models.package import ConceptPackage
from orchestrator.clients.base import Client, Clients, ModelReply, ModelRequest, ToolCall
from orchestrator.clients.fixtures import fixture_clients, seed_glossary
from orchestrator.graph import build_graph
from orchestrator.runner import Runner
from orchestrator.store import ObjectStore
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from tests.conftest import ENV_EXAMPLE, REDIS_URL, SLOT

S3 = {"s3_endpoint": "http://127.0.0.1:9000", "s3_bucket": f"test-{SLOT}"}

Answer = Callable[[ModelRequest], ModelReply | None]


def reply(
    content: Any = None, *, tools: list[tuple[str, dict[str, Any]]] | None = None, **used: Any
) -> ModelReply:
    text = content if isinstance(content, str) else json.dumps(content or {})
    calls = [ToolCall(name, args) for name, args in tools or []]
    return ModelReply(text=text, model_version="test", tool_calls=calls, **used)


@dataclass
class SpyClient:
    """Records every request, and answers some of them instead of the fixture."""

    client: Client
    requests: list[ModelRequest]
    answers: dict[str, Answer]

    def call(self, request: ModelRequest) -> ModelReply:
        self.requests.append(request)
        answer = self.answers.get(request.job)
        return (answer and answer(request)) or self.client.call(request)


@dataclass
class Orchestra:
    """One run and everything needed to look at it."""

    engine: Engine
    settings: Settings
    scenario: str = ""
    answers: dict[str, Answer] = field(default_factory=dict)
    requests: list[ModelRequest] = field(default_factory=list)
    slept: list[float] = field(default_factory=list)
    run_id: str = ""

    def __post_init__(self) -> None:
        self.store = ObjectStore(self.settings)
        seed_glossary(self.engine)

    def runner(self) -> Runner:
        def clients(request: Any) -> Clients:
            real = fixture_clients(self.store, request.concept, self.scenario).llm
            spy = SpyClient(real, self.requests, self.answers)
            return Clients(spy, spy, spy, spy, spy, spy, spy)

        return Runner(self.settings, self.engine, self.store, clients, self.slept.append)

    def create(self, **request: Any) -> str:
        run = Run(
            request_json={"concept": "pendulum", **request},
            canonical_hash="test",
            status="queued",
            phase="created",
            progress=0,
        )
        with Session(self.engine) as session:
            session.add(run)
            session.commit()
            self.run_id = str(run.id)
        return self.run_id

    def execute(self) -> Run:
        self.runner().execute(self.run_id)
        return self.run

    def start(self, **request: Any) -> Run:
        self.create(**request)
        return self.execute()

    @property
    def run(self) -> Run:
        with Session(self.engine, expire_on_commit=False) as session:
            run = session.get(Run, UUID(self.run_id))
            assert run is not None
            return run

    @property
    def state(self) -> dict[str, Any]:
        runner = self.runner()
        with runner.checkpointer() as saver:
            context: Any = _Context(self.settings)
            graph = build_graph(context, saver)
            return dict(graph.get_state({"configurable": {"thread_id": self.run_id}}).values)

    @property
    def package(self) -> ConceptPackage:
        with Session(self.engine) as session:
            rows = session.scalars(select(Package.package_json)).all()
        found = [ConceptPackage.model_validate(row) for row in rows]
        return next(p for p in found if p.provenance.run_id == self.run_id)

    @property
    def events(self) -> list[RunEvent]:
        return read_events(self.engine, UUID(self.run_id), 0)[0]

    @property
    def calls(self) -> list[ModelCall]:
        with Session(self.engine, expire_on_commit=False) as session:
            return list(
                session.scalars(select(ModelCall).where(ModelCall.run_id == UUID(self.run_id)))
            )

    def nodes(self) -> list[str]:
        return [str(e.payload["node"]) for e in self.events if e.type == "run.status"]

    def jobs(self, *names: str) -> list[ModelRequest]:
        return [request for request in self.requests if request.job in names]


@dataclass
class _Context:
    """Enough to rebuild the graph for reading its saved state. No node runs."""

    settings: Settings


def make_settings(database_url: str, **changes: Any) -> Settings:
    values = {"database_url": database_url, "redis_url": REDIS_URL, **S3, **changes}
    return Settings(_env_file=ENV_EXAMPLE, **values)


def fixture_reply(orchestra: Orchestra, request: ModelRequest, **changes: Any) -> ModelReply:
    """The recorded answer, with some of its numbers changed."""
    client = fixture_clients(orchestra.store, "pendulum", orchestra.scenario).llm
    return replace(client.call(request), **changes)
