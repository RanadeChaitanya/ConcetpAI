from typing import Annotated, Literal

from pydantic import Field

from contracts.models.common import Contract, Depth, Provenance


class GlossarySense(Contract):
    sense_id: str
    label: str
    definition: str
    domains: list[str]


class GlossaryEntry(Contract):
    term_id: Annotated[str, Field(pattern=r"^[a-z0-9-]+$")]
    label: str
    domain: str
    senses: list[GlossarySense]
    aliases: list[str] = []


class GlossaryMatch(Contract):
    term_id: str
    senses: list[GlossarySense]


class TermRequest(Contract):
    term_id: str
    label: str
    domain: str
    sense: GlossarySense
    first_seen_depth: Depth
    example_context: Annotated[str, Field(max_length=300)]


class TermEntry(Contract):
    term_id: str
    sense_id: str
    gloss: Annotated[str, Field(max_length=160)]
    definition_script: Annotated[str, Field(min_length=300, max_length=700)]
    has_example: bool
    has_contrast: bool
    provenance: Provenance
    audio_uri: str | None = None
    duration_s: float | None = None
    status: Literal["draft", "passed", "human_review"] = "draft"


class TermListItem(Contract):
    term_id: str
    label: str
    gloss: str
    audio_url: str | None
    segment_id: str
