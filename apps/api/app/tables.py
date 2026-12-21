"""Database tables (spec section 11). The contracts validate values; this file only stores them."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Id = Annotated[UUID, mapped_column(primary_key=True, default=uuid4)]
CreatedAt = Annotated[datetime, mapped_column(server_default=func.now())]
Json = dict[str, Any]


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text,
        datetime: DateTime(timezone=True),
        Json: JSONB,
        list[str]: ARRAY(Text),
    }


class Learner(Base):
    __tablename__ = "learners"
    id: Mapped[Id]
    token_hash: Mapped[str] = mapped_column(unique=True)
    under_13: Mapped[bool]
    created_at: Mapped[CreatedAt]


class Concept(Base):
    __tablename__ = "concepts"
    __table_args__ = (UniqueConstraint("slug", "domain"),)
    id: Mapped[Id]
    slug: Mapped[str]
    title: Mapped[str]
    domain: Mapped[str]
    summary: Mapped[str]
    status: Mapped[str]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[Id]
    learner_id: Mapped[UUID | None] = mapped_column(ForeignKey("learners.id"))
    concept_id: Mapped[UUID | None] = mapped_column(ForeignKey("concepts.id"))
    request_json: Mapped[Json]
    canonical_hash: Mapped[str] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(index=True)
    phase: Mapped[str]
    progress: Mapped[float]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
    finished_at: Mapped[datetime | None]


Index("ix_runs_learner_id_created_at", Run.learner_id, Run.created_at.desc())


class RunAnswer(Base):
    __tablename__ = "run_answers"
    __table_args__ = (UniqueConstraint("run_id", "field"),)
    id: Mapped[Id]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    field: Mapped[str]
    value: Mapped[str]
    source: Mapped[str]
    created_at: Mapped[CreatedAt]


class RunEventRow(Base):
    __tablename__ = "run_events"
    __table_args__ = (UniqueConstraint("run_id", "seq"),)
    id: Mapped[Id]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    seq: Mapped[int]
    type: Mapped[str]
    payload_json: Mapped[Json]
    created_at: Mapped[CreatedAt]


class SegmentRow(Base):
    __tablename__ = "segments"
    __table_args__ = (UniqueConstraint("run_id", "depth", "segment_id"),)
    id: Mapped[Id]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    concept_id: Mapped[UUID | None] = mapped_column(ForeignKey("concepts.id"))
    depth: Mapped[int]
    segment_id: Mapped[str]
    narration: Mapped[str]
    word_count: Mapped[int]
    status: Mapped[str]
    attempts: Mapped[int]
    equation_latex: Mapped[str | None]
    visual_kind: Mapped[str]
    visual_spec: Mapped[str]
    visual_alt_text: Mapped[str]
    animation_kind: Mapped[str]
    animation_intent: Mapped[str | None]
    animation_claims: Mapped[list[str]]
    created_at: Mapped[CreatedAt]


class SegmentVersion(Base):
    __tablename__ = "segment_versions"
    __table_args__ = (UniqueConstraint("segment_row_id", "version"),)
    id: Mapped[Id]
    segment_row_id: Mapped[UUID] = mapped_column(ForeignKey("segments.id"))
    version: Mapped[int]
    narration: Mapped[str]
    prompt_version: Mapped[str]
    input_hash: Mapped[str]
    created_at: Mapped[CreatedAt]


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[Id]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    job: Mapped[str]
    subject_id: Mapped[str]
    verdict: Mapped[str]
    payload_json: Mapped[Json]
    provenance_json: Mapped[Json]
    created_at: Mapped[CreatedAt]


class SimArtifactRow(Base):
    __tablename__ = "sim_artifacts"
    id: Mapped[Id]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    segment_id: Mapped[str]
    sim_id: Mapped[str]
    status: Mapped[str]
    attempts: Mapped[int]
    spec_json: Mapped[Json | None]
    report_json: Mapped[Json | None]
    object_uri: Mapped[str | None]
    fallback_uri: Mapped[str | None]
    created_at: Mapped[CreatedAt]


class GlossaryTerm(Base):
    __tablename__ = "glossary_terms"
    __table_args__ = (CheckConstraint("term_id ~ '^[a-z0-9-]+$'", name="term_id_format"),)
    term_id: Mapped[str] = mapped_column(primary_key=True)
    label: Mapped[str]
    domain: Mapped[str]
    aliases: Mapped[list[str]]
    created_at: Mapped[CreatedAt]


class GlossarySenseRow(Base):
    __tablename__ = "glossary_senses"
    sense_id: Mapped[str] = mapped_column(primary_key=True)
    term_id: Mapped[str] = mapped_column(ForeignKey("glossary_terms.term_id"), index=True)
    label: Mapped[str]
    definition: Mapped[str]
    domains: Mapped[list[str]]


class Term(Base):
    __tablename__ = "terms"
    __table_args__ = (UniqueConstraint("term_id", "sense_id", "version"),)
    id: Mapped[Id]
    term_id: Mapped[str] = mapped_column(ForeignKey("glossary_terms.term_id"))
    sense_id: Mapped[str] = mapped_column(ForeignKey("glossary_senses.sense_id"))
    gloss: Mapped[str]
    definition_script: Mapped[str]
    audio_uri: Mapped[str | None]
    duration_s: Mapped[float | None]
    status: Mapped[str]
    version: Mapped[int]


class TermUsage(Base):
    __tablename__ = "term_usages"
    __table_args__ = (UniqueConstraint("term_id", "concept_id", "depth"),)
    id: Mapped[Id]
    term_id: Mapped[str] = mapped_column(ForeignKey("glossary_terms.term_id"))
    concept_id: Mapped[UUID] = mapped_column(ForeignKey("concepts.id"))
    depth: Mapped[int]
    segment_id: Mapped[str]


class GraphEdge(Base):
    __tablename__ = "graph_edges"
    __table_args__ = (
        Index("ix_graph_edges_from_concept_id_relation", "from_concept_id", "relation"),
    )
    id: Mapped[Id]
    from_concept_id: Mapped[UUID] = mapped_column(ForeignKey("concepts.id"))
    to_concept_id: Mapped[UUID] = mapped_column(ForeignKey("concepts.id"))
    relation: Mapped[str]
    status: Mapped[str]


class Package(Base):
    __tablename__ = "packages"
    __table_args__ = (UniqueConstraint("concept_id", "depth", "version"),)
    id: Mapped[Id]
    concept_id: Mapped[UUID] = mapped_column(ForeignKey("concepts.id"))
    depth: Mapped[int]
    version: Mapped[str]
    status: Mapped[str]
    duration_s: Mapped[float]
    package_json: Mapped[Json]
    audio_uri: Mapped[str]
    created_at: Mapped[CreatedAt]


class ModelCall(Base):
    __tablename__ = "model_calls"
    id: Mapped[Id]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    role: Mapped[str]
    model_id: Mapped[str]
    prompt_version: Mapped[str]
    input_hash: Mapped[str]
    output_hash: Mapped[str | None]
    tokens_in: Mapped[int | None]
    tokens_out: Mapped[int | None]
    latency_ms: Mapped[int]
    status: Mapped[str]
    created_at: Mapped[CreatedAt]


class Progress(Base):
    __tablename__ = "progress"
    __table_args__ = (UniqueConstraint("learner_id", "concept_id", "depth"),)
    id: Mapped[Id]
    learner_id: Mapped[UUID] = mapped_column(ForeignKey("learners.id"))
    concept_id: Mapped[UUID] = mapped_column(ForeignKey("concepts.id"))
    depth: Mapped[int]
    position_s: Mapped[float]
    completed: Mapped[bool]
    terms_reviewed: Mapped[list[str]]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class AdminDecision(Base):
    __tablename__ = "admin_decisions"
    id: Mapped[Id]
    item_type: Mapped[str]
    item_id: Mapped[str]
    decision: Mapped[str]
    note: Mapped[str | None]
    actor: Mapped[str]
    created_at: Mapped[CreatedAt]


class RateLimitAudit(Base):
    __tablename__ = "rate_limit_audit"
    id: Mapped[Id]
    learner_id: Mapped[UUID | None] = mapped_column(ForeignKey("learners.id"))
    ip_hash: Mapped[str]
    bucket: Mapped[str]
    allowed: Mapped[bool]
    created_at: Mapped[CreatedAt]
