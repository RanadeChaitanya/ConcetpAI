from typing import Annotated, Literal

from pydantic import Field

from contracts.models.common import Contract, Depth, Provenance
from contracts.models.story import IntuitionMap
from contracts.models.terms import GlossaryEntry

Str400 = Annotated[str, Field(max_length=400)]


# R1: equation restatement only
class EquationItem(Contract):
    segment_id: str
    latex: Annotated[str, Field(min_length=1, max_length=400)]


class ReviewPhase1Input(Contract):
    """Intentionally has no narration, title, domain or depth."""

    run_id: str
    equations: list[EquationItem]


class Restatement(Contract):
    segment_id: str
    restatement: Annotated[str, Field(min_length=10, max_length=800)]


class ReviewPhase1Result(Contract):
    run_id: str
    restatements: list[Restatement]
    provenance: Provenance


# R2: accuracy and comparison
class NarrationItem(Contract):
    segment_id: str
    narration: str


class EquationCheckItem(Contract):
    segment_id: str
    restatement: str
    narration_excerpt: str


class ReviewPhase2Input(Contract):
    """Must never contain LaTeX; orchestrator.guards.isolation enforces it."""

    run_id: str
    domain: str
    depth_target: Depth
    fact_sensitive: bool
    intuition_map: IntuitionMap
    narration_segments: list[NarrationItem]
    equation_checks: list[EquationCheckItem]
    glossary_context: list[GlossaryEntry]


class ComparatorInput(Contract):
    """Exactly these three fields."""

    segment_id: str
    restatement: str
    narration_excerpt: str


class ComparatorVerdict(Contract):
    segment_id: str
    verdict: Literal["match", "mismatch"]
    mismatch_kind: list[Literal["variable", "direction", "units", "condition", "term"]]
    detail: Str400 | None


class ReviewIssue(Contract):
    segment_id: str
    issue_type: Literal[
        "inaccurate",
        "jargon_undefined",
        "unclear_analogy",
        "missing_step",
        "term_sense_wrong",
        "unsupported_claim",
    ]
    explanation: Str400
    suggested_fix: Str400 | None
    severity: Literal["blocking", "minor"]


class EvidenceItem(Contract):
    url: str
    claim_checked: Annotated[str, Field(max_length=200)]
    supports: bool


class ReviewReport(Contract):
    run_id: str
    restatements: list[Restatement]
    equation_verdicts: list[ComparatorVerdict]
    issues: list[ReviewIssue]
    evidence: list[EvidenceItem] = []
    overall: Literal["pass", "revise"]
    failed_segment_ids: list[str]
    provenance: Provenance


# R3: term review
class TermReviewInput(Contract):
    term_id: str
    sense_label: str
    sense_definition: str
    example_sentence: str
    definition_script: str
    gloss: str


class TermReviewResult(Contract):
    term_id: str
    verdict: Literal["pass", "fail"]
    issues: list[ReviewIssue] = []
    provenance: Provenance


# Revision feedback
class SegmentFeedback(Contract):
    segment_id: str
    attempt: int
    issues: list[ReviewIssue]
    mismatches: list[ComparatorVerdict]


ReviewFeedback = list[SegmentFeedback]
