"""Visuals in the full graph with fixture answers (spec 8.12 and 13.3)."""

from collections.abc import Callable

from tests.integration.orchestration import Orchestra

Build = Callable[..., Orchestra]


def test_an_unsafe_image_leaves_its_segment_without_a_visual(orchestra: Build) -> None:
    run = orchestra("image_unsafe")
    assert run.start().status == "completed"
    visuals = {segment.segment_id: segment.visual for segment in run.package.segments}
    assert visuals["seg-001"] is None
    assert visuals["seg-002"] is not None and visuals["seg-002"].kind == "mermaid"
    assert [(e.code, e.subject) for e in run.state["errors"]] == [("image_unsafe", "seg-001")]
