from typing import Annotated, Literal

from pydantic import Field

from contracts.models.common import Contract, Depth


class ConceptRequest(Contract):
    concept: Annotated[str, Field(min_length=2, max_length=120)]
    depth: Depth = 1
    time_s: Annotated[int, Field(ge=30, le=900)] | None = None
    cover_nearby: bool = False
    prompt: Annotated[str, Field(max_length=300)] | None = None
    language: Literal["en"] = "en"
    learner_id: str | None = None


class LearnerCreate(Contract):
    under_13: bool = False  # self-declared, not a consent process


class RunCreated(Contract):
    run_id: str
    status: Literal["queued"]
    events_url: str
    status_url: str


QuestionField = Literal["starting_point", "angle", "example_domain", "math_level", "concept_sense"]


class AnswerItem(Contract):
    field: QuestionField
    value: str
    source: Literal["student", "default", "timeout"]


class Answers(Contract):
    run_id: str
    answers: list[AnswerItem]
