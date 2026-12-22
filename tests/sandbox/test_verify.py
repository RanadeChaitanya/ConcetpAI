"""verify() runs steps 1 to 4 of Section 14.4 and fails each broken golden at the right stage."""

import pytest
from contracts.models.simulation import SandboxReport, SimSpec
from sandbox.verify import verify

from tests.sandbox.test_goldens import NAMES, golden
from tests.sandbox.widgets import widget

RK4_UPDATE = """  s.theta += (dt / 6) * (k1t + 2 * k2t + 2 * k3t + k4t);
  s.omega += (dt / 6) * (k1w + 2 * k2w + 2 * k3w + k4w);"""
# Explicit Euler gains energy on every swing.
EULER_UPDATE = """  s.theta += dt * k1t;
  s.omega += dt * k1w;"""


def changed(spec: SimSpec, old: str, new: str) -> SimSpec:
    assert old in spec.html
    return spec.model_copy(update={"html": spec.html.replace(old, new, 1)})


@pytest.mark.parametrize("name", NAMES)
def test_golden_passes(name: str) -> None:
    report = verify(golden(name), attempt=2)
    SandboxReport.model_validate(report.model_dump())
    assert report.failure is None
    assert (report.static_scan_ok, report.runtime_ok, report.reference_ok) == (True, True, True)
    assert report.runtime_errors == [] and report.reference_detail is None
    assert report.attempt == 2 and report.sim_id == f"golden:{name}"
    assert all(result.passed for result in report.invariant_results)
    assert len(report.invariant_results) == len(golden(name).invariants)
    assert report.series and report.duration_ms > 0


def test_energy_gaining_pendulum_fails_its_invariant() -> None:
    report = verify(changed(golden("pendulum"), RK4_UPDATE, EULER_UPDATE))
    assert report.failure is not None and report.failure.stage == "invariant"
    assert report.failure.message.startswith("energy is conserved: energy drifts")
    assert report.static_scan_ok and report.runtime_ok and not report.reference_ok
    energy = next(item for item in report.series if item.name == "energy")
    assert energy.drift_pct is not None and energy.drift_pct > 1


def test_wrong_reference_value_fails_the_reference() -> None:
    spec = golden("pendulum")
    expected = spec.reference_case.expected
    wrong = [expected[0].model_copy(update={"value": 0.1}), *expected[1:]]
    case = spec.reference_case.model_copy(update={"expected": wrong})
    report = verify(spec.model_copy(update={"reference_case": case}))
    assert report.failure is not None and report.failure.stage == "reference"
    assert report.failure.message.startswith("theta at t=1.0 is -0.0999")
    assert report.failure.message.endswith("expected 0.1 +/- 0.002")
    assert report.reference_detail == report.failure.message
    assert all(result.passed for result in report.invariant_results)


def test_reference_parameter_outside_the_controls_fails_the_reference() -> None:
    spec = golden("pendulum")
    case = spec.reference_case.model_copy(update={"params": {"length": 5.0, "amplitude": 0.1}})
    report = verify(spec.model_copy(update={"reference_case": case}))
    assert report.failure is not None and report.failure.stage == "reference"
    assert "length=5.0 is outside" in report.failure.message


def test_forbidden_fetch_fails_the_static_scan() -> None:
    spec = golden("projectile")
    marker = '"use strict";\n'
    line = spec.html[: spec.html.index(marker)].count("\n") + 2
    report = verify(changed(spec, marker, marker + 'fetch("https://example.com/");\n'))
    assert report.failure is not None and report.failure.stage == "static_scan"
    assert report.failure.message == "Forbidden identifier: fetch"
    assert report.failure.line == line
    assert not report.static_scan_ok and not report.runtime_ok and report.series == []


def test_exception_fails_the_runtime() -> None:
    spec = golden("collision").model_copy(update={"html": widget(seek='throw new Error("bad")')})
    report = verify(spec)
    assert report.failure is not None and report.failure.stage == "runtime"
    assert "bad" in report.failure.message and report.runtime_errors


def test_endless_loop_fails_with_a_timeout() -> None:
    spec = golden("collision").model_copy(update={"html": widget(seek="while (true) {}")})
    report = verify(spec)
    assert report.failure is not None and report.failure.stage == "timeout"
    assert not report.runtime_ok
