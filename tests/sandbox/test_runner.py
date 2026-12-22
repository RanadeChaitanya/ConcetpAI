"""Playwright runner (spec Section 14.3) with network egress blocked at the route level."""

import pytest
from playwright.sync_api import Browser
from sandbox.verify import SandboxTimeout, allowed_request, run_widget

from tests.sandbox.widgets import widget


def errors(browser: Browser, html: str) -> list[str]:
    return run_widget(browser, html).errors


def test_clean_run(browser: Browser) -> None:
    run = run_widget(browser, widget())
    assert run.errors == []
    assert run.duration == 2
    assert len(run.trace) == 41
    assert run.trace[-1] == {"t": 2, "x": 2}


def test_params_and_end_time(browser: Browser) -> None:
    run = run_widget(browser, widget(), {"k": 3}, until=1)
    assert run.trace[-1] == {"t": 1, "x": 3}


def test_console_error(browser: Browser) -> None:
    assert errors(browser, widget(load='console.error("bad")')) == ["Console: bad"]


def test_uncaught_exception_at_load(browser: Browser) -> None:
    assert any("Uncaught" in error for error in errors(browser, widget(load="null.x;")))


def test_uncaught_exception_in_a_check(browser: Browser) -> None:
    found = errors(browser, widget(seek='throw new Error("broken seek")'))
    assert any("broken seek" in error for error in found)


@pytest.mark.parametrize("value", ["NaN", "1 / 0", "-Infinity"])
def test_non_finite_values(browser: Browser, value: str) -> None:
    found = errors(browser, widget(series=f"{{ x: t > 1 ? {value} : t }}"))
    assert any("NaN or infinite value in x" in error for error in found)


def test_sample_count_outside_ten_percent(browser: Browser) -> None:
    assert any("samples" in error for error in errors(browser, widget(hz=10)))


def test_sample_count_within_ten_percent(browser: Browser) -> None:
    assert errors(browser, widget(hz=21)) == []


def test_missing_playback_api(browser: Browser) -> None:
    found = errors(browser, widget(load="delete window.sim.getTrace;"))
    assert any("window.sim.getTrace is missing" in error for error in found)


def test_duration_above_sixty_seconds(browser: Browser) -> None:
    found = run_widget(browser, widget(duration=61), until=1).errors
    assert any("duration()" in error for error in found)


def test_endless_check_is_stopped(browser: Browser) -> None:
    with pytest.raises(SandboxTimeout):
        run_widget(browser, widget(seek="while (true) {}"))


def test_endless_load_is_stopped(browser: Browser) -> None:
    with pytest.raises(SandboxTimeout):
        run_widget(browser, widget(load="while (true) {}"))


def test_fetch_is_blocked_by_the_csp(browser: Browser) -> None:
    found = errors(browser, widget(load='fetch("https://example.com/x").catch(() => {});'))
    assert any("Content Security Policy" in error for error in found)


def test_image_from_another_origin_is_blocked(browser: Browser) -> None:
    load = 'const img = new Image(); img.src = "https://example.com/x.png";'
    assert any("Content Security Policy" in error for error in errors(browser, widget(load=load)))


def test_navigation_away_fails_closed(browser: Browser) -> None:
    found = errors(browser, widget(load='location.href = "https://example.com/";'))
    assert any("outside the allowlist: https://example.com/" in error for error in found)


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js", True),
        ("https://cdnjs.cloudflare.com/ajax/libs/x/1.0.0/x.js", True),
        ("data:image/png;base64,AAAA", True),
        ("http://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js", False),
        ("https://cdn.jsdelivr.net.evil.example/x.js", False),
        ("https://example.com/", False),
    ],
)
def test_allowlist(url: str, allowed: bool) -> None:
    assert allowed_request(url) is allowed
