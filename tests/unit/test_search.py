"""Web search through SearXNG (spec 6.3), against a local stub. Nothing leaves the machine."""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from contracts.models.reviewer import EvidenceItem, ReviewIssue, ReviewReport
from orchestrator.clients.base import ModelRequest, NotConfigured, TransientError
from orchestrator.clients.search import SearxngClient
from orchestrator.nodes.review import SearchInput, SearchResults, copied
from pydantic import ValidationError

from tests.contracts.samples import SAMPLES


@dataclass
class Searx:
    status: int = 200
    results: list[dict[str, Any]] = field(default_factory=list)
    queries: list[dict[str, list[str]]] = field(default_factory=list)
    url: str = ""


@pytest.fixture
def searx() -> Iterator[Searx]:
    state = Searx()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            state.queries.append(parse_qs(urlsplit(self.path).query))
            data = json.dumps({"results": state.results}).encode()
            self.send_response(state.status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_: Any) -> None:
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=http.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{http.server_port}"
    yield state
    http.shutdown()
    http.server_close()


def request(query: str = "pendulum period small angle", max_results: int = 2) -> ModelRequest:
    return ModelRequest(
        run_id="run",
        job="web_search",
        subject="",
        attempt=1,
        repair=False,
        model_id="web_search",
        prompt_version="web_search.v1",
        input={"query": query, "max_results": max_results},
        feedback=[],
        tool_results=[],
        temperature=0,
        top_p=1,
        max_tokens=0,
        timeout_s=5,
    )


def hit(n: int, content: str = "A pendulum's period depends on its length.") -> dict[str, Any]:
    return {"url": f"https://example.org/{n}", "title": f"t{n}", "content": content}


def test_results_are_capped_and_shortened(searx: Searx) -> None:
    searx.results = [hit(1, "x" * 500), hit(2), hit(3)]
    reply = SearxngClient(searx.url).call(request())
    results = SearchResults.model_validate_json(reply.text).results
    assert [r.url for r in results] == ["https://example.org/1", "https://example.org/2"]
    assert len(results[0].snippet) == 300 and results[0].published is None
    assert searx.queries == [{"q": ["pendulum period small angle"], "format": ["json"]}]


def test_searxng_errors(searx: Searx) -> None:
    searx.status = 503
    with pytest.raises(TransientError):
        SearxngClient(searx.url).call(request())
    searx.status = 403  # JSON format disabled in its settings
    with pytest.raises(NotConfigured, match="403"):
        SearxngClient(searx.url).call(request())


def test_a_query_has_at_most_12_words_and_5_results() -> None:
    SearchInput(query=" ".join(["w"] * 12), max_results=5)
    with pytest.raises(ValidationError):
        SearchInput(query=" ".join(["w"] * 13))
    with pytest.raises(ValidationError):
        SearchInput(query="pendulum", max_results=6)


def report(text: str) -> ReviewReport:
    sample = SAMPLES["ReviewReport"]
    issue = ReviewIssue(
        segment_id="seg-001",
        issue_type="inaccurate",
        explanation=text,
        suggested_fix=None,
        severity="minor",
    )
    evidence = EvidenceItem(url="https://example.org/1", claim_checked="period", supports=True)
    return ReviewReport.model_validate(
        {**sample, "issues": [issue.model_dump()], "evidence": [evidence.model_dump()]}
    )


SOURCE = "The period of a simple pendulum depends only on its length and on gravity."


def test_copying_more_than_a_few_words_of_a_result_is_refused() -> None:
    copy = "As noted, the period of a simple pendulum depends only on its length."
    assert copied(report(copy), [SOURCE])
    assert copied(report(copy), []) == []


def test_a_paraphrase_or_a_short_quote_passes() -> None:
    assert copied(report("Only length and gravity set how long one swing takes."), [SOURCE]) == []
    assert copied(report('It "depends only on its length", the source says.'), [SOURCE]) == []
