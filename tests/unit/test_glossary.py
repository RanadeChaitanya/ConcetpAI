"""The glossary_lookup tool (spec 6.1) on the mechanics fixture glossary."""

import json

import pytest
from contracts.models.terms import GlossaryEntry
from orchestrator.clients.fixtures import FIXTURES
from orchestrator.glossary import glossary_lookup

MECHANICS = FIXTURES / "glossary" / "mechanics.json"


@pytest.fixture
def glossary() -> list[GlossaryEntry]:
    entries = json.loads(MECHANICS.read_text(encoding="utf-8"))["entries"]
    return [GlossaryEntry.model_validate(entry) for entry in entries]


def ids(glossary: list[GlossaryEntry], query: str, limit: int = 5) -> list[str]:
    return [match.term_id for match in glossary_lookup(glossary, query, limit=limit)]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Momentum", ["momentum"]),
        ("momentim", ["momentum"]),  # a typo still matches the label
        ("center seeking force", ["centripetal-force"]),  # an alias
        ("kinetic-energy", ["kinetic-energy"]),  # the exact id, though the label differs
        ("kinetic energy", []),  # the id is matched exactly, not fuzzily
        ("torque", []),
    ],
)
def test_fuzzy_label_and_alias_then_exact_id(
    glossary: list[GlossaryEntry], query: str, expected: list[str]
) -> None:
    assert ids(glossary, query) == expected


def test_best_match_comes_first_and_the_default_limit_is_5(glossary: list[GlossaryEntry]) -> None:
    assert ids(glossary, "force") == [
        "force",
        "restoring-force",
        "net-force",
        "normal-force",
        "friction-force",
    ]
    assert len(ids(glossary, "force", limit=10)) == 7
    assert ids(glossary, "force", limit=1) == ["force"]


def test_domain_keeps_only_its_senses(glossary: list[GlossaryEntry]) -> None:
    [sport] = glossary_lookup(glossary, "momentum", domain="sport")
    assert [sense.sense_id for sense in sport.senses] == ["momentum-sport"]
    [both] = glossary_lookup(glossary, "momentum")
    assert len(both.senses) == 2
    assert glossary_lookup(glossary, "force", domain="sport") == []


@pytest.mark.parametrize(("query", "limit"), [("", 5), ("x" * 65, 5), ("force", 0), ("force", 11)])
def test_query_and_limit_are_checked(glossary: list[GlossaryEntry], query: str, limit: int) -> None:
    with pytest.raises(ValueError):
        glossary_lookup(glossary, query, limit=limit)


def test_lookup_never_creates_entries(glossary: list[GlossaryEntry]) -> None:
    before = [entry.model_copy(deep=True) for entry in glossary]
    assert glossary_lookup(glossary, "frequency") == []
    glossary_lookup(glossary, "force", domain="mechanics", limit=10)
    assert glossary == before
