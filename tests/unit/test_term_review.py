"""Term review R3: the fixture answers in tests, the Phase 4 model client otherwise. No model."""

import json

from app.settings import Settings
from contracts.models.reviewer import TermReviewInput, TermReviewResult
from orchestrator.calls import JOBS, answer_schema
from orchestrator.clients.base import ModelRequest
from orchestrator.clients.fixtures import fixture_clients
from orchestrator.clients.llm import LlmClient
from orchestrator.clients.real import real_clients
from orchestrator.store import ObjectStore

from tests.conftest import ENV_EXAMPLE
from tests.llm_server import serve
from tests.unit.fixture_files import STAMPS

REVIEW = TermReviewInput(
    term_id="period",
    sense_label="period of a swing",
    sense_definition="The time for one full swing there and back.",
    example_sentence="The period is the time for one swing.",
    definition_script="swing " * 70,
    gloss="The time one full swing takes.",
)


def r3_request(settings: Settings) -> ModelRequest:
    job = JOBS["r3"]
    return ModelRequest(
        run_id="run",
        job="r3",
        subject="period",
        attempt=1,
        repair=False,
        model_id=getattr(settings, job.model),
        prompt_version=job.prompt_version,
        input=REVIEW.model_dump(),
        feedback=[],
        tool_results=[],
        temperature=job.temperature,
        top_p=job.top_p,
        max_tokens=job.max_tokens,
        timeout_s=5,
        schema=answer_schema(TermReviewResult, {"term_id": "period"}),
    )


def test_fixture_r3_answers_with_a_term_review() -> None:
    settings = Settings(_env_file=ENV_EXAMPLE)
    clients = fixture_clients(ObjectStore(settings), "pendulum")
    reply = clients.llm.call(r3_request(settings))
    stamps = {"term_id": "period", "provenance": STAMPS["provenance"]}
    result = TermReviewResult.model_validate(json.loads(reply.text) | stamps)
    assert (result.verdict, reply.model_version) == ("pass", "hand-written-fixture")


def test_real_r3_goes_to_the_review_server_with_its_prompt() -> None:
    with serve() as server:
        settings = Settings(_env_file=ENV_EXAMPLE, model_review_url=server.url)
        client = real_clients(settings).llm
        assert isinstance(client, LlmClient)
        client.call(r3_request(settings))
    [body] = server.bodies
    assert body["model"] == f"{settings.model_review_id}@{settings.model_review_revision}"
    assert body["response_format"]["json_schema"]["name"] == "r3"
    assert REVIEW.definition_script in body["messages"][1]["content"]
