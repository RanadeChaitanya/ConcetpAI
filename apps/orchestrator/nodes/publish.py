from datetime import UTC, datetime
from uuid import UUID

from app.settings import model_family
from contracts.models.audio import WordTiming
from contracts.models.package import (
    ConceptPackage,
    PackageProvenance,
    PackageSegment,
    SimPackageRef,
)
from contracts.models.simulation import SimArtifact
from contracts.models.terms import TermListItem
from contracts.models.visual import VisualResult

from orchestrator.context import Node
from orchestrator.nodes.review import reviewer_summary
from orchestrator.records import first_uses
from orchestrator.requests import slug
from orchestrator.state import RunState, Update


def add_fallback(node: Node, sim: SimArtifact, visual: VisualResult | None) -> SimArtifact:
    if sim.status == "passed" or visual is None:
        return sim
    uri = visual.image_uri
    if visual.mermaid_source:
        key = f"runs/{visual.run_id}/{visual.segment_id}.mmd"
        uri = node.context.store.put(key, visual.mermaid_source.encode())
    return sim.model_copy(update={"fallback_visual_uri": uri})


def package_sim(sim: SimArtifact) -> SimPackageRef:
    return SimPackageRef(
        sim_id=sim.sim_id,
        status=sim.status,
        object_uri=sim.object_uri,
        fallback_visual_uri=sim.fallback_visual_uri,
        controls=sim.spec.controls if sim.spec else [],
        playback_api=list(sim.spec.playback_api) if sim.spec else [],
        static_frame_t=sim.spec.static_frame_t if sim.spec else 0,
    )


def assemble(node: Node, state: RunState) -> Update:
    story, architect, answers = state["story"], state["architect_a"], state["answers"]
    prompt = state["storyteller_prompt"]
    assert story is not None and architect is not None
    assert answers is not None and prompt is not None
    depth = story.depth
    audio, alignment = state["tts_by_depth"][depth], state["alignment_by_depth"][depth]
    visuals = state.get("visuals", {})
    sims = {
        id_: add_fallback(node, sim, visuals.get(id_))
        for id_, sim in state.get("sim_artifacts", {}).items()
    }
    status = dict(state["segment_status"])
    for id_, sim in sims.items():
        if sim.status == "static_fallback":  # section 14.4 marks the whole segment
            status[id_] = "human_review"
    words: dict[str, list[WordTiming]] = {}
    for word in alignment.words:
        words.setdefault(word.segment_id, []).append(word)
    bounds = {boundary.segment_id: boundary for boundary in audio.boundaries}
    review = state.get("review")

    segments = [
        PackageSegment.model_validate(
            {
                "segment_id": id_,
                "title": None,
                "narration": segment.narration,
                "start_s": bounds[id_].start_s,
                "end_s": bounds[id_].end_s,
                "words": words.get(id_, []),
                "terms_introduced": segment.terms_introduced,
                "equation": segment.equation,
                "visual": visuals.get(id_),
                "sim": package_sim(sims[id_]) if id_ in sims else None,
                # Fails here if a segment is still waiting for a revision.
                "status": status[id_],
                "reviewer_summary": reviewer_summary(review, id_),
            }
        )
        for segment in story.segments
        for id_ in [segment.segment_id]
    ]
    labels = {entry.term_id: entry.label for entry in node.records.glossary()}
    entries = state.get("term_entries", {})
    problems = state.get("term_problems", {})
    verified = all(segment.status == "passed" for segment in segments) and all(
        sim.status == "passed" for sim in sims.values()
    )
    calls = [*state["provenance"].calls, *node.calls]
    models = {(c.role, c.model_id, c.model_version, c.prompt_version) for c in calls}
    names = ("role", "model_id", "model_version", "prompt_version")
    title = story.title
    concept_id = node.records.concept_id(
        slug(state["request"].concept), architect.domain_hint, title, story.summary
    )
    settings = node.settings
    package = ConceptPackage(
        concept_id=str(concept_id),
        version="1.0.0",  # the final number is chosen when the package is saved
        depth=depth,
        title=title,
        summary=story.summary,
        duration_s=audio.duration_s,
        audio_url=audio.audio_uri,
        audio_mp3_url=audio.audio_uri,
        segments=segments,
        intuition_map=story.intuition_map,
        # Only verified definitions are offered to learners.
        terms=[
            TermListItem(
                term_id=term_id,
                label=labels[term_id],
                gloss=entries[term_id].gloss,
                audio_url=entries[term_id].audio_uri,
                segment_id=segment_id,
            )
            for term_id, segment_id in first_uses(story).items()
            if term_id in entries and entries[term_id].status == "passed"
        ],
        graph_links=node.records.graph(concept_id),
        status="completed" if verified else "completed_with_review",
        provenance=PackageProvenance(
            run_id=state["run_id"],
            prompt_version=prompt.prompt_version,
            models=[dict(zip(names, model, strict=True)) for model in sorted(models)],
            family_check={
                "story": model_family(settings.model_story_id),
                "maker": model_family(settings.model_maker_id),
                "review": model_family(settings.model_review_id),
            },
            verdicts=[
                {
                    "item": segment.segment_id,
                    "status": segment.status,
                    "attempts": state["segment_attempts"][segment.segment_id],
                }
                for segment in segments
            ]
            + [
                {"item": sim.sim_id, "status": sim.status, "attempts": sim.attempts}
                for sim in sims.values()
            ]
            # Terms the story uses but the list above lacks, with the reason.
            + [
                {
                    "item": f"term:{term_id}",
                    "status": "human_review",
                    "label": labels[term_id],
                    "segment_id": segment_id,
                    "reason": problems[term_id],
                }
                for term_id, segment_id in first_uses(story).items()
                if term_id in problems
            ],
            answers=answers,
            created_at=datetime.now(UTC),
        ),
    )
    return {"package_by_depth": {depth: package}, "sim_artifacts": sims, "segment_status": status}


def persist(node: Node, state: RunState) -> Update:
    story = state["story"]
    assert story is not None
    package = node.records.save_results(
        state["package_by_depth"][story.depth],
        story,
        state["segment_attempts"],
        state["segment_versions"],
        state.get("term_entries", {}),
        state.get("sim_artifacts", {}),
    )
    node.emit(
        "package.ready",
        concept_id=str(UUID(package.concept_id)),
        depth=package.depth,
        version=package.version,
        status=package.status,
    )
    return {"package_by_depth": {story.depth: package}}


def finalize(node: Node, state: RunState) -> Update:
    package = next(iter(state["package_by_depth"].values()))
    node.final_status = package.status
    node.emit("run.completed", status=package.status, concept_id=package.concept_id)
    return {"phase": "completed" if package.status == "completed" else "human_review"}
