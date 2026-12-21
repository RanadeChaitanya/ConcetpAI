from typing import Annotated, Any
from uuid import UUID

from contracts.models.api import ApiErrorBody, ConceptSummary, ProgressUpdate
from contracts.models.common import Contract
from contracts.models.graph import ConceptGraph, GraphLink
from contracts.models.package import ConceptPackage
from contracts.models.terms import TermListItem
from fastapi import APIRouter, Header, Path, Query, Response
from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.deps import LearnerDep, SessionDep, SettingsDep
from app.errors import ApiFailure, not_found
from app.routes.runs import ACTIVE, conflict
from app.settings import Settings
from app.tables import Concept, GlossaryTerm, GraphEdge, Package, Progress, Run, Term

router = APIRouter(prefix="/v1")


class TermList(Contract):
    terms: list[TermListItem]


class PublicTerm(Contract):
    term_id: str
    sense_id: str
    label: str
    gloss: str
    audio_url: str | None
    duration_s: float | None


def get_concept(session: Session, concept_id: UUID) -> Concept:
    concept = session.get(Concept, concept_id)
    if concept is None:
        raise not_found()
    return concept


def latest_package(session: Session, concept_id: UUID, depth: int) -> Package:
    get_concept(session, concept_id)
    package = session.scalar(
        select(Package)
        .where(Package.concept_id == concept_id, Package.depth == depth)
        .order_by(Package.created_at.desc())
        .limit(1)
    )
    if package:
        return package
    # One run creates every depth, so any active run for the concept will deliver this one.
    generating = exists().where(Run.concept_id == concept_id, Run.status.in_(ACTIVE))
    if session.scalar(select(generating)):
        raise ApiFailure(409, ApiErrorBody(code="not_ready", message="Still generating."))
    raise not_found()


@router.get("/concepts/{concept_id}")
def read_concept(concept_id: UUID, _: LearnerDep, session: SessionDep) -> ConceptSummary:
    concept = get_concept(session, concept_id)
    rows = session.execute(
        select(Package.depth, Package.duration_s)
        .where(Package.concept_id == concept_id)
        .order_by(Package.created_at)  # later versions overwrite earlier ones below
    )
    durations: dict[int, float] = {depth: duration for depth, duration in rows}
    return ConceptSummary.model_validate(
        {
            "concept_id": str(concept.id),
            "title": concept.title,
            "summary": concept.summary,
            "domain": concept.domain,
            "available_depths": sorted(durations),
            "default_depth": min(durations, default=1),
            "duration_by_depth": durations,
            "status": concept.status,
            "updated_at": concept.updated_at,
        }
    )


@router.get("/concepts/{concept_id}/packages/{depth}", response_model=ConceptPackage)
def read_package(
    concept_id: UUID,
    depth: Annotated[int, Path(ge=1, le=3)],
    _: LearnerDep,
    session: SessionDep,
    response: Response,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Any:
    package = latest_package(session, concept_id, depth)
    etag = f'"{package.version}"'
    known = {tag.strip().removeprefix("W/") for tag in (if_none_match or "").split(",")}
    if etag in known:
        return Response(status_code=304, headers={"ETag": etag})
    response.headers["ETag"] = etag
    return ConceptPackage.model_validate(package.package_json)


@router.get("/concepts/{concept_id}/terms")
def read_concept_terms(
    concept_id: UUID,
    _: LearnerDep,
    session: SessionDep,
    depth: Annotated[int, Query(ge=1, le=3)] = 1,
) -> TermList:
    # From the package, which fixes the sense of each term; term_usages does not record it.
    package = latest_package(session, concept_id, depth)
    return TermList(terms=ConceptPackage.model_validate(package.package_json).terms)


@router.get("/terms/{term_id}")
def read_term(
    term_id: str, _: LearnerDep, session: SessionDep, sense_id: str | None = None
) -> PublicTerm:
    query = (
        select(Term, GlossaryTerm.label)
        .join(GlossaryTerm, GlossaryTerm.term_id == Term.term_id)
        .where(Term.term_id == term_id, Term.status == "passed")
        .order_by(Term.version.desc())
    )
    rows = session.execute(query.where(Term.sense_id == sense_id) if sense_id else query).all()
    if not rows:
        raise not_found()
    if len({term.sense_id for term, _label in rows}) > 1:
        raise conflict("This term has several senses. Choose one with sense_id.")
    term, label = rows[0]
    return PublicTerm(
        term_id=term.term_id,
        sense_id=term.sense_id,
        label=label,
        gloss=term.gloss,
        audio_url=term.audio_uri,
        duration_s=term.duration_s,
    )


@router.get("/concepts/{concept_id}/graph")
def read_graph(concept_id: UUID, _: LearnerDep, session: SessionDep) -> ConceptGraph:
    get_concept(session, concept_id)
    rows = session.execute(
        select(GraphEdge.relation, Concept.id, Concept.title)
        .join(Concept, Concept.id == GraphEdge.to_concept_id)
        .where(GraphEdge.from_concept_id == concept_id, GraphEdge.status == "approved")
        .order_by(Concept.title)
    )
    links = [
        GraphLink.model_validate({"concept_id": str(id_), "title": title, "relation": relation})
        for relation, id_, title in rows
    ]
    return ConceptGraph(
        concept_id=str(concept_id),
        prerequisites=[link for link in links if link.relation == "requires"],
        follow_ups=[link for link in links if link.relation != "requires"],
    )


@router.get("/catalog")
def read_catalog(_: LearnerDep) -> dict[str, Any]:
    # shortcut: always empty, query the concepts table once Phase 9 publishes packages.
    return {"items": [], "next_cursor": None}


def require_progress(settings: Settings) -> None:
    if not settings.progress_enabled:
        raise not_found()


@router.post("/progress", status_code=204)
def save_progress(
    body: ProgressUpdate, learner: LearnerDep, session: SessionDep, settings: SettingsDep
) -> None:
    require_progress(settings)
    try:
        concept = get_concept(session, UUID(body.concept_id))
    except ValueError:
        raise not_found() from None
    session.execute(
        insert(Progress)
        .values(**body.model_dump() | {"learner_id": learner.id, "concept_id": concept.id})
        .on_conflict_do_update(
            index_elements=["learner_id", "concept_id", "depth"],
            set_={
                "position_s": body.position_s,
                "completed": body.completed,
                "terms_reviewed": body.terms_reviewed,
                "updated_at": func.now(),
            },
        )
    )
    session.commit()


@router.get("/progress/{concept_id}")
def read_progress(
    concept_id: UUID, learner: LearnerDep, session: SessionDep, settings: SettingsDep
) -> ProgressUpdate:
    require_progress(settings)
    row = session.scalar(
        select(Progress)
        .where(Progress.learner_id == learner.id, Progress.concept_id == concept_id)
        .order_by(Progress.updated_at.desc())
        .limit(1)
    )
    if row is None:
        raise not_found()
    return ProgressUpdate.model_validate(
        {
            "concept_id": str(row.concept_id),
            "depth": row.depth,
            "position_s": row.position_s,
            "completed": row.completed,
            "terms_reviewed": row.terms_reviewed,
        }
    )
