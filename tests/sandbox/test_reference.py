"""Reference case (spec Section 14.4, step 4): run with the case's parameters and compare."""

from typing import Any

from contracts.models.simulation import ReferenceCase, SimParam
from playwright.sync_api import Browser
from sandbox.verify import param_problems, reference_problems, run_widget

from tests.sandbox.widgets import widget

CONTROLS = [SimParam(name="k", label="Rate", min=0, max=5, default=1, step=0.5)]


def case(value: float, at_t: float = 1, tolerance: float = 0.01, k: float = 3) -> ReferenceCase:
    expected = [{"series": "x", "at_t": at_t, "value": value, "tolerance": tolerance}]
    return ReferenceCase.model_validate({"params": {"k": k}, "expected": expected})


def trace() -> list[dict[str, Any]]:
    return [{"t": index / 20, "x": 3 * index / 20} for index in range(41)]


def test_inside_tolerance() -> None:
    assert reference_problems(case(3.005), trace()) == []


def test_outside_tolerance() -> None:
    assert reference_problems(case(3.1), trace()) == ["x at t=1.0 is 3, expected 3.1 +/- 0.01"]


def test_between_samples_is_interpolated() -> None:
    assert reference_problems(case(3.075, at_t=1.025, tolerance=1e-9), trace()) == []


def test_time_outside_the_trace() -> None:
    assert reference_problems(case(3, at_t=5), trace()) == ["No value of x at t=5.0"]


def test_unknown_or_out_of_range_parameter() -> None:
    assert param_problems({"k": 3}, CONTROLS) == []
    assert param_problems({"k": 6, "g": 1}, CONTROLS) == [
        "k=6 is outside [0.0, 5.0]",
        "g is not a control of the widget",
    ]


def test_reference_run_in_the_browser(browser: Browser) -> None:
    reference = case(3)
    run = run_widget(browser, widget(), reference.params)
    assert run.errors == []
    assert reference_problems(reference, run.trace) == []
    assert reference_problems(case(2), run.trace) != []
