"""Stand-in answers are validated against their contract, with one repair call (spec 9.1).

The real Caller and the real OpenAI-compatible client talk to a local stub. The audit records and
the object store are in-memory stand-ins, so no database is needed.
"""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from app.settings import Settings
from contracts.models.common import Provenance
from contracts.models.reviewer import ComparatorInput, ComparatorVerdict
from orchestrator.budget import Budget
from orchestrator.calls import Caller, SchemaError
from orchestrator.clients.base import Clients
from orchestrator.clients.openai_compatible import Endpoint, OpenAICompatibleClient
from orchestrator.records import digest
from orchestrator.state import BudgetLedger

from tests.conftest import ENV_EXAMPLE
from tests.llm_server import Server, serve

KEY_ENV = "TEST_STANDIN_KEY"
VALID = '{"verdict": "match", "mismatch_kind": [], "detail": null}'
INVALID = '{"verdict": "maybe"}'


class Records:
    def __init__(self) -> None:
        self.invalid: list[str] = []

    def add_call(self, *_: Any) -> bool:
        return True

    def mark_call_invalid(self, call_id: str) -> None:
        self.invalid.append(call_id)


class Store:
    def get(self, key: str) -> bytes | None:
        return None

    def put(self, key: str, data: bytes) -> None:
        pass


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    monkeypatch.setenv(KEY_ENV, "test-key")
    with serve() as state:
        yield state


def ask(server: Server, *answers: str) -> tuple[Any, Records]:
    server.queue = [(200, {"content": answer}, {}) for answer in answers]
    settings = Settings(
        _env_file=ENV_EXAMPLE,
        model_clients="openai_compatible",
        standin_small={"provider": "stub", "model_id": "mistral-small-test"},
    )
    llm = OpenAICompatibleClient(
        {"small": Endpoint("stub", "mistral-small-test", server.url, KEY_ENV)}
    )
    records = Records()
    caller = Caller(
        "run",
        Clients(llm, llm, llm, llm, llm, llm, llm),
        records,  # type: ignore[arg-type]
        Store(),  # type: ignore[arg-type]
        Budget(settings, BudgetLedger()),
        sleep=lambda _: None,
    )
    payload = ComparatorInput(segment_id="seg-001", restatement="r", narration_excerpt="n")
    log: list[Provenance] = []
    try:
        value: Any = caller.call(
            "comparator", payload, ComparatorVerdict, log=log, stamp={"segment_id": "seg-001"}
        )
    except SchemaError as error:
        value = error
    return value, records


def last_user_message(server: Server) -> str:
    return str(server.bodies[-1]["messages"][-1]["content"])


def test_a_valid_answer_needs_one_call(server: Server) -> None:
    value, records = ask(server, VALID)
    assert value == ComparatorVerdict(
        segment_id="seg-001", verdict="match", mismatch_kind=[], detail=None
    )
    assert len(server.bodies) == 1 and records.invalid == []
    assert server.bodies[0]["model"] == "mistral-small-test"


def test_an_invalid_then_valid_answer_is_repaired_once(server: Server) -> None:
    value, records = ask(server, INVALID, VALID)
    assert isinstance(value, ComparatorVerdict)
    assert len(server.bodies) == 2 and len(records.invalid) == 1
    # The repair call carries the validation errors and the schema again.
    assert "Your last answer was rejected" in last_user_message(server)
    assert "verdict" in last_user_message(server)
    assert "response_format" in server.bodies[1]


def test_two_invalid_answers_become_a_schema_error_with_the_raw_hash(server: Server) -> None:
    value, records = ask(server, INVALID, INVALID)
    assert isinstance(value, SchemaError)
    assert value.output_hash == digest(INVALID)
    assert len(server.bodies) == 2 and len(records.invalid) == 2


def test_an_answer_that_is_not_json_is_repaired(server: Server) -> None:
    value, _ = ask(server, "Sure! Here it is.", VALID)
    assert isinstance(value, ComparatorVerdict)
    assert json.loads(server.bodies[1]["messages"][0]["content"].rsplit("\n", 1)[-1])
