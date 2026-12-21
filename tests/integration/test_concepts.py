from typing import Any
from uuid import UUID, uuid4

import pytest
from app.tables import GlossarySenseRow, GlossaryTerm, GraphEdge, Term
from contracts.models.api import ApiError, ConceptSummary
from contracts.models.graph import ConceptGraph
from contracts.models.package import ConceptPackage
from fastapi.testclient import TestClient

from tests.conftest import ClientFactory, sign_up
from tests.contracts.samples import SAMPLES
from tests.integration.data import add, add_concept, add_package, set_run


@pytest.fixture
def client(make_client: ClientFactory) -> TestClient:
    client = make_client()
    sign_up(client)
    return client


def error(response: Any) -> tuple[int, str]:
    return response.status_code, ApiError.model_validate(response.json()).error.code


def test_package_is_404_then_409_while_generating_then_served(client: TestClient) -> None:
    concept_id = add_concept(client)
    url = f"/v1/concepts/{concept_id}/packages/1"
    assert error(client.get(url)) == (404, "not_found")
    assert error(client.get(f"/v1/concepts/{uuid4()}/packages/1")) == (404, "not_found")
    assert error(client.get(f"/v1/concepts/{concept_id}/packages/4")) == (422, "invalid_request")

    run_id = client.post("/v1/runs", json={"concept": "orbit"}).json()["run_id"]
    set_run(client, run_id, status="running", concept_id=concept_id)
    assert error(client.get(url)) == (409, "not_ready")
    # The run creates depth 1 only, so nobody should wait for depth 2.
    assert error(client.get(f"/v1/concepts/{concept_id}/packages/2")) == (404, "not_found")

    add_package(client, concept_id)
    response = client.get(url)
    assert response.status_code == 200
    assert ConceptPackage.model_validate(response.json()).concept_id == str(concept_id)


@pytest.mark.parametrize("linked", [False, True])  # the orchestrator links the concept late
def test_lowered_depth_is_the_one_that_is_generating(client: TestClient, linked: bool) -> None:
    concept_id = add_concept(client)
    body = {"concept": "Orbit", "depth": 3, "time_s": 240}  # time for depth 2 only
    run_id = client.post("/v1/runs", json=body).json()["run_id"]
    if linked:
        set_run(client, run_id, status="running", concept_id=concept_id)
    url = f"/v1/concepts/{concept_id}/packages"
    assert error(client.get(f"{url}/2")) == (409, "not_ready")
    assert error(client.get(f"/v1/concepts/{concept_id}/terms?depth=2")) == (409, "not_ready")
    # This run will never create these depths, so nobody should wait for them.
    assert error(client.get(f"{url}/1")) == (404, "not_found")
    assert error(client.get(f"{url}/3")) == (404, "not_found")
    # Nor any depth of another concept.
    other = add_concept(client, "slingshot")
    assert error(client.get(f"/v1/concepts/{other}/packages/2")) == (404, "not_found")

    client.post(f"/v1/runs/{run_id}/cancel")
    assert error(client.get(f"{url}/2")) == (404, "not_found")


def test_package_etag_is_the_version(client: TestClient) -> None:
    concept_id = add_concept(client)
    url = f"/v1/concepts/{concept_id}/packages/1"
    add_package(client, concept_id, version="1.0.0")
    assert client.get(url).headers["ETag"] == '"1.0.0"'
    unchanged = client.get(url, headers={"If-None-Match": 'W/"1.0.0"'})
    assert (unchanged.status_code, unchanged.content) == (304, b"")

    add_package(client, concept_id, version="1.1.0")
    updated = client.get(url, headers={"If-None-Match": '"1.0.0"'})
    assert (updated.status_code, updated.json()["version"]) == (200, "1.1.0")


def test_concept_summary(client: TestClient) -> None:
    concept_id = add_concept(client)
    add_package(client, concept_id, depth=2, duration_s=240.0)
    add_package(client, concept_id, depth=1, version="1.0.0", duration_s=110.0)
    add_package(client, concept_id, depth=1, version="1.1.0", duration_s=120.0)
    summary = ConceptSummary.model_validate(client.get(f"/v1/concepts/{concept_id}").json())
    assert summary.available_depths == [1, 2]
    assert summary.duration_by_depth == {1: 120.0, 2: 240.0}
    assert error(client.get(f"/v1/concepts/{uuid4()}")) == (404, "not_found")


def test_concept_terms_come_from_the_package(client: TestClient) -> None:
    concept_id = add_concept(client)
    url = f"/v1/concepts/{concept_id}/terms"
    assert error(client.get(url)) == (404, "not_found")
    add_package(client, concept_id)
    assert client.get(url, params={"depth": 1}).json() == {"terms": [SAMPLES["TermListItem"]]}


def term(sense_id: str, version: int = 1, status: str = "passed") -> Term:
    return Term(
        term_id="momentum",
        sense_id=sense_id,
        gloss=f"{sense_id} v{version}",
        definition_script="",
        audio_uri=None,
        duration_s=None,
        status=status,
        version=version,
    )


def sense(sense_id: str) -> GlossarySenseRow:
    return GlossarySenseRow(
        sense_id=sense_id, term_id="momentum", label=sense_id, definition="", domains=[]
    )


def test_term_returns_the_latest_passed_version(client: TestClient) -> None:
    glossary = GlossaryTerm(term_id="momentum", label="Momentum", domain="mechanics", aliases=[])
    add(client, glossary, sense("physics"), sense("sport"))
    add(client, term("physics"), term("physics", 2), term("physics", 3, "draft"))
    response = client.get("/v1/terms/momentum")
    assert (response.json()["label"], response.json()["gloss"]) == ("Momentum", "physics v2")
    assert "definition_script" not in response.json()

    add(client, term("sport"))
    assert error(client.get("/v1/terms/momentum")) == (409, "conflict")
    chosen = client.get("/v1/terms/momentum", params={"sense_id": "sport"})
    assert chosen.json()["gloss"] == "sport v1"
    assert error(client.get("/v1/terms/unknown")) == (404, "not_found")


def test_graph_shows_only_approved_edges(client: TestClient) -> None:
    ids = {name: add_concept(client, name) for name in ("orbit", "gravity", "rockets", "tides")}

    def edge(target: str, relation: str, status: str = "approved") -> GraphEdge:
        return GraphEdge(
            from_concept_id=ids["orbit"],
            to_concept_id=ids[target],
            relation=relation,
            status=status,
        )

    add(client, edge("gravity", "requires"), edge("rockets", "extends"))
    add(client, edge("tides", "contrasts_with", "proposed"))
    graph = ConceptGraph.model_validate(client.get(f"/v1/concepts/{ids['orbit']}/graph").json())
    assert [link.title for link in graph.prerequisites] == ["Gravity"]
    assert [link.title for link in graph.follow_ups] == ["Rockets"]


def test_endpoints_of_later_phases(client: TestClient) -> None:
    assert client.get("/v1/catalog").json() == {"items": [], "next_cursor": None}
    responses = [
        client.get("/v1/simulations/run-1:seg-001"),
        client.get("/v1/admin/review-queue"),
        client.post("/v1/admin/runs/1/decisions", json={}),
    ]
    assert [error(response) for response in responses] == [(404, "not_found")] * 3


def progress(concept_id: UUID, **values: Any) -> dict[str, Any]:
    return {**SAMPLES["ProgressUpdate"], "concept_id": str(concept_id), **values}


def test_progress_is_404_while_disabled(client: TestClient) -> None:
    concept_id = add_concept(client)
    saved = client.post("/v1/progress", json=progress(concept_id))
    assert error(saved) == (404, "not_found")
    assert error(client.get(f"/v1/progress/{concept_id}")) == (404, "not_found")


def test_progress_is_saved_per_learner_when_enabled(make_client: ClientFactory) -> None:
    client = make_client(progress_enabled=True)
    sign_up(client)
    concept_id = add_concept(client)
    url = f"/v1/progress/{concept_id}"
    assert client.post("/v1/progress", json=progress(concept_id)).status_code == 204
    latest = progress(concept_id, position_s=9.5, completed=True)
    assert client.post("/v1/progress", json=latest).status_code == 204
    assert client.get(url).json() == latest
    assert error(client.post("/v1/progress", json=progress(uuid4()))) == (404, "not_found")
    sign_up(client)
    assert error(client.get(url)) == (404, "not_found")


def test_reads_need_a_learner_token(make_client: ClientFactory) -> None:
    client = make_client()
    for path in ("catalog", f"concepts/{uuid4()}", "terms/momentum", f"progress/{uuid4()}"):
        assert error(client.get(f"/v1/{path}")) == (401, "unauthorized")
