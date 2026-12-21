"""Replays hand-written answers from evals/fixtures (see the README there). No model is called."""

import json
from pathlib import Path
from typing import Any

from app.tables import GlossarySenseRow, GlossaryTerm
from sqlalchemy import Engine
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from orchestrator.clients.base import (
    Clients,
    ModelReply,
    ModelRequest,
    NotConfigured,
    ToolCall,
    TransientError,
)
from orchestrator.store import ObjectStore

FIXTURES = Path(__file__).parents[3] / "evals" / "fixtures"


class FixtureClient:
    """Chooses the answer from the request alone, so a restarted worker gets the same one."""

    def __init__(self, folders: list[Path], store: ObjectStore) -> None:
        self.folders = folders
        self.store = store

    def find(self, request: ModelRequest) -> Path:
        subject = f".{request.subject}" if request.subject else ""
        attempt = f".a{request.attempt}"
        # Most specific first. A scenario folder overrides the folder it is based on.
        names = [request.job + subject + attempt, request.job + attempt]
        names += [request.job + subject, request.job]
        if request.repair:
            names = [f"{name}.repair" for name in names] + names
        for folder in self.folders:
            for name in names:
                if (path := folder / f"{name}.json").exists():
                    return path
        raise NotConfigured(f"no fixture for {request.job}{subject}{attempt}")

    def call(self, request: ModelRequest) -> ModelReply:
        path = self.find(request)
        replies = json.loads(path.read_text(encoding="utf-8"))["replies"]
        # One reply per turn: a reply with tool calls is followed by the next one.
        reply = replies[min(len(request.tool_results), len(replies) - 1)]
        if error := reply.get("transient_error"):
            raise TransientError(error)
        response = reply.get("response", "")
        for field, name in reply.get("artifacts", {}).items():
            data = next(f / name for f in self.folders if (f / name).exists()).read_bytes()
            subject = request.subject or "all"
            key = f"runs/{request.run_id}/{request.job}/{subject}.a{request.attempt}/{name}"
            response[field] = self.store.put(key, data)
        return ModelReply(
            text=response if isinstance(response, str) else json.dumps(response),
            model_version="hand-written-fixture",
            tokens_in=reply.get("tokens_in", 0),
            tokens_out=reply.get("tokens_out", 0),
            latency_ms=reply.get("latency_ms", 0),
            tool_calls=[ToolCall(**call) for call in reply.get("tool_calls", [])],
        )


def fixture_clients(store: ObjectStore, concept: str, scenario: str = "") -> Clients:
    folder = FIXTURES / concept.casefold().replace(" ", "-")
    folders = [folder / "scenarios" / scenario, folder] if scenario else [folder]
    if not all(path.is_dir() for path in folders):
        raise NotConfigured("there are no fixtures for this concept")
    client: Any = FixtureClient(folders, store)
    return Clients(
        llm=client,
        tts=client,
        align=client,
        image=client,
        sandbox=client,
        mermaid=client,
        search=client,
    )


def seed_glossary(engine: Engine) -> None:
    """The glossary entries the fixtures rely on. Creating entries belongs to Phase 6."""
    with Session(engine) as session, session.begin():
        for path in sorted(FIXTURES.glob("*/glossary.json")):
            for entry in json.loads(path.read_text(encoding="utf-8"))["entries"]:
                senses = entry.pop("senses")
                session.execute(insert(GlossaryTerm).values(**entry).on_conflict_do_nothing())
                for sense in senses:
                    row = insert(GlossarySenseRow).values(term_id=entry["term_id"], **sense)
                    session.execute(row.on_conflict_do_nothing())
