from datetime import datetime
from typing import Any, Literal

from contracts.models.audio import WordTiming
from contracts.models.common import Contract, Depth
from contracts.models.graph import ConceptGraph
from contracts.models.request import Answers
from contracts.models.simulation import SimParam
from contracts.models.story import Equation, IntuitionMap
from contracts.models.terms import TermListItem
from contracts.models.visual import VisualResult


class SimPackageRef(Contract):
    sim_id: str
    status: Literal["passed", "human_review", "static_fallback"]
    object_uri: str | None
    fallback_visual_uri: str | None
    controls: list[SimParam]
    playback_api: list[str]
    static_frame_t: float


class PackageSegment(Contract):
    segment_id: str
    title: str | None
    narration: str
    start_s: float
    end_s: float
    words: list[WordTiming]
    terms_introduced: list[str]
    equation: Equation | None
    visual: VisualResult | None
    sim: SimPackageRef | None
    status: Literal["passed", "human_review"]
    reviewer_summary: str | None


class PackageProvenance(Contract):
    run_id: str
    prompt_version: str
    models: list[dict[str, Any]]
    family_check: dict[str, str]
    verdicts: list[dict[str, Any]]
    answers: Answers
    created_at: datetime


class ConceptPackage(Contract):
    concept_id: str
    version: str
    depth: Depth
    title: str
    summary: str
    duration_s: float
    audio_url: str
    audio_mp3_url: str
    segments: list[PackageSegment]
    intuition_map: IntuitionMap
    terms: list[TermListItem]
    graph_links: ConceptGraph
    status: Literal["completed", "completed_with_review"]
    provenance: PackageProvenance
