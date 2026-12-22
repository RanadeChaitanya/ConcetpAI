"""Serving simulations (spec Sections 10.3 and 14.5)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from app.tables import SimArtifactRow
from contracts.models.api import ApiError
from fastapi.testclient import TestClient
from httpx import Response

from tests.conftest import ClientFactory, sign_up
from tests.contracts.samples import SAMPLES
from tests.integration.data import add

SIM_ID = "run-1:seg-001"
HTML = SAMPLES["SimSpec"]["html"]
CSP = (
    "default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net "
    "https://cdnjs.cloudflare.com; style-src 'unsafe-inline'; img-src data: blob:; "
    "connect-src 'none'; frame-ancestors 'self'; sandbox allow-scripts"
)


@pytest.fixture
def client(make_client: ClientFactory) -> TestClient:
    client = make_client()
    sign_up(client)
    # A learner may have one active run, so every artifact of a test belongs to this one.
    run = client.post("/v1/runs", json={"concept": "orbit"}).json()
    client.app.state.run_id = run["run_id"]  # type: ignore[attr-defined]
    return client


def add_sim(client: TestClient, status: str, minutes_ago: int = 0) -> None:
    run_id = client.app.state.run_id  # type: ignore[attr-defined]
    created = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    row = SimArtifactRow(
        run_id=UUID(run_id),
        segment_id="seg-001",
        sim_id=SIM_ID,
        status=status,
        attempts=1,
        spec_json=SAMPLES["SimSpec"] if status != "static_fallback" else None,
        report_json=SAMPLES["SandboxReport"],
        object_uri=None,
        fallback_uri=None,
        created_at=created,
    )
    add(client, row)


def is_404(response: Response) -> bool:
    body = ApiError.model_validate(response.json())
    return response.status_code == 404 and body.error.code == "not_found"


def test_passed_simulation_is_served(client: TestClient) -> None:
    add_sim(client, "passed")
    response = client.get(f"/v1/simulations/{SIM_ID}")
    assert response.status_code == 200
    assert response.text == HTML
    assert response.headers["content-type"] == "text/html; charset=utf-8"


@pytest.mark.parametrize(
    ("header", "value"),
    [
        ("Content-Security-Policy", CSP),
        ("X-Content-Type-Options", "nosniff"),
        ("Cache-Control", "public, max-age=31536000, immutable"),
    ],
)
def test_header(client: TestClient, header: str, value: str) -> None:
    add_sim(client, "passed")
    assert client.get(f"/v1/simulations/{SIM_ID}").headers[header] == value


@pytest.mark.parametrize("status", ["human_review", "static_fallback"])
def test_unverified_simulation_is_never_served(client: TestClient, status: str) -> None:
    add_sim(client, status)
    assert is_404(client.get(f"/v1/simulations/{SIM_ID}"))


def test_newest_artifact_decides(client: TestClient) -> None:
    add_sim(client, "passed", minutes_ago=5)
    add_sim(client, "human_review")
    assert is_404(client.get(f"/v1/simulations/{SIM_ID}"))


def test_unknown_simulation(client: TestClient) -> None:
    assert is_404(client.get("/v1/simulations/run-9:seg-009"))


def test_learner_token_is_required(make_client: ClientFactory) -> None:
    response = make_client().get(f"/v1/simulations/{SIM_ID}")
    assert response.status_code == 401
