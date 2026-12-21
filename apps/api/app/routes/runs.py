import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, get_args
from uuid import UUID

from contracts.models.api import ApiErrorBody, RunStatus
from contracts.models.architect import ArchitectQuestion
from contracts.models.common import Contract, Depth
from contracts.models.request import AnswerItem, ConceptRequest, RunCreated
from fastapi import APIRouter, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse
from orchestrator.guards.input_guard import REFUSAL, is_unsafe, normalize
from orchestrator.requests import fit_depth
from pydantic import Field, ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.deps import LearnerDep, LimiterDep, SessionDep, SettingsDep, client_ip, sha256
from app.errors import ApiFailure, not_found
from app.queries import newest_package
from app.queue import enqueue_run
from app.sse import add_event, event_stream
from app.tables import Learner, Package, Run, RunAnswer, RunEventRow

router = APIRouter(prefix="/v1/runs")

# Raise when equal requests should stop sharing a package (see docs/DECISIONS.md).
CACHE_VERSION = 1
CACHE_DAYS = 7
ACTIVE = ("queued", "running", "awaiting_answers")
ADMISSION_LOCK = 1

UNDER_13 = "Creating stories is not available for learners under 13."
RUN_FAILED = ApiErrorBody(code="run_failed", message="This story could not be created.")


class AnswersBody(Contract):
    answers: Annotated[list[AnswerItem], Field(min_length=1, max_length=3)]


def conflict(message: str) -> ApiFailure:
    return ApiFailure(409, ApiErrorBody(code="conflict", message=message))


def invalid(field: str, message: str) -> RequestValidationError:
    return RequestValidationError([{"loc": ("body", field), "msg": message}])


def clean(body: ConceptRequest, learner: Learner) -> ConceptRequest:
    """Normalize the learner's text, then apply the length rules again to the result."""
    values = body.model_dump() | {"learner_id": str(learner.id)}
    for field in ("concept", "prompt"):
        if values[field] is not None:
            try:
                values[field] = normalize(values[field])
            except ValueError as error:
                raise invalid(field, str(error)) from None
    values["prompt"] = values["prompt"] or None
    try:
        return ConceptRequest.model_validate(values)
    except ValidationError as error:
        first = error.errors()[0]
        raise invalid(str(first["loc"][0]), first["msg"]) from None


def canonical_hash(request: ConceptRequest) -> str:
    key = {
        "cache_version": CACHE_VERSION,
        "concept": request.concept.casefold(),
        "depth": request.depth,
        "time_s": request.time_s,
        "cover_nearby": request.cover_nearby,
        "prompt": request.prompt,
    }
    return sha256(json.dumps(key, sort_keys=True))


def cached_run(session: Session, depth: int, digest: str) -> Run | None:
    """The last run for this request, if a learner asking for its concept gets its package."""
    run = session.scalar(
        select(Run)
        .where(
            Run.canonical_hash == digest,
            Run.status == "completed",
            Run.finished_at > datetime.now(UTC) - timedelta(days=CACHE_DAYS),
        )
        .order_by(Run.finished_at.desc())
        .limit(1)
    )
    if run is None or run.concept_id is None:
        return None
    # Another request may have made a newer package for the same concept (docs/DECISIONS.md).
    package = newest_package(session, run.concept_id, depth)
    if package is None or package.status != "completed":
        return None
    if package.package_json["provenance"]["run_id"] != str(run.id):
        return None
    return run


def owned_run(session: Session, run_id: UUID, learner: Learner, *, lock: bool = False) -> Run:
    query = select(Run).where(Run.id == run_id, Run.learner_id == learner.id)
    run = session.scalar(query.with_for_update() if lock else query)
    if run is None:
        raise not_found()
    return run


def run_status(session: Session, run: Run) -> RunStatus:
    available = set(
        session.scalars(select(Package.depth).where(Package.concept_id == run.concept_id))
    )
    return RunStatus.model_validate(
        {
            "run_id": str(run.id),
            "concept_id": str(run.concept_id) if run.concept_id else None,
            "status": run.status,
            "phase": run.phase,
            "progress": run.progress,
            "available_depths": [depth for depth in get_args(Depth) if depth in available],
            "waiting_for": "answers" if run.status == "awaiting_answers" else None,
            "error": RUN_FAILED if run.status == "failed" else None,
            "updated_at": run.updated_at,
        }
    )


def asked_questions(session: Session, run: Run) -> list[ArchitectQuestion]:
    payload = session.scalar(
        select(RunEventRow.payload_json)
        .where(RunEventRow.run_id == run.id, RunEventRow.type == "architect.questions")
        .order_by(RunEventRow.seq.desc())
        .limit(1)
    )
    return [ArchitectQuestion.model_validate(item) for item in (payload or {}).get("questions", [])]


@router.post("", status_code=202, responses={200: {"model": RunStatus}})
def create_run(
    body: ConceptRequest,
    request: Request,
    response: Response,
    learner: LearnerDep,
    session: SessionDep,
    settings: SettingsDep,
    limiter: LimiterDep,
) -> RunCreated | RunStatus:
    if learner.under_13:
        raise ApiFailure(403, ApiErrorBody(code="invalid_request", message=UNDER_13))
    concept_request = clean(body, learner)
    if is_unsafe(concept_request.concept) or is_unsafe(concept_request.prompt or ""):
        raise ApiFailure(422, ApiErrorBody(code="unsafe_content", message=REFUSAL))

    digest = canonical_hash(concept_request)
    depth = fit_depth(concept_request, settings.time_default_s).depth
    if cached := cached_run(session, depth, digest):
        response.status_code = 200
        return run_status(session, cached)

    # One admission at a time, so simultaneous requests cannot all pass the counts below.
    session.execute(text("select pg_advisory_xact_lock(:key)"), {"key": ADMISSION_LOCK})
    counts = select(func.count()).select_from(Run)
    active = session.scalar(counts.where(Run.learner_id == learner.id, Run.status.in_(ACTIVE)))
    if (active or 0) >= settings.rl_active_runs:
        raise conflict("You already have a story in progress.")
    pending = session.scalar(counts.where(Run.status == "queued"))
    if (pending or 0) >= settings.global_pending_run_limit:
        full = ApiErrorBody(code="not_ready", message="The queue is full.", retry_after_s=60)
        raise ApiFailure(503, full)
    limiter.enforce(request, *limiter.new_run(client_ip(request), str(learner.id)))

    run = Run(
        learner_id=learner.id,
        request_json=concept_request.model_dump(),
        canonical_hash=digest,
        status="queued",
        phase="created",
        progress=0,
    )
    session.add(run)
    session.commit()
    enqueue_run(request.app.state.celery, str(run.id))
    url = f"/v1/runs/{run.id}"
    return RunCreated(
        run_id=str(run.id), status="queued", events_url=f"{url}/events", status_url=url
    )


@router.get("/{run_id}")
def get_run(run_id: UUID, learner: LearnerDep, session: SessionDep) -> RunStatus:
    return run_status(session, owned_run(session, run_id, learner))


@router.get("/{run_id}/questions")
def get_questions(
    run_id: UUID, learner: LearnerDep, session: SessionDep
) -> list[ArchitectQuestion]:
    run = owned_run(session, run_id, learner)
    return asked_questions(session, run) if run.status == "awaiting_answers" else []


@router.get("/{run_id}/events")
def get_events(
    run_id: UUID,
    request: Request,
    learner: LearnerDep,
    last_event_id: Annotated[int, Header(ge=0)] = 0,
) -> StreamingResponse:
    engine = request.app.state.engine
    # A session of its own, closed before streaming, so listeners do not hold connections.
    with Session(engine) as session:
        owned_run(session, run_id, learner)
    return StreamingResponse(
        event_stream(engine, run_id, last_event_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/{run_id}/answers", status_code=202)
def submit_answers(
    run_id: UUID,
    body: AnswersBody,
    request: Request,
    learner: LearnerDep,
    session: SessionDep,
    limiter: LimiterDep,
) -> dict[str, bool]:
    limiter.enforce(request, limiter.answers(str(learner.id)))
    run = owned_run(session, run_id, learner, lock=True)
    given = {(item.field, item.value, item.source) for item in body.answers}
    stored = session.scalars(select(RunAnswer).where(RunAnswer.run_id == run.id)).all()
    if stored:
        if {(row.field, row.value, row.source) for row in stored} != given:
            raise conflict("Different answers were already submitted.")
        return {"accepted": True}
    if run.status != "awaiting_answers":
        raise conflict("This run is not waiting for answers.")

    # Answers later reach a model prompt, so only options that were offered are accepted.
    offered = {
        question.field: {option.value for option in question.options}
        for question in asked_questions(session, run)
    }
    if len({item.field for item in body.answers}) != len(body.answers):
        raise invalid("answers", "each question can be answered once")
    if any(item.value not in offered.get(item.field, ()) for item in body.answers):
        raise invalid("answers", "every answer must be one of the offered options")

    session.add_all(RunAnswer(run_id=run.id, **item.model_dump()) for item in body.answers)
    add_event(session, run, "answers.received", {"fields": [item.field for item in body.answers]})
    session.commit()
    enqueue_run(request.app.state.celery, str(run.id))
    return {"accepted": True}


@router.post("/{run_id}/cancel", status_code=202)
def cancel_run(run_id: UUID, learner: LearnerDep, session: SessionDep) -> dict[str, bool]:
    run = owned_run(session, run_id, learner, lock=True)
    if run.status in ACTIVE:
        run.status = run.phase = "cancelled"
        run.finished_at = datetime.now(UTC)
        add_event(session, run, "run.cancelled", {})
        session.commit()
    elif run.status != "cancelled":
        raise conflict("This run has already finished.")
    return {"cancelled": True}
