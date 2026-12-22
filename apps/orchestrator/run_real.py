"""Run one concept with the stand-in providers, on synthetic input only.

    python -m orchestrator.run_real pendulum --depth 1 --budget 120

It refuses to start, with exit code 2 and the names of the missing variables, unless every role
has a provider, a model, a URL and a key, and story, maker and review are different families.
It never falls back to fixtures for a chat model. The workers that have no real build yet (speech,
alignment, images, sandbox, search) replay fixtures, and the summary says so.
"""

import argparse
import json
import os
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from uuid import UUID

from app.settings import Settings
from app.sse import read_events
from app.tables import ModelCall, Package, Run
from contracts.models.request import ConceptRequest
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from orchestrator.clients.fixtures import seed_glossary
from orchestrator.clients.openai_compatible import FIXTURE_WORKERS, slug, standin_clients
from orchestrator.records import digest
from orchestrator.runner import Runner
from orchestrator.standin import check
from orchestrator.store import ObjectStore

NOT_CONFIGURED = 2


def standin_settings(load: Callable[[], Settings] = Settings) -> Settings:
    # Synthetic input: questions are answered with their defaults at once.
    update = {"model_clients": "openai_compatible", "answer_timeout_min": 0}
    return load().model_copy(update=update)


def create_run(engine: Engine, request: ConceptRequest) -> str:
    # Its own hash, so the API never serves a stand-in run as a cached answer to a learner.
    request_json = request.model_dump(mode="json")
    run = Run(
        request_json=request_json,
        canonical_hash=f"standin:{digest(request_json)}",
        status="queued",
        phase="created",
        progress=0,
    )
    with Session(engine) as session:
        session.add(run)
        session.commit()
        return str(run.id)


def summarize(engine: Engine, run_id: str) -> dict[str, Any]:
    """What the run report needs, read back from run_events, model_calls and packages."""
    events = read_events(engine, UUID(run_id), 0)[0]
    with Session(engine) as session:
        run = session.get(Run, UUID(run_id))
        assert run is not None
        calls = session.scalars(
            select(ModelCall).where(ModelCall.run_id == run.id).order_by(ModelCall.created_at)
        ).all()
        packages = session.scalars(select(Package.package_json)).all()
    written = [p for p in packages if p.get("provenance", {}).get("run_id") == run_id]
    failed = [e.payload.get("reason") for e in events if e.type == "run.failed"]
    return {
        "run_id": run_id,
        "concept": run.request_json["concept"],
        "depth": run.request_json.get("depth", 1),
        "status": run.status,
        "failure_reason": failed[-1] if failed else None,
        "package_written": any(p.get("depth") == run.request_json.get("depth", 1) for p in written),
        "standin": True,
        "fixture_workers": list(FIXTURE_WORKERS),
        "events": [{"seq": e.seq, "type": e.type, "payload": e.payload} for e in events],
        "calls": [
            {
                "role": call.role,
                "model_id": call.model_id,
                "prompt_version": call.prompt_version,
                "status": call.status,
                "output_hash": call.output_hash,
            }
            for call in calls
        ],
    }


def main(
    argv: list[str] | None = None,
    environ: Mapping[str, str] = os.environ,
    load: Callable[[], Settings] = Settings,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m orchestrator.run_real")
    parser.add_argument("concept")
    parser.add_argument("--depth", type=int, default=1, choices=(1, 2, 3))
    parser.add_argument("--budget", type=int, default=None, help="narration time in seconds")
    args = parser.parse_args(argv)

    settings = standin_settings(load)
    result = check(settings, environ)
    if not result.ok:
        for name in result.missing:
            sys.stderr.write(f"missing: {name}\n")
        for refusal in result.refusals:
            sys.stderr.write(f"refused: {refusal}\n")
        return NOT_CONFIGURED

    request = ConceptRequest(concept=args.concept, depth=args.depth, time_s=args.budget)
    engine = create_engine(
        settings.database_url.get_secret_value(), pool_pre_ping=True, hide_parameters=True
    )
    store = ObjectStore(settings)
    clients = standin_clients(settings, store, request.concept)
    runner = Runner(settings, engine, store, lambda _: clients)
    runner.prepare()
    seed_glossary(engine)
    run_id = create_run(engine, request)
    sys.stderr.write(f"stand-in run {run_id}; fixture workers: {', '.join(FIXTURE_WORKERS)}\n")
    for _ in range(3):  # start, then once more after the default answers
        runner.execute(run_id)
        summary = summarize(engine, run_id)
        if summary["status"] != "awaiting_answers":
            break
    folder = Path(settings.raw_capture_dir) / slug(request.concept)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"run-{run_id}.json"
    path.write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    sys.stderr.write(f"{summary['status']}; summary in {path}\n")
    return 0 if summary["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
