"""The terms of a fixture run, read back through the API (spec 10 and the Phase 6 criteria)."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import sign_up
from tests.integration.orchestration import Orchestra

Build = Callable[..., Orchestra]


def test_each_term_names_the_segment_where_it_first_appears(
    orchestra: Build, make_client: Callable[..., TestClient]
) -> None:
    client = make_client()
    sign_up(client)
    run = orchestra()
    run.start()
    response = client.get(f"/v1/concepts/{run.package.concept_id}/terms", params={"depth": 1})
    terms = {term["term_id"]: term["segment_id"] for term in response.json()["terms"]}
    # seg-003 introduces two terms; no term is introduced twice in the fixture story.
    assert terms == {
        "pendulum": "seg-001",
        "restoring-force": "seg-002",
        "amplitude": "seg-003",
        "period": "seg-003",
    }
