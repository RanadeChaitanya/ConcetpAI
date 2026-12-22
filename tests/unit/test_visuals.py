"""Visuals with fixtures only (spec 5.10, 9.3, 13.3 and 16.7). No model is called."""

import json
from typing import Any

import pytest
from contracts.models.visual import VisualResult
from orchestrator.clients.base import ModelRequest, NotConfigured
from orchestrator.clients.fixtures import FIXTURES, FixtureClient
from orchestrator.clients.image import ImageClient
from orchestrator.validators import visual_issues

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


def stamped(text: str, segment_id: str, kind: str) -> VisualResult:
    stamp = {"run_id": "run", "segment_id": segment_id, "kind": kind, "alt_text": "A swing."}
    stamp |= {"provenance": None} | ({"mermaid_source": None} if kind != "mermaid" else {})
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
