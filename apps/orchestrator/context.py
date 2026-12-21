"""What a node gets besides the state: the run's settings, records, budget and callers."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.settings import Settings
from contracts.models.common import Provenance
from sqlalchemy import Engine

from orchestrator.budget import Budget
from orchestrator.calls import Caller
from orchestrator.clients.base import Clients
from orchestrator.records import Event, Records
from orchestrator.state import RunError
from orchestrator.store import ObjectStore


@dataclass
class Context:
    settings: Settings
    records: Records
    store: ObjectStore
    budget: Budget
    caller: Caller
    sleep: Callable[[float], None]

    @classmethod
    def build(
        cls,
        run_id: str,
        settings: Settings,
        engine: Engine,
        store: ObjectStore,
        clients: Clients,
        sleep: Callable[[float], None] = time.sleep,
    ) -> "Context":
        records = Records(engine, run_id)
        budget = Budget(settings, records.used_budget())
        caller = Caller(run_id, clients, records, store, budget, sleep)
        return cls(settings, records, store, budget, caller, sleep)


@dataclass
class Node:
    """One execution of one node. It collects what the node reports besides its result."""

    name: str
    context: Context
    events: list[Event] = field(default_factory=list)
    errors: list[RunError] = field(default_factory=list)
    calls: list[Provenance] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)  # added to the node's own event
    final_status: str | None = None

    @property
    def settings(self) -> Settings:
        return self.context.settings

    @property
    def records(self) -> Records:
        return self.context.records

    def call(self, *args: Any, **options: Any) -> Any:
        return self.context.caller.call(*args, log=self.calls, **options)

    def emit(self, kind: str, **payload: Any) -> None:
        self.events.append(Event(kind, payload))

    def error(
        self, code: str, message: str, subject: str | None = None, raw: str | None = None
    ) -> None:
        self.errors.append(
            RunError(
                code=code, node=self.name, message=message, subject=subject, raw_output_hash=raw
            )
        )
