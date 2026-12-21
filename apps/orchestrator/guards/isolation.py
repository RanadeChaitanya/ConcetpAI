"""Hard stops that keep each reviewer job blind to what it must not see (spec 9.4)."""

import re
from collections.abc import Iterator, Mapping
from typing import Any

from contracts.models.reviewer import ComparatorInput, ReviewPhase1Input, ReviewPhase2Input

LATEX = re.compile(
    r"\\[a-zA-Z]+"  # \frac, \sum, \alpha
    r"|[\^_]\{"  # x^{2}, v_{0}
    r"|[A-Za-z0-9)\]]\s*\^\s*[\w(+-]"  # x^2
    r"|\b[A-Za-z]_[A-Za-z0-9]+\b"  # v_0, but not snake_case words
)


class IsolationViolation(Exception):
    pass


def strings(node: Any, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from strings(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from strings(value, f"{path}[{index}]")


def review_phase1_input(data: Mapping[str, Any]) -> ReviewPhase1Input:
    return ReviewPhase1Input.model_validate(data)


def review_phase2_input(data: Mapping[str, Any]) -> ReviewPhase2Input:
    validated = ReviewPhase2Input.model_validate(data)
    for path, value in strings(validated.model_dump()):
        if LATEX.search(value):
            # The path only: learner and story text must not reach the logs.
            raise IsolationViolation(f"LaTeX-like content in reviewer phase 2 input at {path}")
    return validated


def comparator_input(data: Mapping[str, Any]) -> ComparatorInput:
    return ComparatorInput.model_validate(data)
