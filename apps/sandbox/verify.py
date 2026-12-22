"""Verification of simulation widgets (spec Section 14), without any model."""

import json
import math
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from contracts.models.simulation import SimFailure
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
    done = subprocess.run(
        ["node", str(HERE / "static_scan.js")],
        input=html.encode(),
        capture_output=True,
        timeout=SCAN_TIMEOUT_S,
        check=True,
    )
    failures = json.loads(done.stdout)["failures"]
    if not failures:
        return None
    first = min(failures, key=lambda failure: failure["line"] or 0)
    return SimFailure(stage="static_scan", message=first["message"][:800], line=first["line"])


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
