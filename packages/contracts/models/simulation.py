from typing import Annotated, Literal

from pydantic import Field

from contracts.models.common import Contract, Depth, Provenance

PlaybackOp = Literal["play", "pause", "seek", "setParam", "getTrace", "reset"]


class SimParam(Contract):
    name: Annotated[str, Field(pattern=r"^[a-zA-Z_][a-zA-Z0-9_]{0,31}$")]
    label: Annotated[str, Field(max_length=40)]
    min: float
    max: float
    default: float
    step: float


class SimFailure(Contract):
    stage: Literal[
        "static_scan", "runtime", "invariant", "reference", "timeout", "claims", "schema"
    ]
    message: Annotated[str, Field(max_length=800)]
    line: int | None = None


class SimRequest(Contract):
    sim_id: str
    segment_id: str
    intent: Annotated[str, Field(max_length=600)]
    domain: str
    depth: Depth
    duration_s: Annotated[float, Field(gt=0, le=60)]
    attempt: int
    previous_failure: SimFailure | None
    narration_excerpt: Annotated[str, Field(max_length=1200)]


class InvariantSpec(Contract):
    name: str
    series: str
    rule: Literal[
        "max_abs_drift_pct", "within_range", "non_negative", "monotonic_non_decreasing", "finite"
    ]
    limit: float | None = None
    min: float | None = None
    max: float | None = None


class ExpectedValue(Contract):
    series: str
    at_t: float
    value: float
    tolerance: float


class ReferenceCase(Contract):
    params: dict[str, float]
    expected: list[ExpectedValue]


class SimSpec(Contract):
    sim_id: str
    html: Annotated[str, Field(min_length=200, max_length=60000)]
    controls: list[SimParam]
    playback_api: list[PlaybackOp]
    claims_shown: list[Annotated[str, Field(max_length=200)]]
    invariants: list[InvariantSpec]
    reference_case: ReferenceCase
    static_frame_t: float
    provenance: Provenance


class SeriesSummary(Contract):
    name: str
    min: float
    max: float
    final: float
    drift_pct: float | None


class InvariantResult(Contract):
    name: str
    passed: bool
    detail: str | None


class SandboxReport(Contract):
    sim_id: str
    attempt: int
    static_scan_ok: bool
    runtime_ok: bool
    runtime_errors: list[str]
    series: list[SeriesSummary]
    invariant_results: list[InvariantResult]
    reference_ok: bool
    reference_detail: str | None
    duration_ms: int
    failure: SimFailure | None


# Reviewer job R4. It lives here because SimArtifact stores its result.
class SimClaimsInput(Contract):
    """Numeric summary only: the reviewer never sees simulation source code."""

    sim_id: str
    segment_id: str
    claims_shown: list[str]
    narration_excerpt: str
    series: list[SeriesSummary]
    invariant_results: list[InvariantResult]


class ClaimVerdict(Contract):
    claim: str
    verdict: Literal["supported", "contradicted", "unclear"]
    detail: Annotated[str, Field(max_length=300)] | None


class SimClaimsResult(Contract):
    sim_id: str
    verdicts: list[ClaimVerdict]
    overall: Literal["pass", "fail"]
    provenance: Provenance


class SimArtifact(Contract):
    sim_id: str
    segment_id: str
    status: Literal["passed", "human_review", "static_fallback"]
    spec: SimSpec | None
    report: SandboxReport | None
    claims_result: SimClaimsResult | None
    attempts: int
    fallback_visual_uri: str | None
    object_uri: str | None
