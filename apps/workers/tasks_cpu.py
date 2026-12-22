"""The worker that runs the orchestrator: celery -A workers.tasks_cpu worker --beat"""

import os
from functools import cache
from typing import Any

from app.queue import EXECUTE_RUN, make_celery
from app.settings import Settings
from celery import Task
from celery.signals import worker_init
from contracts.models.request import ConceptRequest
from orchestrator.clients.base import Clients
from orchestrator.clients.fixtures import fixture_clients, seed_glossary
from orchestrator.clients.openai_compatible import standin_clients
from orchestrator.clients.real import real_clients
from orchestrator.runner import RunBusy, Runner, due_runs
from orchestrator.standin import require
from orchestrator.store import ObjectStore
from sqlalchemy import create_engine

SWEEP_S = 30
# Tests choose a set of fixture answers with it. It has no meaning for real clients.
SCENARIO = os.environ.get("FIXTURE_SCENARIO", "")

celery = make_celery(Settings())
celery.conf.beat_schedule = {"sweep": {"task": "runs.sweep", "schedule": SWEEP_S}}


@cache
def runner() -> Runner:
    """Built on first use, so that every worker process has its own connections."""
    settings = Settings()
    if settings.model_clients == "openai_compatible":
        require(settings, os.environ)  # refuse to start, by variable name, before any run
    engine = create_engine(
        settings.database_url.get_secret_value(), pool_pre_ping=True, hide_parameters=True
    )
    store = ObjectStore(settings)

    def clients(request: ConceptRequest) -> Clients:
        if settings.model_clients == "real":
            return real_clients(settings)
        if settings.model_clients == "openai_compatible":
            return standin_clients(settings, store, request.concept)
        return fixture_clients(store, request.concept, SCENARIO)

    return Runner(settings, engine, store, clients)


@worker_init.connect
def prepare(**_: Any) -> None:
    runner().prepare()
    seed_glossary(runner().engine)
    # Child processes must not share this process's connections.
    runner().engine.dispose()
    runner.cache_clear()


@celery.task(name=EXECUTE_RUN, bind=True, max_retries=10)
def execute(self: Task[Any, Any], run_id: str) -> None:
    try:
        runner().execute(run_id)
    except RunBusy as error:
        # For example an answer that arrives while the worker is still saving the question.
        raise self.retry(countdown=2, exc=error) from None


@celery.task(name="runs.sweep")
def sweep() -> None:
    for run_id in due_runs(runner().engine, runner().settings):
        execute.delay(run_id)
