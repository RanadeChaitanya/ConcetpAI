import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

from contracts.models.api import RunEvent
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.tables import Run, RunEventRow

POLL_S = 1.0
HEARTBEAT_S = 15.0
FINISHED = ("completed", "completed_with_review", "failed", "cancelled")


def add_event(
    session: Session, run: Run, kind: str, payload: dict[str, Any], event_id: UUID | None = None
) -> None:
    """The caller holds the lock on the run row, so sequence numbers cannot collide."""
    last = session.scalar(select(func.max(RunEventRow.seq)).where(RunEventRow.run_id == run.id))
    session.add(
        RunEventRow(
            id=event_id or uuid4(),
            run_id=run.id,
            seq=(last or 0) + 1,
            type=kind,
            payload_json=payload,
        )
    )
    session.flush()


def read_events(engine: Engine, run_id: UUID, after: int) -> tuple[list[RunEvent], bool]:
    """Events after a sequence number, and whether the run has finished."""
    with Session(engine) as session:
        # Status first: an event written along with the final status is then never missed.
        finished = session.scalar(select(Run.status).where(Run.id == run_id)) in FINISHED
        rows = session.scalars(
            select(RunEventRow)
            .where(RunEventRow.run_id == run_id, RunEventRow.seq > after)
            .order_by(RunEventRow.seq)
        )
        events = [
            RunEvent.model_validate(
                {
                    "run_id": str(run_id),
                    "seq": row.seq,
                    "type": row.type,
                    "payload": row.payload_json,
                    "created_at": row.created_at,
                }
            )
            for row in rows
        ]
    return events, finished


async def event_stream(engine: Engine, run_id: UUID, after: int) -> AsyncIterator[str]:
    """Replay events after `after`, then follow new ones until the run has finished."""
    loop = asyncio.get_running_loop()
    last_sent = loop.time()
    while True:
        # shortcut: polls once a second per listener, use Redis pub/sub when listeners grow.
        events, finished = await run_in_threadpool(read_events, engine, run_id, after)
        for event in events:
            yield f"id: {event.seq}\ndata: {event.model_dump_json()}\n\n"
            after = event.seq
            last_sent = loop.time()
        if finished:
            return
        if loop.time() - last_sent >= HEARTBEAT_S:
            yield ": heartbeat\n\n"
            last_sent = loop.time()
        await asyncio.sleep(POLL_S)
