from typing import Annotated, Literal

from pydantic import Field

from contracts.models.common import Contract, Provenance, Str60
from contracts.models.graph import GraphNeighbor
from contracts.models.request import Answers, ConceptRequest, QuestionField
from contracts.models.reviewer import ReviewFeedback, SegmentFeedback
from contracts.models.terms import GlossaryEntry, GlossaryMatch


class QuestionOption(Contract):
    value: str
    label: Str60


class ArchitectQuestion(Contract):
    field: QuestionField
    prompt_text: Annotated[str, Field(max_length=160)]
    options: Annotated[list[QuestionOption], Field(min_length=2, max_length=3)]
    default: str


class SkippedReason(Contract):
    field: str
    reason: Literal["not_changing_story", "model_error", "limit_reached", "glossary_resolved"]


class ResolvedSense(Contract):
    term_id: str
    sense_id: str


class ArchitectPhaseAInput(Contract):
    run_id: str
    concept: str
    prompt: str | None
    glossary_matches: list[GlossaryMatch]
    max_questions: Literal[3] = 3


class ArchitectPhaseAResult(Contract):
    provenance: Provenance
    verdict: Literal["clear", "term_ambiguous", "concept_ambiguous"]
    questions: Annotated[list[ArchitectQuestion], Field(max_length=3)]
    resolved_senses: list[ResolvedSense]
    domain_hint: Str60
    skipped_reasons: list[SkippedReason]


class ArchitectPhaseBInput(Contract):
    run_id: str
    request: ConceptRequest
    answers: Answers
    resolved_senses: list[ResolvedSense]
    domain_hint: str
    glossary_entries: list[GlossaryEntry]
    graph_neighbors: list[GraphNeighbor]
    feedback: ReviewFeedback | None
    time_budget_s: dict[int, int]
    word_targets: dict[int, int]


class SanitizerFlag(Contract):
    reason: Literal["instruction_like", "off_topic", "too_long", "unsafe", "role_marker"]
    action: Literal["dropped", "rephrased"]


class StorytellerPrompt(Contract):
    run_id: str
    prompt_version: str
    system_rules_ref: str
    user_message: str
    preferences_clean: str | None
    sanitizer_flags: list[SanitizerFlag]
    glossary_context: list[GlossaryEntry]
    feedback_block: list[SegmentFeedback] | None
    prompt_text: str
    prompt_hash: str
