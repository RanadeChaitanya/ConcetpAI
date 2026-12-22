"""The fixture set covers every role and matches the contracts."""

import json
from pathlib import Path

import pytest
from contracts.models.architect import ArchitectPhaseAResult
from contracts.models.audio import AlignResult, TtsResult
from contracts.models.reviewer import (
    ComparatorVerdict,
    ReviewPhase1Result,
    ReviewReport,
    TermReviewResult,
)
from contracts.models.simulation import SandboxReport, SimClaimsResult, SimSpec
from contracts.models.story import SegmentPatch, StoryDraft
from contracts.models.terms import GlossaryEntry, TermEntry
from contracts.models.visual import VisualResult
from orchestrator.calls import JOBS
from orchestrator.clients.fixtures import FIXTURES
from orchestrator.nodes.story import SanitizerOutput
from pydantic import BaseModel

from tests.unit.fixture_files import load

MODELS: dict[str, type[BaseModel]] = {
    "architect_a": ArchitectPhaseAResult,
    "sanitizer": SanitizerOutput,
    "storyteller": StoryDraft,
    "revise": SegmentPatch,
    "r1": ReviewPhase1Result,
    "r2": ReviewReport,
    "r3": TermReviewResult,
    "r4": SimClaimsResult,
    "comparator": ComparatorVerdict,
    "term_writer": TermEntry,
    "maker": SimSpec,
    "sandbox": SandboxReport,
    "tts": TtsResult,
    "align": AlignResult,
    "image": VisualResult,
    "mermaid": VisualResult,
}
GLOSSARIES = {"glossary.json", "mechanics.json"}
FILES = [path for path in sorted(FIXTURES.rglob("*.json")) if path.name not in GLOSSARIES]
INVALID = ("reviewer_invalid", "comparator_invalid")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(FIXTURES).as_posix())
def test_fixture_matches_its_contract(path: Path) -> None:
    if path.parent.name in INVALID:
        with pytest.raises((ValueError, AttributeError)):
            load(path, MODELS[path.name.split(".")[0]])
    else:
        load(path, MODELS[path.name.split(".")[0]])


def test_every_role_has_a_fixture() -> None:
    covered = {path.name.split(".")[0] for path in FILES}
    # A mechanics story never searches the web, because it is not fact sensitive.
    assert covered == set(JOBS) - {"web_search"}


def test_fixtures_say_that_no_model_wrote_them() -> None:
    for path in FIXTURES.rglob("*.json"):
        note = json.loads(path.read_text(encoding="utf-8"))["note"]
        assert note == "Hand-written test fixture, not model output.", path


def test_glossary_fixture_matches_its_contract() -> None:
    content = json.loads((FIXTURES / "pendulum/glossary.json").read_text(encoding="utf-8"))
    for entry in content["entries"]:
        GlossaryEntry.model_validate(entry)
