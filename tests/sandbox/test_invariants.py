"""Invariant rules (spec Section 14.4, step 3): one passing and one failing trace per rule."""

from typing import Any

import pytest
from contracts.models.simulation import InvariantSpec
from sandbox.verify import check_invariant, summarize


def trace(*values: Any) -> list[dict[str, Any]]:
    return [{"t": index / 20, "e": value} for index, value in enumerate(values)]


def check(rule: str, values: list[Any], **bounds: float) -> str | None:
    spec = InvariantSpec(name="energy", series="e", rule=rule, **bounds)  # type: ignore[arg-type]
    result = check_invariant(spec, trace(*values))
    assert result.name == "energy"
    assert result.passed is (result.detail is None)
    return result.detail


@pytest.mark.parametrize(
    ("rule", "values", "bounds"),
    [
        ("max_abs_drift_pct", [10, 10.05, 9.95], {"limit": 1}),
        ("within_range", [0, 0.5, 1], {"min": 0, "max": 1}),
        ("within_range", [-5, 100], {"min": -5}),
        ("non_negative", [0, 1, 0], {}),
        ("monotonic_non_decreasing", [0, 0, 1, 2], {}),
        ("finite", [1, -1e300, 0], {}),
    ],
)
def test_rule_passes(rule: str, values: list[Any], bounds: dict[str, float]) -> None:
    assert check(rule, values, **bounds) is None


@pytest.mark.parametrize(
    ("rule", "values", "bounds", "words"),
    [
        ("max_abs_drift_pct", [10, 10.2, 10.11], {"limit": 1}, "drifts 2%"),
        ("max_abs_drift_pct", [0, 1], {"limit": 1}, "starts at 0"),
        ("max_abs_drift_pct", [1, 1], {}, "needs a limit"),
        ("within_range", [0, 1.5], {"min": 0, "max": 1}, "outside [0.0, 1.0]"),
        ("within_range", [0, -1], {"min": 0}, "at t=0.05"),
        ("non_negative", [1, -0.001], {}, "is -0.001"),
        ("monotonic_non_decreasing", [0, 1, 0.999], {}, "decreases at t=0.1"),
        ("finite", [1, None], {}, "NaN or infinite"),
    ],
)
def test_rule_fails(rule: str, values: list[Any], bounds: dict[str, float], words: str) -> None:
    detail = check(rule, values, **bounds)
    assert detail is not None and words in detail


def test_missing_series_fails() -> None:
    spec = InvariantSpec(name="energy", series="other", rule="finite")
    assert check_invariant(spec, trace(1, 2)).detail == "The trace has no series other"


def test_summary() -> None:
    summary = summarize([{"t": 0, "e": 10, "x": 0}, {"t": 1, "e": 9, "x": 2}])
    assert [item.model_dump() for item in summary] == [
        {"name": "e", "min": 9, "max": 10, "final": 9, "drift_pct": 10},
        {"name": "x", "min": 0, "max": 2, "final": 2, "drift_pct": None},
    ]
