"""Graph state (spec 7.1) and types that must not leave the orchestrator (docs/DECISIONS.md)."""

import operator
from typing import Annotated, Any, Literal, NotRequired, TypedDict

from contracts.models.architect import ArchitectPhaseAResult, StorytellerPrompt
from contracts.models.audio import AlignResult, TtsResult
from contracts.models.common import Provenance, ValidationIssue
from contracts.models.package import ConceptPackage
from contracts.models.request import Answers, ConceptRequest
from contracts.models.reviewer import Restatement, ReviewIssue, ReviewReport, TermReviewResult
from contracts.models.simulation import SimArtifact, SimClaimsResult, SimFailure, SimRequest
from contracts.models.story import StoryDraft
from contracts.models.terms import GlossaryMatch, TermEntry, TermRequest
from contracts.models.visual import VisualRequest, VisualResult
from pydantic import BaseModel, ConfigDict

SegmentStatus = Literal["passed", "revise", "human_review"]
ReviewFailureReason = Literal["content_failed", "reviewer_error"]
Phase = Literal[
    "created",
    "architect_a",
    "awaiting_answers",
    "architect_b",
    "storytelling",
    "validating_story",
    "reviewing_story",
    "revising",
    "writing_terms",
    "reviewing_terms",
    "simulating",
    "reviewing_sims",
    "synthesizing",
    "aligning",
    "visualizing",
    "assembling",
    "persisting",
    "completed",
    "human_review",
    "failed",
    "cancelled",
]


class Internal(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BudgetLedger(Internal):
    """What a run has used so far. Every number only grows."""

    story_tokens: int = 0
    reviewer_calls: int = 0
    followups: int = 0
    searches: int = 0
    tokens_out: int = 0
    worker_gpu_s: float = 0


class RunError(Internal):
    code: str
    node: str
    message: str
    subject: str | None = None
    raw_output_hash: str | None = None


class ProvenanceLog(Internal):
    calls: list[Provenance] = []


class SegmentVersionLog(Internal):
    """One reviewed revision of a segment, kept until the run is persisted."""

    segment_id: str
    version: int
    narration: str
    prompt_version: str
    input_hash: str


def larger_ledger(left: BudgetLedger, right: BudgetLedger) -> BudgetLedger:
    """Parallel nodes each return the shared ledger, so the larger number is the newer one."""
    return BudgetLedger(
        **{name: max(value, getattr(right, name)) for name, value in left.model_dump().items()}
    )


def join_logs(left: ProvenanceLog, right: ProvenanceLog) -> ProvenanceLog:
    return ProvenanceLog(calls=left.calls + right.calls)


class Shared(TypedDict, total=False):
    """Written by every node, also by those that run in parallel."""

    budget: Annotated[BudgetLedger, larger_ledger]
    errors: Annotated[list[RunError], operator.add]
    provenance: Annotated[ProvenanceLog, join_logs]


class TermOutput(Shared, total=False):
    term_entries: Annotated[dict[str, TermEntry], operator.or_]
    term_status: Annotated[dict[str, str], operator.or_]
    # Not in section 7.1: why a term is missing from the package, in words for the learner.
    term_problems: Annotated[dict[str, str], operator.or_]


class SimOutput(Shared, total=False):
    sim_artifacts: Annotated[dict[str, SimArtifact], operator.or_]
    sim_status: Annotated[dict[str, str], operator.or_]


class RunState(TermOutput, SimOutput, total=False):
    run_id: str
    learner_id: str | None
    request: ConceptRequest
    phase: Phase
    glossary_matches: list[GlossaryMatch]
    architect_a: ArchitectPhaseAResult | None
    answers: Answers | None
    storyteller_prompt: StorytellerPrompt | None
    story: StoryDraft | None
    story_issues: list[ValidationIssue]
    review: ReviewReport | None
    segment_attempts: dict[str, int]
    segment_status: dict[str, SegmentStatus]
    followups_used: int
    searches_used: int
    term_queue: list[str]
    sim_queue: list[str]
    tts_by_depth: dict[int, TtsResult]
    alignment_by_depth: dict[int, AlignResult]
    visuals: Annotated[dict[str, VisualResult], operator.or_]
    package_by_depth: dict[int, ConceptPackage]

    # Not in section 7.1. Internal, like the types above.
    fact_sensitive: bool
    review_failure_reason: dict[str, ReviewFailureReason]
    under_review: list[str]  # the segments of the current review round
    story_repairs: int  # repairs of the current draft or patch, at most 1
    restatements: list[Restatement]
    segment_versions: list[SegmentVersionLog]
    resynthesized: list[str]
    to_resynthesize: list[str]


class TermState(TermOutput, total=False):
    """One term, from writing to verdict. Terms run in parallel."""

    request: TermRequest
    attempt: int
    issues: list[ReviewIssue]
    entry: TermEntry | None
    verdict: TermReviewResult | None


class SimState(SimOutput, total=False):
    """One simulation, through its attempts. Simulations run in parallel."""

    request: SimRequest
    claims: list[str]
    artifact: SimArtifact
    failure: SimFailure | None
    claims_result: SimClaimsResult | None


class VisualState(TypedDict):
    request: VisualRequest
    mermaid: bool
    fallback_mermaid: NotRequired[str]  # drawn when the safety check discards the image


Update = dict[str, Any]


class RunFailed(Exception):
    """Ends the run as failed. The reason is a fixed code, never learner or model text."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class RunCancelled(Exception):
    pass
