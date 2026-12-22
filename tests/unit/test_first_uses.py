"""The terms list maps each term to the segment that introduces it first (spec 8.10)."""

from contracts.models.story import StoryDraft
from orchestrator.clients.fixtures import FIXTURES
from orchestrator.records import first_uses

from tests.unit.fixture_files import load


def test_a_term_belongs_to_its_first_segment() -> None:
    story = load(FIXTURES / "pendulum" / "storyteller.json", StoryDraft)
    segments = [segment.model_dump() for segment in story.segments]
    segments[4]["terms_introduced"] = ["period", "pendulum"]  # used again later
    story = StoryDraft.model_validate(story.model_dump() | {"segments": segments})
    assert list(first_uses(story).items()) == [
        ("pendulum", "seg-001"),
        ("restoring-force", "seg-002"),
        ("amplitude", "seg-003"),
        ("period", "seg-003"),
    ]
