from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Depth = Literal[1, 2, 3]


class Contract(BaseModel):
    """Base of every contract: unexpected fields fail validation."""

    model_config = ConfigDict(extra="forbid")


class Provenance(Contract):
    role: Literal[
        "architect",
        "storyteller",
        "term_writer",
        "reviewer",
        "comparator",
        "maker",
        "tts",
        "align",
        "image",
        "sanitizer",
    ]
    model_id: str
    model_version: str
    temperature: float
    prompt_version: str
    input_hash: str
    output_tokens: int | None = None
    latency_ms: int


class ValidationIssue(Contract):
    code: str
    severity: Literal["error", "warning"]
    segment_id: str | None = None
    message: str


Str60 = Annotated[str, Field(max_length=60)]
