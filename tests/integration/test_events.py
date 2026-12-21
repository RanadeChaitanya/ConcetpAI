import json
import threading
import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import uvicorn
from app import sse
from contracts.models.api import RunEvent
from fastapi.testclient import TestClient

from tests.conftest import ClientFactory, sign_up
from tests.integration.data import add_events, set_run

STATUS = "run.status"


@pytest.fixture
def client(make_client: ClientFactory) -> TestClient:
    client = make_client()
    sign_up(client)
    return client


def new_run(client: TestClient) -> str:
    run_id: str = client.post("/v1/runs", json={"concept": "orbit"}).json()["run_id"]
    return run_id


def parse(body: str) -> list[RunEvent]:
    return [
        RunEvent.model_validate(json.loads(line.removeprefix("data: ")))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]


@pytest.fixture
def live_url(client: TestClient) -> Iterator[str]:
    """A real server: the test client only returns a response once it is complete."""
    config = uvicorn.Config(client.app, port=0, log_level="error")  # type: ignore[arg-type]
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


def test_finished_run_is_replayed_and_the_stream_ends(client: TestClient) -> None:
    run_id = new_run(client)
    add_events(client, run_id, (1, STATUS, {"phase": "created"}), (2, "run.completed", {}))
    set_run(client, run_id, status="completed")
    response = client.get(f"/v1/runs/{run_id}/events")
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.startswith("id: 1\n")
    assert [(event.seq, event.type) for event in parse(response.text)] == [
        (1, STATUS),
        (2, "run.completed"),
    ]


def test_last_event_id_replays_only_what_was_missed(client: TestClient) -> None:
    run_id = new_run(client)
    add_events(client, run_id, *((seq, STATUS, {}) for seq in range(1, 6)))
    set_run(client, run_id, status="completed")
    url = f"/v1/runs/{run_id}/events"
    replayed = client.get(url, headers={"Last-Event-ID": "3"})
    assert [event.seq for event in parse(replayed.text)] == [4, 5]
    assert client.get(url, headers={"Last-Event-ID": "x"}).status_code == 422


def read_live(client: TestClient, url: str, count: int, last_id: str | None = None) -> list[int]:
    headers = {"X-Learner-Token": client.headers["X-Learner-Token"]}
    if last_id:
        headers["Last-Event-ID"] = last_id
    seen: list[int] = []
    with httpx.stream("GET", url, headers=headers, timeout=10) as response:
        for line in response.iter_lines():
            seen += [event.seq for event in parse(line)]
            if len(seen) == count:
                break
    return seen


def test_reconnect_continues_a_live_run_without_gaps(
    client: TestClient, live_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sse, "POLL_S", 0.05)
    run_id = new_run(client)
    url = f"{live_url}/v1/runs/{run_id}/events"
    add_events(client, run_id, (1, STATUS, {}), (2, STATUS, {}))
    assert read_live(client, url, 2) == [1, 2]  # then the connection drops
    add_events(client, run_id, (3, STATUS, {}))
    writer = threading.Timer(0.3, add_events, (client, run_id, (4, STATUS, {})))
    writer.start()
    assert read_live(client, url, 2, last_id="2") == [3, 4]  # 3 was missed, 4 arrives live
    writer.join()


def test_quiet_stream_sends_heartbeats(
    client: TestClient, live_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sse.HEARTBEAT_S == 15
    monkeypatch.setattr(sse, "POLL_S", 0.05)
    monkeypatch.setattr(sse, "HEARTBEAT_S", 0.1)
    headers: dict[str, Any] = {"X-Learner-Token": client.headers["X-Learner-Token"]}
    url = f"{live_url}/v1/runs/{new_run(client)}/events"
    with httpx.stream("GET", url, headers=headers, timeout=10) as response:
        assert next(response.iter_lines()) == ": heartbeat"
