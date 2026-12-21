from app.deps import sha256
from app.tables import Learner
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.conftest import ClientFactory


def stored(client: TestClient) -> Learner:
    with Session(client.app.state.engine) as session:  # type: ignore[attr-defined]
        return session.scalars(select(Learner)).one()


def test_create_learner_stores_only_the_token_hash(make_client: ClientFactory) -> None:
    client = make_client()
    response = client.post("/v1/learners")
    token = response.json()["token"]
    learner = stored(client)
    assert response.status_code == 200
    assert response.json() == {"learner_id": str(learner.id), "token": token}
    assert len(bytes.fromhex(token)) == 16
    assert learner.token_hash == sha256(token)
    assert learner.under_13 is False
    assert "HttpOnly" in response.headers["set-cookie"]


def test_under_13_is_stored(make_client: ClientFactory) -> None:
    client = make_client()
    client.post("/v1/learners", json={"under_13": True})
    assert stored(client).under_13 is True
