"""The terms of a fixture run, read back through the API (spec 10 and the Phase 6 criteria)."""

from collections.abc import Callable

from app.tables import Term
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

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


def test_term_audio_stays_empty_until_phase_8(orchestra: Build) -> None:
    run = orchestra()
    run.start()
    assert [term.audio_url for term in run.package.terms] == [None] * 4
    with Session(run.engine) as session:
        rows = session.execute(select(Term.audio_uri, Term.duration_s)).all()
    assert [tuple(row) for row in rows] == [(None, None)] * 4
