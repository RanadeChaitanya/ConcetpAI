"""The glossary_lookup tool of section 6.1. It only reads the glossary."""

from difflib import SequenceMatcher

from contracts.models.terms import GlossaryEntry, GlossaryMatch

LIMIT_DEFAULT = 5
QUERY_CHARS = (1, 64)
LIMITS = (1, 10)
FUZZY_CUTOFF = 0.8


def normal(text: str) -> str:
    return " ".join(text.casefold().replace("-", " ").split())


def similarity(query: str, name: str) -> float:
    """Same words 1, the query as whole words of the name 0.9, else the edit ratio."""
    if query == name:
        return 1.0
    if f" {query} " in f" {name} ":
        return 0.9
    return SequenceMatcher(None, query, name).ratio()


def glossary_lookup(
    glossary: list[GlossaryEntry], query: str, domain: str | None = None, limit: int = LIMIT_DEFAULT
) -> list[GlossaryMatch]:
    """Fuzzy match on label and aliases, then exact match on term_id. Never creates entries.

    With a domain, only the senses used in that domain are returned.
    """
    if not QUERY_CHARS[0] <= len(query) <= QUERY_CHARS[1]:
        raise ValueError("the query must have 1 to 64 characters")
    if not LIMITS[0] <= limit <= LIMITS[1]:
        raise ValueError("the limit must be 1 to 10")
    wanted = normal(query)
    scored: list[tuple[float, GlossaryMatch]] = []
    for entry in glossary:
        senses = [s for s in entry.senses if domain is None or domain in s.domains]
        if not senses:
            continue
        score = max(similarity(wanted, normal(name)) for name in (entry.label, *entry.aliases))
        if score < FUZZY_CUTOFF:
            score = 0.5 if entry.term_id == query.strip() else 0.0
        if score:
            scored.append((score, GlossaryMatch(term_id=entry.term_id, senses=senses)))
    # sorted is stable, so equal scores keep glossary order.
    return [match for _, match in sorted(scored, key=lambda pair: -pair[0])][:limit]
