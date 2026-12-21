from datetime import datetime
from typing import Any, Literal

from contracts.models.common import Contract, Depth


class RunEvent(Contract):
    run_id: str
    seq: int
    type: Literal[
        "run.status",
        "architect.questions",
        "answers.received",
        "story.segment_passed",
        "story.segment_revising",
        "story.segment_human_review",
        "terms.progress",
        "sims.progress",
        "audio.progress",
        "visuals.progress",
        "package.ready",
        "run.completed",
        "run.failed",
        "run.cancelled",
    ]
    payload: dict[str, Any]
    created_at: datetime


class ProgressUpdate(Contract):
    concept_id: str
    depth: Depth
    position_s: float
    completed: bool
    terms_reviewed: list[str]


class ApiErrorBody(Contract):
    code: Literal[
        "invalid_request",
        "unauthorized",
        "not_found",
        "not_ready",
        "conflict",
        "rate_limited",
        "unsafe_content",
        "run_failed",
        "internal",
    ]
    message: str
    retry_after_s: int | None = None
    field_errors: list[dict[str, Any]] | None = None


class ApiError(Contract):
    error: ApiErrorBody


class RunStatus(Contract):
    run_id: str
    concept_id: str | None
    status: Literal[
        "queued",
        "running",
        "awaiting_answers",
        "completed",
        "completed_with_review",
        "failed",
        "cancelled",
    ]
    phase: str
    progress: float
    available_depths: list[Depth]
    waiting_for: Literal["answers"] | None
    error: ApiErrorBody | None
    updated_at: datetime


class ConceptSummary(Contract):
    concept_id: str
    title: str
    summary: str
    domain: str
    available_depths: list[Depth]
    default_depth: Depth
    duration_by_depth: dict[int, float]
    status: Literal["published", "in_review", "draft"]
    updated_at: datetime
