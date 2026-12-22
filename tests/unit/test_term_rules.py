"""The term rules of sections 5.7 and 8.10 at their limits."""

from typing import Any

import pytest
from contracts.models.terms import TermEntry
from orchestrator.clients.fixtures import FIXTURES
from orchestrator.validators import term_issues
from pydantic import ValidationError

from tests.unit.fixture_files import load


def entry(**changes: Any) -> TermEntry:
    written = load(FIXTURES / "pendulum" / "term_writer.period.json", TermEntry)
    return TermEntry.model_validate(written.model_dump() | changes)


def codes(term: TermEntry, wpm: int) -> list[str]:
    return [issue.code for issue in term_issues(term, wpm)]


def test_gloss_is_at_most_160_characters() -> None:
    assert codes(entry(gloss="g" * 160), 140) == []
    with pytest.raises(ValidationError, match="160"):
        entry(gloss="g" * 161)


@pytest.mark.parametrize(
    ("words", "expected"),
    [(59, ["term_words"]), (60, []), (90, []), (91, ["term_words"])],
)
def test_definition_has_60_to_90_words(words: int, expected: list[str]) -> None:
    # At 180 words a minute even 91 words take about 30 s, so only the word count can fail.
    assert codes(entry(definition_script="swing " * words), 180) == expected


@pytest.mark.parametrize(("words", "expected"), [(74, []), (75, ["term_duration"])])
def test_estimate_is_at_most_32_seconds(words: int, expected: list[str]) -> None:
    # At 140 words a minute, 74 words take 31.7 s and 75 words 32.1 s (docs/DECISIONS.md).
    assert codes(entry(definition_script="swing " * words), 140) == expected


def test_one_example_and_one_contrast_are_needed() -> None:
    assert codes(entry(has_example=False, has_contrast=False), 140) == [
        "term_example",
        "term_contrast",
    ]
