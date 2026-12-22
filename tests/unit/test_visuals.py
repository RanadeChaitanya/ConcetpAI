"""Visuals with fixtures only (spec 5.10, 9.3, 13.3 and 16.7). No model is called."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from contracts.models.story import StoryDraft
from contracts.models.visual import VisualRequest, VisualResult
from orchestrator.alt_text import equation_alt_text, spoken_latex
from orchestrator.clients.base import ModelRequest, NotConfigured
from orchestrator.clients.fixtures import FIXTURES, FixtureClient
from orchestrator.clients.image import ImageClient
from orchestrator.clients.mermaid import MermaidClient, validate
from orchestrator.context import Node
from orchestrator.guards.output_guard import (
    FixtureImageClassifier,
    RealImageClassifier,
    image_classifier,
)
from orchestrator.nodes.media import visual_requests, visualize
from orchestrator.state import VisualState
from orchestrator.validators import IMAGE_MAX_BYTES, visual_issues

from tests.unit.fixture_files import load

PENDULUM = FIXTURES / "pendulum"


class MemoryStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: bytes) -> str:
        self.objects[key] = data
        return f"s3://test/{key}"

    def read(self, uri: str) -> bytes | None:
        return self.objects.get(uri.removeprefix("s3://test/"))


def model_request(job: str, subject: str, **input: Any) -> ModelRequest:
    return ModelRequest(
        run_id="run",
        job=job,
        subject=subject,
        attempt=1,
        repair=False,
        model_id=job,
        prompt_version=f"{job}.v1",
        input=input,
        feedback=[],
        tool_results=[],
        temperature=0,
        top_p=1,
        max_tokens=0,
        timeout_s=10,
    )


def stamped(text: str, segment_id: str, kind: str, source: str | None = None) -> VisualResult:
    stamp = {"run_id": "run", "segment_id": segment_id, "kind": kind, "alt_text": "A swing."}
    stamp |= {"provenance": None, "mermaid_source": source}
    return VisualResult.model_validate(json.loads(text) | stamp)


# Image interface


@pytest.mark.parametrize(("segment_id", "kind"), [("seg-001", "scene"), ("seg-004", "equation")])
def test_the_fixture_images_pass_the_validator(segment_id: str, kind: str) -> None:
    store = MemoryStore()
    reply = FixtureClient([PENDULUM], store).call(model_request("image", segment_id))
    result = stamped(reply.text, segment_id, kind)
    assert result.image_uri is not None
    assert visual_issues(result, store.read(result.image_uri)) == []


def test_the_real_image_client_is_not_built() -> None:
    with pytest.raises(NotConfigured):
        ImageClient().call(model_request("image", "seg-001"))


# Mermaid validation in Node (the real parser, not a fixture)


@pytest.mark.parametrize(
    ("source", "ok"),
    [
        ("flowchart LR\n  A[Pulled back] --> B[Through the middle]", True),
        ("sequenceDiagram\n  Weight->>Middle: pulled back", True),
        ("flowchart LR\n  A -->", False),  # syntax error
        ("", False),  # empty source
        ("   \n ", False),  # only whitespace
        ("pendulumDiagram\n  A --> B", False),  # unknown diagram type
        ("flowchart LR\n  A[open bracket --> B", False),  # unclosed label
    ],
)
def test_mermaid_rules(source: str, ok: bool) -> None:
    valid, error = validate(source)
    assert valid is ok
    assert (error is None) is ok


def test_the_fixture_story_diagram_parses() -> None:
    story = json.loads((PENDULUM / "storyteller.json").read_text(encoding="utf-8"))
    [source] = [
        s["visual"]["spec"]
        for s in story["replies"][-1]["response"]["segments"]
        if s["visual"]["kind"] == "mermaid"
    ]
    assert validate(source) == (True, None)


def test_the_mermaid_client_rejects_an_invalid_diagram() -> None:
    client = MermaidClient()
    for source, ok, codes in [
        ("flowchart LR\n  A --> B", True, []),
        ("flowchart LR\n  A -->", False, ["mermaid_invalid"]),
    ]:
        reply = client.call(model_request("mermaid", "seg-002", spec=source))
        result = stamped(reply.text, "seg-002", "mermaid", source)
        assert result.mermaid_ok is ok
        assert [issue.code for issue in visual_issues(result, None)] == codes


# Image validator (spec 9.3): PNG, the requested size, under 2 MB, transparent for equations


def image(kind: str = "scene", **changes: Any) -> VisualResult:
    width, height = (1280, 720) if kind == "scene" else (640, 160)
    values = {"run_id": "r", "segment_id": "seg-001", "kind": kind, "image_uri": "x"}
    values |= {"mermaid_source": None, "mermaid_ok": None, "alt_text": "A swing."}
    values |= {"width": width, "height": height, "provenance": None}
    return VisualResult.model_validate(values | changes)


def codes(result: VisualResult, data: bytes | None) -> list[str]:
    return [issue.code for issue in visual_issues(result, data)]


SCENE = (PENDULUM / "image.png").read_bytes()
EQUATION = (PENDULUM / "equation.png").read_bytes()


def test_an_image_must_be_a_png() -> None:
    assert codes(image(), SCENE) == []
    assert codes(image(), b"\xff\xd8\xff\xe0 a JPEG") == ["image_format"]
    assert codes(image(), SCENE[:20]) == ["image_format"]
    assert codes(image(), None) == ["image_format"]


def test_the_dimensions_must_match_the_request() -> None:
    assert codes(image(height=721), SCENE) == ["image_size"]
    # A scene is always 1280 x 720 (spec 5.10), even when the worker reports another size.
    assert codes(image(width=640, height=160), EQUATION) == ["image_size"]
    assert codes(image("equation"), EQUATION) == []
    assert codes(image("equation", width=1280, height=720), EQUATION) == ["image_size"]


def test_the_file_must_be_under_2_mb() -> None:
    assert codes(image(), SCENE + b"\0" * (IMAGE_MAX_BYTES - 1 - len(SCENE))) == []
    assert codes(image(), SCENE + b"\0" * (IMAGE_MAX_BYTES - len(SCENE))) == ["image_bytes"]


def test_an_equation_image_must_be_transparent() -> None:
    assert codes(image("equation", width=1280, height=720), SCENE) == ["image_opaque"]
    # An RGB image with a tRNS chunk before its data is transparent too.
    trns = b"\0\0\0\x02tRNS\0\0\0\0"
    at = SCENE.find(b"IDAT") - 4
    assert codes(image("equation", width=1280, height=720), SCENE[:at] + trns + SCENE[at:]) == []


# The image safety check (spec 13.3), with the fixture classifier

UNSAFE_SCENARIO = PENDULUM / "scenarios" / "image_unsafe"


class FixtureCaller:
    """Answers node.call from the fixture files, stamped as the real caller does."""

    def __init__(self, folders: list[Path], store: MemoryStore) -> None:
        self.client = FixtureClient(folders, store)
        self.jobs: list[str] = []

    def call(self, job: str, payload: Any, schema: Any, **options: Any) -> Any:
        self.jobs.append(job)
        reply = self.client.call(model_request(job, options["subject"], **payload.model_dump()))
        return schema.model_validate(
            json.loads(reply.text) | options["stamp"] | {"provenance": None}
        )


def run_visualize(state: VisualState, *folders: Path) -> tuple[Node, FixtureCaller, Any]:
    store = MemoryStore()
    caller = FixtureCaller([*folders, PENDULUM], store)
    settings = SimpleNamespace(model_clients="fixtures")
    node = Node("visualize", SimpleNamespace(caller=caller, store=store, settings=settings))
    return node, caller, visualize(node, state)


def scene_request() -> VisualRequest:
    return VisualRequest(
        run_id="run",
        segment_id="seg-001",
        kind="scene",
        spec="A child on a park swing.",
        alt_text="A child on a swing, seen from the side.",
        style_profile="app-default",
    )


def test_the_classifiers() -> None:
    assert FixtureImageClassifier().unsafe(SCENE) is False
    assert FixtureImageClassifier().unsafe((UNSAFE_SCENARIO / "unsafe.png").read_bytes()) is True
    with pytest.raises(NotConfigured):
        RealImageClassifier().unsafe(SCENE)
    real = image_classifier(SimpleNamespace(model_clients="real"))
    assert isinstance(real, RealImageClassifier)


def test_a_safe_image_is_kept() -> None:
    node, caller, update = run_visualize({"request": scene_request(), "mermaid": False})
    assert caller.jobs == ["image"]
    assert update["visuals"]["seg-001"].kind == "scene"
    assert node.errors == []


def test_an_unsafe_image_falls_back_to_no_visual() -> None:
    state: VisualState = {"request": scene_request(), "mermaid": False}
    node, caller, update = run_visualize(state, UNSAFE_SCENARIO)
    assert update == {"visuals": {}}
    assert caller.jobs == ["image"]
    assert [error.code for error in node.errors] == ["image_unsafe"]
    assert node.events[-1].payload == {"segment_id": "seg-001", "status": "missing"}


def test_an_unsafe_image_falls_back_to_a_diagram() -> None:
    source = "flowchart LR\n  A[Pulled back] --> B[Through the middle]"
    state: VisualState = {"request": scene_request(), "mermaid": False, "fallback_mermaid": source}
    node, caller, update = run_visualize(state, UNSAFE_SCENARIO)
    assert caller.jobs == ["image", "mermaid"]
    diagram = update["visuals"]["seg-001"]
    assert (diagram.kind, diagram.mermaid_source, diagram.image_uri) == ("mermaid", source, None)
    assert diagram.alt_text == scene_request().alt_text
    assert [error.code for error in node.errors] == ["image_unsafe"]
    assert node.events[-1].payload == {"segment_id": "seg-001", "status": "ready"}


# Alt text (spec 5.10 and 16.7)


@pytest.mark.parametrize(
    ("latex", "reading"),
    [
        (r"T = 2\pi\sqrt{\frac{L}{g}}", "T equals 2 pi the square root of L over g"),
        (r"E = mc^2", "E equals mc squared"),
        (r"F = -kx", "F equals minus kx"),
        (r"x_{n+1} \approx x^{3}", "x sub n plus 1 is about x to the power of 3"),
        (r"\left( a \cdot b \right)", "a times b"),
    ],
)
def test_the_spoken_reading_of_latex(latex: str, reading: str) -> None:
    assert spoken_latex(latex) == reading


def test_equation_alt_text_includes_the_spoken_reading() -> None:
    latex = r"E = mc^2"
    assert equation_alt_text("Energy and mass.", latex) == (
        "Energy and mass. Read aloud: E equals mc squared."
    )
    assert equation_alt_text("", latex) == "Read aloud: E equals mc squared."
    already = "Read aloud: e equals mc squared"
    assert equation_alt_text(already, latex) == already


def test_the_equation_request_carries_the_spoken_reading() -> None:
    story = load(PENDULUM / "storyteller.json", StoryDraft)
    state: Any = {"run_id": "run", "story": story, "sim_status": {}}
    requests = {r["request"].segment_id: r for r in visual_requests(state, "app-default")}
    assert sorted(requests) == ["seg-001", "seg-002", "seg-004"]
    equation = requests["seg-004"]["request"]
    assert (equation.kind, equation.spec) == ("equation", r"T = 2\pi\sqrt{\frac{L}{g}}")
    assert equation.alt_text.startswith("The period equals two pi")
    assert equation.alt_text.endswith("Read aloud: T equals 2 pi the square root of L over g.")


@pytest.mark.parametrize("kind", ["scene", "equation", "mermaid"])
def test_every_visual_needs_alt_text(kind: str) -> None:
    data = {"scene": SCENE, "equation": EQUATION, "mermaid": None}[kind]
    extra = {"image_uri": None, "mermaid_source": "flowchart LR", "mermaid_ok": True}
    result = image(kind, **(extra if kind == "mermaid" else {}))
    assert codes(result, data) == []
    for empty in ("", "  \n"):
        assert codes(result.model_copy(update={"alt_text": empty}), data) == ["alt_text_missing"]
