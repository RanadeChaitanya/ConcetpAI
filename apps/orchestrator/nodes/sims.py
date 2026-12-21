from typing import Any

from contracts.models.simulation import (
    SandboxReport,
    SimArtifact,
    SimClaimsInput,
    SimClaimsResult,
    SimFailure,
    SimRequest,
    SimSpec,
)

from orchestrator.calls import MAKER, SchemaError
from orchestrator.clients.base import TransientError
from orchestrator.context import Node
from orchestrator.records import digest
from orchestrator.state import RunState, SimState, Update
from orchestrator.validators import count_words

SIM_MAX_S = 60


def sim_requests(state: RunState, wpm: int) -> list[tuple[SimRequest, list[str]]]:
    story, architect = state["story"], state["architect_a"]
    assert story is not None and architect is not None
    return [
        (
            SimRequest(
                sim_id=f"{state['run_id']}:{segment.segment_id}",
                segment_id=segment.segment_id,
                intent=(segment.animation.intent or segment.visual.alt_text)[:600],
                domain=architect.domain_hint,
                depth=story.depth,
                duration_s=min(SIM_MAX_S, count_words(segment.narration) / wpm * 60),
                attempt=1,
                previous_failure=None,
                narration_excerpt=segment.narration[:1200],
            ),
            segment.animation.claims_shown,
        )
        for segment in story.segments
        if segment.segment_id in state["sim_queue"]
    ]


def sim_make(node: Node, state: SimState) -> Update:
    request = state["request"]
    failure = state.get("failure")
    node.details["segment_id"] = request.segment_id
    if failure:
        request = request.model_copy(
            update={"attempt": request.attempt + 1, "previous_failure": failure}
        )
        node.context.sleep(MAKER.backoff_s[0])
    spec: SimSpec | None = None
    failure = None
    try:
        spec = node.call(
            "maker",
            request,
            SimSpec,
            subject=request.segment_id,
            attempt=request.attempt,
            stamp={"sim_id": request.sim_id},
        )
    except SchemaError as error:
        node.error("schema_error", "invalid widget", request.segment_id, raw=error.output_hash)
        failure = SimFailure(stage="schema", message="The answer did not match the schema.")
    except TransientError:
        failure = SimFailure(stage="timeout", message="The simulation maker did not answer.")
    return {
        "request": request,
        "failure": failure,
        "claims_result": None,
        # Not verified yet, and `human_review` is the only contract status that says so.
        "artifact": SimArtifact(
            sim_id=request.sim_id,
            segment_id=request.segment_id,
            status="human_review",
            spec=spec,
            report=None,
            claims_result=None,
            attempts=request.attempt,
            fallback_visual_uri=None,
            object_uri=None,
        ),
    }


def sandbox_failure(report: SandboxReport) -> SimFailure | None:
    if report.failure:
        return report.failure
    if not report.static_scan_ok:
        return SimFailure(stage="static_scan", message="The static scan failed.")
    if not report.runtime_ok:
        message = " ".join(report.runtime_errors) or "The simulation did not run."
        return SimFailure(stage="runtime", message=message[:800])
    broken = [result.name for result in report.invariant_results if not result.passed]
    if broken:
        return SimFailure(stage="invariant", message=f"Broken: {', '.join(broken)}"[:800])
    if not report.reference_ok:
        message = report.reference_detail or "The reference case does not match."
        return SimFailure(stage="reference", message=message[:800])
    return None


def sim_verify(node: Node, state: SimState) -> Update:
    artifact, failure = state["artifact"], state.get("failure")
    node.details["segment_id"] = artifact.segment_id
    if failure or artifact.spec is None:
        return {}
    try:
        report = node.call(
            "sandbox",
            artifact.spec,
            SandboxReport,
            subject=artifact.segment_id,
            attempt=artifact.attempts,
            stamp={"sim_id": artifact.sim_id, "attempt": artifact.attempts},
        )
    except (SchemaError, TransientError):
        message = "The sandbox did not report a result."
        return {"failure": SimFailure(stage="timeout", message=message)}
    failure = sandbox_failure(report)
    uri = None
    if failure is None:
        html = artifact.spec.html
        uri = node.context.store.put(f"sims/{digest(html)}.html", html.encode())
    return {
        "failure": failure,
        "artifact": artifact.model_copy(update={"report": report, "object_uri": uri}),
    }


def may_retry(state: SimState, max_attempts: int) -> bool:
    return state.get("failure") is not None and state["artifact"].attempts < max_attempts


def review_sims(node: Node, state: SimState) -> Update:
    """R4 checks the claims of a verified widget. A widget out of attempts becomes a picture."""
    artifact, failure = state["artifact"], state.get("failure")
    id_ = artifact.segment_id
    node.details["segment_id"] = id_
    if failure:
        return finish_sim(node, artifact, "static_fallback")
    assert artifact.report is not None
    claims = state["claims"] or (artifact.spec.claims_shown if artifact.spec else [])
    payload = SimClaimsInput(
        sim_id=artifact.sim_id,
        segment_id=id_,
        claims_shown=claims,
        narration_excerpt=state["request"].narration_excerpt,
        series=artifact.report.series,
        invariant_results=artifact.report.invariant_results,
    )

    def every_claim(result: SimClaimsResult) -> list[str]:
        if sorted(verdict.claim for verdict in result.verdicts) == sorted(claims):
            return []
        return ["give one verdict for every claim, and repeat the claim exactly"]

    try:
        result: SimClaimsResult = node.call(
            "r4",
            payload,
            SimClaimsResult,
            subject=id_,
            attempt=artifact.attempts,
            stamp={"sim_id": artifact.sim_id},
            check=every_claim,
        )
    except SchemaError as error:
        node.error("reviewer_error", "the claims have no review", id_, raw=error.output_hash)
        return finish_sim(node, artifact, "human_review")
    node.records.add_review("r4", artifact.sim_id, result.overall, result, result.provenance)
    artifact = artifact.model_copy(update={"claims_result": result})
    wrong = [verdict.claim for verdict in result.verdicts if verdict.verdict == "contradicted"]
    if wrong:
        failure = SimFailure(stage="claims", message=f"Contradicted: {'; '.join(wrong)}"[:800])
        update: Update = {"artifact": artifact, "failure": failure}
        if may_retry({**state, **update}, node.settings.max_sim_attempts):  # type: ignore[typeddict-item]
            return update
        return finish_sim(node, artifact, "static_fallback")
    return finish_sim(node, artifact, "passed" if result.overall == "pass" else "human_review")


def finish_sim(node: Node, artifact: SimArtifact, status: str) -> Update:
    changes: dict[str, Any] = {"status": status}
    if status == "static_fallback":
        changes["object_uri"] = None
    artifact = artifact.model_copy(update=changes)
    node.emit(
        "sims.progress",
        segment_id=artifact.segment_id,
        status=status,
        attempts=artifact.attempts,
    )
    return {
        "failure": None,
        "sim_artifacts": {artifact.segment_id: artifact},
        "sim_status": {artifact.segment_id: status},
    }
