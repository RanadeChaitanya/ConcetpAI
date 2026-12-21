"""A whole run through the real model client. A stand-in server returns the fixture answers."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from orchestrator.calls import JOBS
from orchestrator.clients.base import Client, Clients, ModelReply, ModelRequest
from orchestrator.clients.fixtures import fixture_clients
from orchestrator.clients.llm import LlmClient
from orchestrator.runner import Runner

from tests.integration.orchestration import Orchestra
from tests.llm_server import Server, serve


@dataclass
class ThroughTheServer:
    server: Server
    fixtures: Client
    llm: LlmClient

    def call(self, request: ModelRequest) -> ModelReply:
        self.server.message = {"content": self.fixtures.call(request).text}
        return self.llm.call(request)


def test_a_run_through_the_model_client(orchestra: Callable[..., Orchestra]) -> None:
    with serve() as server:
        urls = {f"model_{role}_url": server.url for role in ("story", "maker", "review", "small")}
        # One call at a time: the server holds one answer.
        run = orchestra(gpu_concurrency=1, **urls)
        settings = run.settings

        def clients(request: Any) -> Clients:
            fixtures = fixture_clients(run.store, request.concept)
            llm = ThroughTheServer(server, fixtures.llm, LlmClient(settings))
            return replace(fixtures, llm=llm)

        run.create(prompt="playground examples please")
        Runner(settings, run.engine, run.store, clients, run.slept.append).execute(run.run_id)

    assert run.run.status == "completed"
    revisions = {
        getattr(settings, f"model_{role}_id"): getattr(settings, f"model_{role}_revision")
        for role in ("story", "maker", "review", "small")
    }
    models = run.package.provenance.models
    recorded = {m["model_id"]: m["model_version"] for m in models if m["model_id"] in revisions}
    assert recorded == revisions
    used = {job.role for job in JOBS.values() if job.is_llm}
    assert used <= {call.role for call in run.calls}
    assert all(call.status == "ok" for call in run.calls)
    assert {body["model"] for body in server.bodies} == {f"{k}@{v}" for k, v in revisions.items()}
