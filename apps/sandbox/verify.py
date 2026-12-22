"""Verification of simulation widgets (spec Section 14), without any model."""

import json
import math
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from contracts.models.simulation import (
    InvariantResult,
    InvariantSpec,
    ReferenceCase,
    SandboxReport,
    SeriesSummary,
    SimFailure,
    SimParam,
    SimSpec,
)
from playwright.sync_api import Browser, ConsoleMessage, Request, Route, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from sandbox.headers import CDN_HOSTS, SIM_HEADERS

HERE = Path(__file__).parent
SCAN_TIMEOUT_S = 30
RUNNER = (HERE / "runner.js").read_text(encoding="utf-8")
# Section 14.3. Each check (loading the page, one run) gets the CPU limit as wall time, which is
# at least the CPU time it used.
CPU_LIMIT_MS = 5_000
MEMORY_MB = 256
WALL_LIMIT_S = 180
SAMPLE_HZ = 20
MAX_DURATION_S = 60
# Never resolved: the route below answers it with the widget.
DOC_URL = "https://widget.sandbox.invalid/"

Sample = dict[str, Any]


class SandboxTimeout(Exception):
    """A check ran out of time."""


@dataclass
class Run:
    duration: float = 0.0
    trace: list[Sample] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def static_scan(html: str) -> SimFailure | None:
    """Section 14.1. The first finding, in document order, or None when the widget is clean."""
    done = scan(html)
    failures = json.loads(done.stdout)["failures"]
    if not failures:
        return None
    first = min(failures, key=lambda failure: failure["line"] or 0)
    return SimFailure(stage="static_scan", message=first["message"][:800], line=first["line"])


def scan(html: str) -> subprocess.CompletedProcess[bytes]:
    """The Node scanner. Its timeout runs on the monotonic clock, which on Windows keeps counting
    while the machine sleeps, so a sleep during a scan can use up the whole budget. One more try
    then decides: a scanner that really hangs times out twice."""
    for attempt in (1, 2):
        try:
            return subprocess.run(
                ["node", str(HERE / "static_scan.js")],
                input=html.encode(),
                capture_output=True,
                timeout=SCAN_TIMEOUT_S,
                check=True,
            )
        except subprocess.TimeoutExpired:
            if attempt == 2:
                raise
    raise AssertionError("unreachable")


def allowed_request(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme in ("data", "blob") or (
        parts.scheme == "https" and parts.hostname in CDN_HOSTS
    )


@contextmanager
def chromium() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        # The V8 heap limit is the only memory limit a browser flag can set (docs/decisions).
        browser = playwright.chromium.launch(args=[f"--js-flags=--max-old-space-size={MEMORY_MB}"])
        try:
            yield browser
        finally:
            browser.close()


def run_widget(
    browser: Browser, html: str, params: dict[str, float] | None = None, until: float | None = None
) -> Run:
    """Section 14.3: load the widget under the serving CSP, run it to `until`, read its trace."""
    result = Run()
    errors = result.errors

    def route(route: Route) -> None:
        url = route.request.url
        if url == DOC_URL:
            route.fulfill(body=html, content_type="text/html; charset=utf-8", headers=SIM_HEADERS)
        elif allowed_request(url):
            route.continue_()
        else:
            route.abort("blockedbyclient")

    def on_request(request: Request) -> None:
        # Fails closed: a request outside the allowlist fails the run even if it was stopped.
        if request.url != DOC_URL and not allowed_request(request.url):
            errors.append(f"Network request outside the allowlist: {request.url[:200]}")

    context = browser.new_context(service_workers="block")
    try:
        context.route("**/*", route)
        context.on("request", on_request)
        page = context.new_page()
        page.on("console", lambda message: on_console(message, errors))
        page.on("pageerror", lambda error: errors.append(f"Uncaught: {error.message}"))
        page.on("crash", lambda _: errors.append("The page crashed."))
        page.on("websocket", lambda socket: errors.append(f"WebSocket: {socket.url[:200]}"))
        try:
            page.goto(DOC_URL, timeout=CPU_LIMIT_MS)
        except PlaywrightTimeout as error:
            raise SandboxTimeout("The widget did not load within the CPU limit.") from error
        expression = f"({RUNNER.strip()})({json.dumps(params or {})}, {json.dumps(until)})"
        try:
            reply = context.new_cdp_session(page).send(
                "Runtime.evaluate",
                {"expression": expression, "returnByValue": True, "timeout": CPU_LIMIT_MS},
            )
        except PlaywrightError as error:
            if "terminated" in error.message:
                raise SandboxTimeout("A check ran longer than the CPU limit.") from error
            errors.append(f"The widget stopped: {error.message[:200]}")
            return result
        if "exceptionDetails" in reply:
            details = reply["exceptionDetails"]
            errors.append(f"Uncaught: {details.get('exception', details).get('description')}")
            return result
        value = reply["result"]["value"]
        result.duration, result.trace = value["duration"], value["trace"]
        if not (finite(result.duration) and 0 < result.duration <= MAX_DURATION_S):
            errors.append(f"duration() must be above 0 and at most {MAX_DURATION_S} s.")
        errors.extend(trace_problems(result.trace, value["end"]))
        return result
    finally:
        context.close()


def on_console(message: ConsoleMessage, errors: list[str]) -> None:
    if message.type == "error":
        errors.append(f"Console: {message.text[:300]}")


def trace_problems(trace: Any, end: float) -> list[str]:
    """No NaN or infinite values, and one sample per 1/SAMPLE_HZ s, within 10 percent."""
    if not isinstance(trace, list) or not all(isinstance(sample, dict) for sample in trace):
        return ["getTrace() did not return a list of samples."]
    problems = []
    for sample in trace:
        bad = [name for name, value in sample.items() if not finite(value)]
        if bad:
            problems.append(f"NaN or infinite value in {', '.join(bad)} at t={sample.get('t')}")
            break
    expected = end * SAMPLE_HZ + 1
    if abs(len(trace) - expected) > 0.1 * expected:
        problems.append(f"The trace has {len(trace)} samples, expected about {round(expected)}.")
    return problems


def finite(value: Any) -> bool:
    # NaN and infinity come back from the browser as null.
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def values(trace: list[Sample], series: str) -> list[float] | None:
    found = [sample.get(series) for sample in trace]
    if not found or not all(finite(value) for value in found):
        return None
    return [float(value) for value in found]  # type: ignore[arg-type]


def drift_pct(series: list[float]) -> float | None:
    """The largest change from the first value, in percent of it."""
    if series[0] == 0:
        return None
    return max(abs(value - series[0]) for value in series) / abs(series[0]) * 100


def summarize(trace: list[Sample]) -> list[SeriesSummary]:
    names = [name for name in trace[0] if name != "t"] if trace else []
    summaries = []
    for name in names:
        series = values(trace, name)
        if series:
            summaries.append(
                SeriesSummary(
                    name=name,
                    min=min(series),
                    max=max(series),
                    final=series[-1],
                    drift_pct=drift_pct(series),
                )
            )
    return summaries


def check_invariant(spec: InvariantSpec, trace: list[Sample]) -> InvariantResult:
    """Section 14.4, step 3."""

    def result(detail: str | None) -> InvariantResult:
        return InvariantResult(name=spec.name, passed=detail is None, detail=detail)

    if not trace or any(spec.series not in sample for sample in trace):
        return result(f"The trace has no series {spec.series}")
    series = values(trace, spec.series)
    if series is None:
        return result(f"{spec.series} has NaN or infinite values")
    times = [sample["t"] for sample in trace]
    if spec.rule == "finite":
        return result(None)
    if spec.rule == "max_abs_drift_pct":
        if spec.limit is None:
            return result("The rule needs a limit")
        drift = drift_pct(series)
        if drift is None:
            return result(f"{spec.series} starts at 0, so its drift is undefined")
        if drift > spec.limit:
            return result(f"{spec.series} drifts {drift:.3g}%, limit {spec.limit}%")
        return result(None)
    if spec.rule == "within_range":
        low = spec.min if spec.min is not None else -math.inf
        high = spec.max if spec.max is not None else math.inf
        for t, value in zip(times, series, strict=True):
            if not low <= value <= high:
                return result(f"{spec.series} is {value:.6g} at t={t}, outside [{low}, {high}]")
        return result(None)
    if spec.rule == "non_negative":
        for t, value in zip(times, series, strict=True):
            if value < 0:
                return result(f"{spec.series} is {value:.6g} at t={t}")
        return result(None)
    for index in range(1, len(series)):  # monotonic_non_decreasing
        if series[index] < series[index - 1]:
            return result(f"{spec.series} decreases at t={times[index]}")
    return result(None)


def param_problems(params: dict[str, float], controls: list[SimParam]) -> list[str]:
    """The reference parameters must be controls of the widget, within their range."""
    limits = {control.name: control for control in controls}
    problems = []
    for name, value in params.items():
        control = limits.get(name)
        if control is None:
            problems.append(f"{name} is not a control of the widget")
        elif not control.min <= value <= control.max:
            problems.append(f"{name}={value} is outside [{control.min}, {control.max}]")
    return problems


def value_at(trace: list[Sample], series: str, at_t: float) -> float | None:
    """Linear between the two samples around `at_t`; None outside the trace."""
    for before, after in zip(trace, trace[1:], strict=False):
        low, high = before["t"], after["t"]
        if low <= at_t <= high and finite(before.get(series)) and finite(after.get(series)):
            share = 0.0 if high == low else (at_t - low) / (high - low)
            return float(before[series] + share * (after[series] - before[series]))
    return None


def reference_problems(case: ReferenceCase, trace: list[Sample]) -> list[str]:
    """Section 14.4, step 4, on the trace of a run with `case.params`."""
    problems = []
    for expected in case.expected:
        value = value_at(trace, expected.series, expected.at_t)
        if value is None:
            problems.append(f"No value of {expected.series} at t={expected.at_t}")
        elif abs(value - expected.value) > expected.tolerance:
            problems.append(
                f"{expected.series} at t={expected.at_t} is {value:.6g}, "
                f"expected {expected.value} +/- {expected.tolerance}"
            )
    return problems


def verify(spec: SimSpec, attempt: int = 1) -> SandboxReport:
    """Section 14.4, steps 1 to 4. The claims review (R4) is a separate job."""
    started = time.monotonic()

    def report(failure: SimFailure | None, **values: Any) -> SandboxReport:
        fields: dict[str, Any] = {
            "static_scan_ok": True,
            "runtime_ok": True,
            "runtime_errors": [],
            "series": [],
            "invariant_results": [],
            "reference_ok": failure is None,
            "reference_detail": None,
            **values,
        }
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return SandboxReport(
            sim_id=spec.sim_id, attempt=attempt, duration_ms=elapsed_ms, failure=failure, **fields
        )

    def check_time() -> None:
        if time.monotonic() - started > WALL_LIMIT_S:
            raise SandboxTimeout(f"Verification took longer than {WALL_LIMIT_S} s.")

    def runtime_failure(errors: list[str]) -> SandboxReport:
        failure = SimFailure(stage="runtime", message="; ".join(errors)[:800])
        return report(failure, runtime_ok=False, runtime_errors=errors)

    failure = static_scan(spec.html)
    if failure:
        return report(failure, static_scan_ok=False, runtime_ok=False)
    try:
        with chromium() as browser:
            run = run_widget(browser, spec.html)
            if run.errors:
                return runtime_failure(run.errors)
            results = [check_invariant(invariant, run.trace) for invariant in spec.invariants]
            done = {"series": summarize(run.trace), "invariant_results": results}
            broken = [f"{result.name}: {result.detail}" for result in results if not result.passed]
            if broken:
                failure = SimFailure(stage="invariant", message="; ".join(broken)[:800])
                return report(failure, **done)
            problems = param_problems(spec.reference_case.params, spec.controls)
            if not problems:
                check_time()
                reference = run_widget(browser, spec.html, spec.reference_case.params)
                if reference.errors:
                    return runtime_failure(reference.errors)
                problems = reference_problems(spec.reference_case, reference.trace)
            check_time()
    except SandboxTimeout as error:
        failure = SimFailure(stage="timeout", message=str(error))
        return report(failure, runtime_ok=False)
    if problems:
        detail = "; ".join(problems)[:800]
        failure = SimFailure(stage="reference", message=detail)
        return report(failure, reference_detail=detail, **done)
    return report(None, **done)
