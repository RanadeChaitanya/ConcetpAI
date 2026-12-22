"""Visuals with fixtures only (spec 5.10, 9.3, 13.3 and 16.7). No model is called."""

import json
from typing import Any

import pytest
from contracts.models.visual import VisualResult
from orchestrator.clients.base import ModelRequest, NotConfigured
from orchestrator.clients.fixtures import FIXTURES, FixtureClient
from orchestrator.clients.image import ImageClient
from orchestrator.clients.mermaid import MermaidClient, validate
from orchestrator.validators import IMAGE_MAX_BYTES, visual_issues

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
