"""The canonical request cache with packages of real fixture runs (spec 10.3 and 12.2)."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import ClientFactory, sign_up
from tests.integration.orchestration import Orchestra

Build = Callable[..., Orchestra]
PENDULUM = {"concept": "pendulum", "prompt": "Playground examples"}


@pytest.fixture
def client(orchestra: Build, make_client: ClientFactory) -> TestClient:
    client = make_client()
    sign_up(client)
    return client


def finish_new_run(client: TestClient, orchestra: Build, **body: Any) -> str:
    created = client.post("/v1/runs", json={**PENDULUM, **body})
    assert created.status_code == 202, created.text
    run = orchestra()
    run.run_id = created.json()["run_id"]
    assert run.execute().status == "completed"
    return run.run_id


def served_run(client: TestClient, **body: Any) -> str:
    """Repeat a request, and return the run that made the package the learner then gets."""
    repeated = client.post("/v1/runs", json={**PENDULUM, **body})
    assert (repeated.status_code, repeated.json()["status"]) == (200, "completed")
    url = f"/v1/concepts/{repeated.json()['concept_id']}/packages/1"
    run_id: str = client.get(url).json()["provenance"]["run_id"]
    return run_id


def test_a_repeated_request_gets_the_existing_package(client: TestClient, orchestra: Build) -> None:
    run_id = finish_new_run(client, orchestra)
    assert served_run(client) == run_id
    # The same request once the text is normalized.
    assert served_run(client, concept="  PENDULUM ", prompt=" Playground   examples ") == run_id


def test_other_preferences_get_a_run_of_their_own(client: TestClient, orchestra: Build) -> None:
    first = finish_new_run(client, orchestra)
    second = finish_new_run(client, orchestra, prompt="Clock examples")
    assert second != first
    assert served_run(client, prompt="Clock examples") == second


def test_the_cache_never_serves_the_package_of_other_preferences(
    client: TestClient, orchestra: Build
) -> None:
    finish_new_run(client, orchestra)
    finish_new_run(client, orchestra, prompt="Clock examples")
    # The concept now serves the clock story, so the playground story is made again.
    again = finish_new_run(client, orchestra)
    assert served_run(client) == again


def test_a_request_with_a_lowered_depth_is_cached(client: TestClient, orchestra: Build) -> None:
    run_id = finish_new_run(client, orchestra, depth=3, time_s=120)
    assert served_run(client, depth=3, time_s=120) == run_id
