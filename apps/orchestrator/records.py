"""Everything the orchestrator reads from and writes to Postgres, besides its checkpoints.

Every write can be repeated: row ids are derived from what the row is about.
"""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4, uuid5

from app.queries import concept_graph
from app.sse import FINISHED, add_event
from app.tables import (
    Concept,
    GlossarySenseRow,
    GlossaryTerm,
    GraphEdge,
    ModelCall,
    Package,
    Review,
    Run,
    RunAnswer,
    RunEventRow,
    SegmentRow,
    SegmentVersion,
    SimArtifactRow,
    Term,
    TermUsage,
)
from contracts.models.architect import ArchitectQuestion
from contracts.models.common import Contract, Provenance
from contracts.models.graph import ConceptGraph, GraphNeighbor
from contracts.models.package import ConceptPackage
from contracts.models.request import AnswerItem
from contracts.models.simulation import SimArtifact
from contracts.models.story import StoryDraft
from contracts.models.terms import GlossaryEntry, GlossarySense, TermEntry
from sqlalchemy import Engine, case, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from orchestrator.clients.base import ModelReply, ModelRequest
from orchestrator.state import BudgetLedger, RunCancelled, SegmentVersionLog

TOOLS = ("ask_followup", "web_search_tool")


def digest(value: Any) -> str:
    text_ = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return hashlib.sha256(text_.encode()).hexdigest()


@dataclass
class Event:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)


class Records:
    """The rows of one run."""

    def __init__(self, engine: Engine, run_id: str) -> None:
        self.engine = engine
        self.run_id = UUID(run_id)

    def row_id(self, *parts: object) -> UUID:
        return uuid5(self.run_id, ":".join(str(part) for part in parts))

    @contextmanager
    def locked(self) -> Iterator[tuple[Session, Run]]:
        """The run row, locked, or RunCancelled when the run has already ended."""
        with Session(self.engine) as session, session.begin():
            run = session.scalar(select(Run).where(Run.id == self.run_id).with_for_update())
            if run is None or run.status in FINISHED:
                raise RunCancelled
            yield session, run

    def run(self) -> Run | None:
        with Session(self.engine, expire_on_commit=False) as session:
            return session.get(Run, self.run_id)

    # Progress and events

    def start_node(self, phase: str, progress: float) -> None:
        with self.locked() as (_, run):
            run.status = "running"
            run.phase = phase
            run.progress = max(run.progress, progress)

    def add_events(self, key: str, events: list[Event], final_status: str | None = None) -> None:
        """Write the events of a finished node, once, even if the node runs again."""
        with self.locked() as (session, run):
            for index, event in enumerate(events):
                event_id = self.row_id("event", key, index)
                if session.get(RunEventRow, event_id) is None:
                    add_event(session, run, event.kind, event.payload, event_id)
            if final_status:
                run.status = final_status
                run.phase = "completed" if final_status == "completed" else "human_review"
                run.progress = 1
                run.finished_at = datetime.now(UTC)

    def fail(self, reason: str) -> None:
        with self.locked() as (session, run):
            run.status = run.phase = "failed"
            run.finished_at = datetime.now(UTC)
            add_event(session, run, "run.failed", {"reason": reason})

    # Questions and answers

    def wait_for_answers(self, questions: list[ArchitectQuestion]) -> None:
        with self.locked() as (session, run):
            run.status, run.phase = "awaiting_answers", "awaiting_answers"
            event_id = self.row_id("questions")
            if session.get(RunEventRow, event_id) is None:
                payload = {"questions": [question.model_dump() for question in questions]}
                add_event(session, run, "architect.questions", payload, event_id)

    def answers(self) -> list[AnswerItem]:
        with Session(self.engine) as session:
            rows = session.scalars(select(RunAnswer).where(RunAnswer.run_id == self.run_id))
            return [
                AnswerItem.model_validate(
                    {"field": row.field, "value": row.value, "source": row.source}
                )
                for row in rows
            ]

    def apply_timeout(self, timeout: timedelta) -> None:
        """Answer with the defaults once the learner has had `timeout` to reply."""
        with self.locked() as (session, run):
            asked = session.get(RunEventRow, self.row_id("questions"))
            if run.status != "awaiting_answers" or asked is None:
                return
            if session.scalar(select(RunAnswer.id).where(RunAnswer.run_id == run.id).limit(1)):
                return
            if asked.created_at + timeout > datetime.now(UTC):
                return
            questions = [
                ArchitectQuestion.model_validate(item) for item in asked.payload_json["questions"]
            ]
            for question in questions:
                answer = {"field": question.field, "value": question.default}
                session.add(RunAnswer(run_id=run.id, source="timeout", **answer))
            fields = [question.field for question in questions]
            add_event(session, run, "answers.received", {"fields": fields, "source": "timeout"})

    # Audit

    def add_call(
        self,
        request: ModelRequest,
        role: str,
        input_hash: str,
        call_id: str | None,
        reply: ModelReply | None,
    ) -> bool:
        """One audit row per request sent. False when this call was already recorded."""
        status = "transient_error"
        if reply:
            status = "tool_call" if reply.tool_calls else "ok"
        values = {
            "id": self.row_id("call", call_id) if call_id else uuid4(),
            "run_id": self.run_id,
            "role": role,
            "model_id": request.model_id,
            "prompt_version": request.prompt_version,
            "input_hash": input_hash,
            "output_hash": digest(reply.text) if reply else None,
            "tokens_in": reply.tokens_in if reply else None,
            "tokens_out": reply.tokens_out if reply else None,
            "latency_ms": reply.latency_ms if reply else 0,
            "status": status,
        }
        return self.insert_once(ModelCall, values)

    def mark_call_invalid(self, call_id: str) -> None:
        with Session(self.engine) as session, session.begin():
            row = update(ModelCall).where(ModelCall.id == self.row_id("call", call_id))
            session.execute(row.values(status="schema_error"))

    def add_tool_call(self, call_id: str, tool: str, status: str) -> None:
        values = {
            "id": self.row_id("tool", call_id),
            "run_id": self.run_id,
            "role": tool,
            "model_id": "orchestrator",
            "prompt_version": "none",
            "input_hash": digest(call_id),
            "output_hash": None,
            "latency_ms": 0,
            "status": status,
        }
        self.insert_once(ModelCall, values)

    def tool_call_status(self, call_id: str) -> str | None:
        with Session(self.engine) as session:
            row = select(ModelCall.status).where(ModelCall.id == self.row_id("tool", call_id))
            return session.scalar(row)

    def used_budget(self) -> BudgetLedger:
        """What the run has used, from the audit rows: also right after a worker died mid-node."""
        tokens = func.coalesce(func.sum(ModelCall.tokens_out), 0)
        workers = ("tts", "align", "image", "sandbox", "mermaid", "web_search")
        with Session(self.engine) as session:
            rows = session.execute(
                select(
                    ModelCall.role,
                    func.count(),
                    tokens,
                    func.coalesce(func.sum(ModelCall.latency_ms), 0),
                    func.count(case((ModelCall.status == "allowed", 1))),
                )
                .where(ModelCall.run_id == self.run_id)
                .group_by(ModelCall.role)
            ).all()
        ledger = BudgetLedger()
        for role, count, tokens_out, latency_ms, allowed in rows:
            if role in workers:
                ledger.worker_gpu_s += float(latency_ms) / 1000
            else:
                ledger.tokens_out += int(tokens_out)
            if role == "storyteller":
                ledger.story_tokens = int(tokens_out)
            elif role == "reviewer":
                ledger.reviewer_calls = count
            elif role == TOOLS[0]:
                ledger.followups = allowed
            elif role == TOOLS[1]:
                ledger.searches = allowed
        return ledger

    def insert_once(self, table: type[Any], values: dict[str, Any]) -> bool:
        with Session(self.engine) as session, session.begin():
            row = insert(table).values(**values).on_conflict_do_nothing()
            return session.scalar(row.returning(table.id)) is not None

    def add_review(
        self, job: str, subject: str, verdict: str, payload: Contract, provenance: Provenance
    ) -> None:
        values = {
            "id": self.row_id("review", job, subject, provenance.input_hash),
            "run_id": self.run_id,
            "job": job,
            "subject_id": subject,
            "verdict": verdict,
            "payload_json": payload.model_dump(mode="json"),
            "provenance_json": provenance.model_dump(mode="json"),
        }
        self.insert_once(Review, values)

    # Glossary and graph

    def glossary(self) -> list[GlossaryEntry]:
        # shortcut: reads the whole glossary, search in SQL when it outgrows a few hundred terms.
        with Session(self.engine) as session:
            senses: dict[str, list[GlossarySense]] = {}
            for row in session.scalars(
                select(GlossarySenseRow).order_by(GlossarySenseRow.sense_id)
            ):
                sense = GlossarySense(
                    sense_id=row.sense_id,
                    label=row.label,
                    definition=row.definition,
                    domains=row.domains,
                )
                senses.setdefault(row.term_id, []).append(sense)
            terms = session.scalars(select(GlossaryTerm).order_by(GlossaryTerm.term_id))
            return [
                GlossaryEntry(
                    term_id=term.term_id,
                    label=term.label,
                    domain=term.domain,
                    senses=senses.get(term.term_id, []),
                    aliases=term.aliases,
                )
                for term in terms
            ]

    def neighbors(self, slug: str, limit: int = 5) -> list[GraphNeighbor]:
        with Session(self.engine) as session:
            source = select(Concept.id).where(Concept.slug == slug)
            rows = session.execute(
                select(Concept.id, Concept.title, Concept.summary, GraphEdge.relation)
                .join(GraphEdge, GraphEdge.to_concept_id == Concept.id)
                .where(GraphEdge.from_concept_id.in_(source), GraphEdge.status == "approved")
                .order_by(Concept.title)
                .limit(limit)
            )
            return [
                GraphNeighbor(
                    concept_id=str(id_), title=title, one_line_summary=summary, relation=relation
                )
                for id_, title, summary, relation in rows
            ]

    def graph(self, concept_id: UUID) -> ConceptGraph:
        with Session(self.engine) as session:
            return concept_graph(session, concept_id)

    # Results

    def concept_id(self, slug: str, domain: str, title: str, summary: str) -> UUID:
        """The concept with this name and domain, created as a draft when it is new."""
        values = {"slug": slug, "domain": domain, "title": title, "summary": summary}
        with Session(self.engine) as session, session.begin():
            row = insert(Concept).values(id=uuid4(), status="draft", **values)
            session.execute(row.on_conflict_do_nothing(index_elements=["slug", "domain"]))
            found = session.scalar(
                select(Concept.id).where(Concept.slug == slug, Concept.domain == domain)
            )
            assert found is not None
            session.execute(update(Run).where(Run.id == self.run_id).values(concept_id=found))
            return found

    def save_results(
        self,
        package: ConceptPackage,
        story: StoryDraft,
        attempts: dict[str, int],
        versions: list[SegmentVersionLog],
        terms: dict[str, TermEntry],
        sims: dict[str, SimArtifact],
    ) -> ConceptPackage:
        """Store the package and its rows in one transaction. The first saved package wins."""
        concept_id = UUID(package.concept_id)
        package_id = self.row_id("package", package.depth)
        with self.locked() as (session, _):
            # Locks the concept, so two runs of one concept cannot take the same version.
            concept = session.scalar(
                select(Concept).where(Concept.id == concept_id).with_for_update()
            )
            assert concept is not None
            if saved := session.get(Package, package_id):
                return ConceptPackage.model_validate(saved.package_json)
            count = session.scalar(
                select(func.count())
                .select_from(Package)
                .where(Package.concept_id == concept_id, Package.depth == package.depth)
            )
            package = package.model_copy(update={"version": f"1.{count}.0"})
            if package.status == "completed":
                concept.status = "published"
            elif concept.status == "draft":
                concept.status = "in_review"

            final = {segment.segment_id: segment.status for segment in package.segments}
            for segment in story.segments:
                session.add(
                    SegmentRow(
                        id=self.row_id("segment", story.depth, segment.segment_id),
                        run_id=self.run_id,
                        concept_id=concept_id,
                        depth=story.depth,
                        segment_id=segment.segment_id,
                        narration=segment.narration,
                        word_count=segment.word_count,
                        status=final[segment.segment_id],
                        attempts=attempts[segment.segment_id],
                        equation_latex=segment.equation.latex if segment.equation else None,
                        visual_kind=segment.visual.kind,
                        visual_spec=segment.visual.spec,
                        visual_alt_text=segment.visual.alt_text,
                        animation_kind=segment.animation.kind,
                        animation_intent=segment.animation.intent,
                        animation_claims=segment.animation.claims_shown,
                    )
                )
            session.flush()
            for version in versions:
                session.add(
                    SegmentVersion(
                        segment_row_id=self.row_id("segment", story.depth, version.segment_id),
                        **version.model_dump(exclude={"segment_id"}),
                    )
                )
            for sim in sims.values():
                session.add(
                    SimArtifactRow(
                        run_id=self.run_id,
                        segment_id=sim.segment_id,
                        sim_id=sim.sim_id,
                        status=sim.status,
                        attempts=sim.attempts,
                        spec_json=sim.spec and sim.spec.model_dump(mode="json"),
                        report_json=sim.report and sim.report.model_dump(mode="json"),
                        object_uri=sim.object_uri,
                        fallback_uri=sim.fallback_visual_uri,
                    )
                )
            for entry in terms.values():
                # Two concepts may write the same term at once.
                key = {"key": f"term:{entry.term_id}"}
                session.execute(text("select pg_advisory_xact_lock(hashtext(:key))"), key)
                last = session.scalar(
                    select(func.max(Term.version)).where(
                        Term.term_id == entry.term_id, Term.sense_id == entry.sense_id
                    )
                )
                session.add(
                    Term(
                        term_id=entry.term_id,
                        sense_id=entry.sense_id,
                        gloss=entry.gloss,
                        definition_script=entry.definition_script,
                        audio_uri=entry.audio_uri,
                        duration_s=entry.duration_s,
                        status=entry.status,
                        version=(last or 0) + 1,
                    )
                )
            for term_id, segment_id in first_uses(story).items():
                values = {"id": uuid4(), "term_id": term_id, "segment_id": segment_id}
                values |= {"concept_id": concept_id, "depth": story.depth}
                session.execute(insert(TermUsage).values(**values).on_conflict_do_nothing())
            session.add(
                Package(
                    id=package_id,
                    concept_id=concept_id,
                    depth=package.depth,
                    version=package.version,
                    status=package.status,
                    duration_s=package.duration_s,
                    package_json=package.model_dump(mode="json"),
                    audio_uri=package.audio_url,
                )
            )
        return package


def first_uses(story: StoryDraft) -> dict[str, str]:
    """Each term with the segment that introduces it, in story order."""
    uses: dict[str, str] = {}
    for segment in story.segments:
        for term_id in segment.terms_introduced:
            uses.setdefault(term_id, segment.segment_id)
    return uses
