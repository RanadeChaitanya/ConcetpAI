from typing import Annotated, Literal

from pydantic import Field

from contracts.models.common import Contract, Depth, Provenance, Str60


class IntuitionMap(Contract):
    problem: Annotated[str, Field(min_length=20, max_length=600)]
    analogy: Annotated[str, Field(min_length=20, max_length=800)]
    building_blocks: Annotated[list[str], Field(min_length=2, max_length=6)]
    analogy_breaks: Annotated[str, Field(min_length=20, max_length=600)]


class Equation(Contract):
    latex: Annotated[str, Field(min_length=1, max_length=400)]


class VisualSpec(Contract):
    kind: Literal["image", "mermaid", "none"]
    spec: str
    alt_text: Annotated[str, Field(max_length=240)]


class AnimationSpec(Contract):
    kind: Literal["simulation", "svg_animation", "none"]
    intent: str | None = None
    claims_shown: list[str] = []


class Segment(Contract):
    segment_id: Annotated[str, Field(pattern=r"^seg-\d{3}$")]
    narration: Annotated[str, Field(min_length=20, max_length=2400)]
    word_count: int
    terms_introduced: list[str]
    equation: Equation | None
    visual: VisualSpec
    animation: AnimationSpec


class CandidateSense(Contract):
    label: Str60
    definition: Annotated[str, Field(max_length=200)]


class AskFollowup(Contract):
    term: Annotated[str, Field(min_length=1, max_length=64)]
    candidate_senses: Annotated[list[CandidateSense], Field(min_length=2, max_length=3)]
    default_sense: str
    scope: Literal["term", "concept"]
    segment_id: str


class StoryDraft(Contract):
    run_id: str
    depth: Depth
    title: Annotated[str, Field(max_length=120)]
    summary: Annotated[str, Field(max_length=300)]
    intuition_map: IntuitionMap
    segments: Annotated[list[Segment], Field(min_length=3, max_length=40)]
    tool_calls: list[AskFollowup] = []
    provenance: Provenance


class SegmentPatch(Contract):
    run_id: str
    attempt: int
    segments: list[Segment]
