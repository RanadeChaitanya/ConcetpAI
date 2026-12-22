"""Visuals in the full graph with fixture answers (spec 8.12 and 13.3)."""

from collections.abc import Callable

from contracts.models.visual import VisualResult
from orchestrator.validators import png_size, visual_issues

from tests.integration.orchestration import Orchestra

Build = Callable[..., Orchestra]


def test_the_package_carries_one_visual_result_per_drawn_segment(orchestra: Build) -> None:
    run = orchestra()
    assert run.start().status == "completed"
    visuals = {segment.segment_id: segment.visual for segment in run.package.segments}
    assert {id_: v.kind if v else None for id_, v in visuals.items()} == {
        "seg-001": "scene",
        "seg-002": "mermaid",
        "seg-003": None,
        "seg-004": "equation",
        "seg-005": None,
    }
    for id_, visual in visuals.items():
        if visual is None:
            continue
        assert VisualResult.model_validate(visual.model_dump()) == visual
        assert (visual.run_id, visual.segment_id) == (run.run_id, id_)
        image = run.store.read(visual.image_uri) if visual.image_uri else None
        assert visual_issues(visual, image) == []
    scene, diagram, equation = visuals["seg-001"], visuals["seg-002"], visuals["seg-004"]
    assert scene is not None and diagram is not None and equation is not None
    assert scene.provenance is not None and scene.provenance.role == "image"
    assert diagram.mermaid_ok and diagram.mermaid_source and diagram.image_uri is None
    assert "Read aloud: T equals 2 pi the square root of L over g." in equation.alt_text
    assert equation.image_uri is not None
    assert png_size(run.store.read(equation.image_uri) or b"") == (640, 160)
    roles = {model["role"] for model in run.package.provenance.models}
    assert "image" in roles


def test_an_unsafe_image_leaves_its_segment_without_a_visual(orchestra: Build) -> None:
    run = orchestra("image_unsafe")
    assert run.start().status == "completed"
    visuals = {segment.segment_id: segment.visual for segment in run.package.segments}
    assert visuals["seg-001"] is None
    assert visuals["seg-002"] is not None and visuals["seg-002"].kind == "mermaid"
    assert [(e.code, e.subject) for e in run.state["errors"]] == [("image_unsafe", "seg-001")]
