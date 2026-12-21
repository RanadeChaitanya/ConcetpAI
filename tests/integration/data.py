"""Rows the orchestrator will write from Phase 3 on; until then the tests write them."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from app.tables import Concept, Package, Run, RunEventRow
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from tests.contracts.samples import SAMPLES

QUESTION = SAMPLES["ArchitectQuestion"]


def database(client: TestClient) -> Session:
    return Session(client.app.state.engine, expire_on_commit=False)  # type: ignore[attr-defined]


def add(client: TestClient, *rows: Any) -> None:
    with database(client) as session:
        for row in rows:
            session.add(row)
            session.flush()  # keep the given order, so foreign keys resolve
        session.commit()


def set_run(client: TestClient, run_id: str, **values: Any) -> None:
    with database(client) as session:
        session.execute(update(Run).where(Run.id == UUID(run_id)).values(**values))
        session.commit()


def add_events(client: TestClient, run_id: str, *events: tuple[int, str, dict[str, Any]]) -> None:
    rows = [
        RunEventRow(run_id=UUID(run_id), seq=seq, type=kind, payload_json=payload)
        for seq, kind, payload in events
    ]
    add(client, *rows)


def add_concept(client: TestClient, slug: str = "orbit") -> UUID:
    concept = Concept(
        slug=slug, title=slug.title(), domain="mechanics", summary="Falling.", status="published"
    )
    add(client, concept)
    return concept.id


def add_package(
    client: TestClient, concept_id: UUID, depth: int = 1, run_id: str = "", **values: Any
) -> None:
    provenance = SAMPLES["PackageProvenance"] | {"run_id": run_id}
    values = {"provenance": provenance, **values}
    content = {**SAMPLES["ConceptPackage"], "concept_id": str(concept_id), "depth": depth, **values}
    package = Package(
        concept_id=concept_id,
        depth=depth,
        version=content["version"],
        status=content["status"],
        duration_s=content["duration_s"],
        package_json=content,
        audio_uri=content["audio_url"],
    )
    add(client, package)


def finish(client: TestClient, run_id: str, concept_id: UUID, days_ago: int = 0) -> None:
    done = datetime.now(UTC) - timedelta(days=days_ago)
    set_run(client, run_id, status="completed", concept_id=concept_id, finished_at=done)
