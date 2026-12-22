from contracts.models.audio import AlignInput, AlignResult, TtsRequest, TtsResult, TtsSegmentInput
from contracts.models.visual import VisualRequest, VisualResult

from orchestrator.alt_text import equation_alt_text
from orchestrator.calls import SchemaError
from orchestrator.context import Node
from orchestrator.guards.output_guard import image_classifier
from orchestrator.nodes.story import time_budget
from orchestrator.state import RunFailed, RunState, SegmentStatus, Update, VisualState
from orchestrator.validators import (
    audio_budget_issues,
    boundary_problems,
    sync_issues,
    visual_issues,
)


def synthesize(node: Node, state: RunState) -> Update:
    """Speak the whole story, or only the segments that did not align (once)."""
    story = state["story"]
    assert story is not None
    again = state.get("to_resynthesize", [])
    ids = [segment.segment_id for segment in story.segments]
    request = TtsRequest(
        run_id=state["run_id"],
        depth=story.depth,
        voice_id=node.settings.tts_voice_id,
        segments=[
            TtsSegmentInput(segment_id=segment.segment_id, narration=segment.narration)
            for segment in story.segments
        ],
    )
    try:
        # The subject names what to speak again. The worker keeps the files of all other segments.
        audio: TtsResult = node.call(
            "tts",
            request,
            TtsResult,
            subject="+".join(again),
            attempt=2 if again else 1,
            stamp={"run_id": state["run_id"], "depth": story.depth},
            check=lambda result: boundary_problems(result.boundaries, ids),
        )
    except SchemaError as error:
        raise RunFailed("audio_failed") from error
    node.emit("audio.progress", stage="synthesized", segments=len(again or ids))
    return {
        "tts_by_depth": {story.depth: audio},
        "resynthesized": state.get("resynthesized", []) + again,
        "to_resynthesize": [],
    }


def align(node: Node, state: RunState) -> Update:
    story = state["story"]
    assert story is not None
    audio = state["tts_by_depth"][story.depth]
    payload = AlignInput(
        run_id=state["run_id"],
        depth=story.depth,
        wav_uri=audio.wav_uri,
        script="\n".join(segment.narration for segment in story.segments),
        boundaries=audio.boundaries,
    )
    try:
        alignment: AlignResult = node.call(
            "align",
            payload,
            AlignResult,
            attempt=2 if state.get("resynthesized") else 1,
            stamp={"run_id": state["run_id"], "depth": story.depth},
        )
    except SchemaError as error:
        raise RunFailed("audio_failed") from error
    node.emit("audio.progress", stage="aligned", words=len(alignment.words))
    return {"alignment_by_depth": {story.depth: alignment}}


def sync_check(node: Node, state: RunState) -> Update:
    story = state["story"]
    assert story is not None
    settings = node.settings
    audio = state["tts_by_depth"][story.depth]
    issues = sync_issues(
        story,
        audio,
        state["alignment_by_depth"][story.depth],
        unmatched_max=settings.align_unmatched_ratio_max,
        sentence_gap_s=settings.sentence_gap_max_s,
        boundary_gap_s=settings.sentence_boundary_gap_max_s,
    )
    bad = sorted({issue.segment_id for issue in issues if issue.segment_id})
    again = [id_ for id_ in bad if id_ not in state.get("resynthesized", [])]
    if again:
        return {"to_resynthesize": again}
    for issue in issues:
        node.error(issue.code, issue.message, issue.segment_id)
    # Section 7.3 gives no route for a wrong duration, so it is reported and the run goes on.
    target = time_budget(node, state)
    for issue in audio_budget_issues(audio.duration_s, target, settings.time_tolerance_pct):
        node.error(issue.code, issue.message)
        node.emit(
            "audio.progress",
            stage="duration_off_target",
            measured_s=audio.duration_s,
            target_s=target,
        )
    status: dict[str, SegmentStatus] = dict(state["segment_status"])
    for id_ in bad:
        status[id_] = "human_review"
        attempts = state["segment_attempts"][id_]
        node.emit("story.segment_human_review", segment_id=id_, attempt=attempts)
    return {"to_resynthesize": [], "segment_status": status}


def visual_requests(state: RunState, style: str) -> list[VisualState]:
    """One visual per segment. A simulation that failed gets a picture if there is none."""
    story = state["story"]
    assert story is not None
    fallbacks = {id_ for id_, s in state.get("sim_status", {}).items() if s == "static_fallback"}
    requests: list[VisualState] = []
    for segment in story.segments:
        kind, spec, alt_text = segment.visual.kind, segment.visual.spec, segment.visual.alt_text
        if segment.equation:
            spec = segment.equation.latex
            alt_text = equation_alt_text(alt_text, spec)
        elif kind == "none" and segment.segment_id in fallbacks:
            spec = segment.animation.intent or segment.narration
            alt_text = alt_text or spec[:240]
        elif kind == "none":
            continue
        request = VisualRequest(
            run_id=state["run_id"],
            segment_id=segment.segment_id,
            kind="equation" if segment.equation else "scene",
            spec=spec,
            alt_text=alt_text,
            style_profile=style,
        )
        requests.append({"request": request, "mermaid": kind == "mermaid"})
    return requests


def draw(node: Node, request: VisualRequest, mermaid: bool) -> tuple[VisualResult | None, bytes]:
    """A valid visual and its image, or None after reporting why."""
    id_ = request.segment_id
    stamp = {"run_id": request.run_id, "segment_id": id_, "alt_text": request.alt_text}
    stamp["kind"] = "mermaid" if mermaid else request.kind
    if mermaid:
        stamp["mermaid_source"] = request.spec
    job = "mermaid" if mermaid else "image"
    try:
        result: VisualResult = node.call(job, request, VisualResult, subject=id_, stamp=stamp)
    except SchemaError as error:
        node.error("schema_error", "the visual is invalid", id_, raw=error.output_hash)
        return None, b""
    image = node.context.store.read(result.image_uri) if result.image_uri else None
    issues = visual_issues(result, image)
    for issue in issues:
        node.error(issue.code, issue.message, id_)
    return (None if issues else result), image or b""


def visualize(node: Node, state: VisualState) -> Update:
    request = state["request"]
    id_ = request.segment_id
    node.details["segment_id"] = id_
    result, image = draw(node, request, state["mermaid"])
    if result and image and image_classifier(node.settings).unsafe(image):
        node.error("image_unsafe", "the image safety check discarded the image", id_)
        result = None
        # Spec 13.3: the segment falls back to a Mermaid diagram, or to no visual.
        if source := state.get("fallback_mermaid"):
            result, _ = draw(node, request.model_copy(update={"spec": source}), True)
    status = "ready" if result else "missing"  # a segment without one plays without (spec 13.3)
    node.emit("visuals.progress", segment_id=id_, status=status)
    return {"visuals": {id_: result} if result else {}}
