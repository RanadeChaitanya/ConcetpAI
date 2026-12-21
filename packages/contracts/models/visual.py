from typing import Literal

from contracts.models.common import Contract, Provenance


class VisualRequest(Contract):
    run_id: str
    segment_id: str
    kind: Literal["equation", "scene"]
    spec: str
    alt_text: str
    style_profile: str


class VisualResult(Contract):
    run_id: str
    segment_id: str
    kind: Literal["equation", "scene", "mermaid"]
    image_uri: str | None
    mermaid_source: str | None
    mermaid_ok: bool | None
    alt_text: str
    width: int
    height: int
    provenance: Provenance | None
