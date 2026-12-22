"""Timeouts use the monotonic clock: a step of the wall clock never fails a check."""

import subprocess
import time
from types import SimpleNamespace
from typing import Any

import pytest
import sandbox.verify as verify_module
from sandbox.verify import static_scan, verify

from tests.sandbox.test_goldens import golden

CLEAN = "<!doctype html><html><body><p>ok</p></body></html>"


def test_a_wall_clock_step_does_not_fail_verification(monkeypatch: pytest.MonkeyPatch) -> None:
    steps = iter(range(0, 10**9, 3600))  # the wall clock jumps an hour on every reading
    clock = SimpleNamespace(monotonic=time.monotonic, time=lambda: float(next(steps)))
    monkeypatch.setattr(verify_module, "time", clock)
    report = verify(golden("pendulum"))
    assert report.failure is None
    assert 0 < report.duration_ms < verify_module.WALL_LIMIT_S * 1000


def test_a_scan_interrupted_by_sleep_is_tried_once_more(monkeypatch: pytest.MonkeyPatch) -> None:
    real = subprocess.run
    calls: list[int] = []

    def run(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired("node", -1867.7)  # as seen after a machine sleep
        return real(*args, **kwargs)

    monkeypatch.setattr(verify_module.subprocess, "run", run)
    assert static_scan(CLEAN) is None
    assert len(calls) == 2


def test_a_scanner_that_hangs_still_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    def hang(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired("node", verify_module.SCAN_TIMEOUT_S)

    monkeypatch.setattr(verify_module.subprocess, "run", hang)
    with pytest.raises(subprocess.TimeoutExpired):
        static_scan(CLEAN)
