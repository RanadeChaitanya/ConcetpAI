"""A rate-limited run pauses and resumes, without a database: only the pause loop runs."""

from typing import Any

import pytest
from app.settings import Settings
from contracts.models.request import ConceptRequest
from orchestrator.clients.base import RateLimited, TransientError
from orchestrator.runner import Runner

from tests.conftest import ENV_EXAMPLE


def runner(outcomes: list[Exception | None], slept: list[float]) -> tuple[Runner, list[Any]]:
    settings = Settings(_env_file=ENV_EXAMPLE, rate_limit_max_pauses=2)
    used: list[Any] = []
    clients = object()

    class Paused(Runner):
        def advance(self, *args: Any) -> None:
            used.append(args[-1])
            outcome = outcomes.pop(0)
            if outcome:
                raise outcome

    # No database or store: advance(), the only part that needs them, is replaced.
    built = Paused(settings, None, None, lambda _: clients, slept.append)  # type: ignore[arg-type]
    return built, used


def test_a_rate_limited_run_pauses_then_resumes_with_the_same_clients() -> None:
    slept: list[float] = []
    built, used = runner([RateLimited(30), None], slept)
    built.advance_with_pauses("run", None, ConceptRequest(concept="pendulum"))
    assert slept == [30]
    assert len(used) == 2 and used[0] is used[1]


def test_a_run_that_stays_limited_fails_as_unavailable() -> None:
    slept: list[float] = []
    built, _ = runner([RateLimited(5), RateLimited(5), RateLimited(5)], slept)
    with pytest.raises(TransientError, match="still rate limited"):
        built.advance_with_pauses("run", None, ConceptRequest(concept="pendulum"))
    assert slept == [5, 5]
