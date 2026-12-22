"""One chat client for any OpenAI-compatible provider. Each role has its own endpoint and key."""

import json
import os
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx
from app.settings import STANDIN_ROLES, Settings

from orchestrator.calls import JOBS
from orchestrator.clients.base import (
    Clients,
    ModelReply,
    ModelRequest,
    NotConfigured,
    RateLimited,
    ToolCall,
    TransientError,
)
from orchestrator.clients.fixtures import fixture_clients
from orchestrator.clients.llm import arguments, messages, output_rules
from orchestrator.clients.mermaid import MermaidClient
from orchestrator.records import digest
from orchestrator.state import RunFailed
from orchestrator.store import ObjectStore

# The workers that have no real build yet. A stand-in run says so in its report.
FIXTURE_WORKERS = ("tts", "align", "image", "sandbox", "search")

BACKOFF_START_S = 2.0
BACKOFF_CAP_S = 60.0
MAX_RETRIES = 6
RATE_LIMITED = (429, 503)


def backoff_s(retry: int, jitter: float) -> float:
    """Doubles from 2 s up to 60 s. Half is random, so parallel calls spread out."""
    base = min(BACKOFF_CAP_S, BACKOFF_START_S * 2**retry)
    return base / 2 + jitter * base / 2


def retry_after_s(value: str | None) -> float | None:
    """Seconds from a Retry-After header, which holds seconds or an HTTP date."""
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        return max(0.0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class Endpoint:
    provider: str
    model_id: str
    base_url: str
    key_env: str  # the name of the environment variable that holds the key, never the key


def endpoints(settings: Settings) -> dict[str, Endpoint]:
    return {
        role: Endpoint(model.provider, model.model_id, model.base_url, model.key_env)
        for role in STANDIN_ROLES
        for model in [settings.standin(role)]
    }


def standin_clients(settings: Settings, store: ObjectStore, concept: str) -> Clients:
    """Real chat calls and the local Mermaid parser. The other workers replay fixtures."""
    workers = fixture_clients(store, concept)
    llm = OpenAICompatibleClient(
        endpoints(settings), settings.max_calls_per_run, concept, Path(settings.raw_capture_dir)
    )
    return replace(workers, llm=llm, mermaid=MermaidClient())


def slug(concept: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", concept.lower()).strip("-") or "concept"


def role_of(job: str) -> str:
    """The model role of a job: `model_story_id` -> `story`."""
    return JOBS[job].model.removeprefix("model_").removesuffix("_id")


class OpenAICompatibleClient:
    def __init__(
        self,
        endpoints: dict[str, Endpoint],
        max_calls: int = 200,
        concept: str = "",
        capture_dir: Path | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self.endpoints = endpoints
        self.max_calls = max_calls
        self.concept = concept
        self.capture_dir = capture_dir
        self.sleep = sleep
        self.jitter = jitter
        # shortcut: counted in memory, so a worker that restarts a run counts again from zero
        self.calls: dict[str, int] = {}

    def call(self, request: ModelRequest) -> ModelReply:
        endpoint = self.endpoints.get(role_of(request.job))
        if endpoint is None or endpoint.provider == "fixtures":
            raise NotConfigured(f"no provider for {request.job}")
        key = os.environ.get(endpoint.key_env, "")
        if not key:
            raise NotConfigured(f"{endpoint.key_env} is not set")
        body = {
            "model": endpoint.model_id,
            "messages": messages(request),
            "temperature": request.temperature,
            "top_p": request.top_p,
            "max_tokens": request.max_tokens,
            **output_rules(request),
        }
        for retry in range(MAX_RETRIES + 1):
            started = perf_counter()
            response = self.post(request, endpoint, body, key)
            self.capture(request, endpoint, body, response)
            if response.status_code not in RATE_LIMITED:
                return self.reply(response, endpoint, started)
            wait = retry_after_s(response.headers.get("Retry-After"))
            if wait is not None and wait > BACKOFF_CAP_S:
                raise RateLimited(wait)  # longer than a retry should block: pause the run
            if retry == MAX_RETRIES:
                raise RateLimited(BACKOFF_CAP_S if wait is None else wait)
            self.sleep(backoff_s(retry, self.jitter()) if wait is None else wait)
        raise AssertionError("unreachable")

    def post(
        self, request: ModelRequest, endpoint: Endpoint, body: dict[str, Any], key: str
    ) -> httpx.Response:
        """One HTTP request. Each one counts against the run's call cap, retries included."""
        sent = self.calls.get(request.run_id, 0)
        if sent >= self.max_calls:
            raise RunFailed("call_cap_reached")
        self.calls[request.run_id] = sent + 1
        try:
            return httpx.post(
                f"{endpoint.base_url.rstrip('/')}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {key}"},
                timeout=request.timeout_s,
            )
        except httpx.TransportError as error:
            raise TransientError(type(error).__name__) from error

    def capture(
        self,
        request: ModelRequest,
        endpoint: Endpoint,
        body: dict[str, Any],
        response: httpx.Response,
    ) -> None:
        """Keep the raw answer for the run report. Headers are never kept, so no key is."""
        if self.capture_dir is None:
            return
        now = datetime.now(UTC)
        try:
            answer: Any = response.json()
        except ValueError:
            answer = response.text
        content = ""
        if isinstance(answer, dict) and answer.get("choices"):
            content = answer["choices"][0].get("message", {}).get("content") or ""
        record = {
            "role": role_of(request.job),
            "job": request.job,
            "subject": request.subject,
            "attempt": request.attempt,
            "repair": request.repair,
            "model_id": endpoint.model_id,
            "provider": endpoint.provider,
            "standin": True,
            "timestamp": now.isoformat(),
            "status": response.status_code,
            "request_hash": digest(body),
            "output_hash": digest(content) if content else None,  # matches model_calls
            "response": answer,
        }
        folder = self.capture_dir / slug(self.concept) / record["role"]
        folder.mkdir(parents=True, exist_ok=True)
        stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
        for index in range(100):  # parallel calls can share a microsecond
            path = folder / (f"{stamp}.json" if index == 0 else f"{stamp}-{index}.json")
            try:
                with path.open("x", encoding="utf-8") as file:
                    json.dump(record, file, ensure_ascii=False, indent=1)
                return
            except FileExistsError:
                continue

    @staticmethod
    def reply(response: httpx.Response, endpoint: Endpoint, started: float) -> ModelReply:
        if response.status_code >= 500:
            raise TransientError(str(response.status_code))
        if response.status_code in (401, 403, 404):
            # The provider refused the key or does not know the model: retrying cannot help.
            raise NotConfigured(f"{endpoint.provider} answered {response.status_code}")
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        message = data["choices"][0]["message"]
        usage = data.get("usage") or {}
        return ModelReply(
            text=message.get("content") or "",
            model_version=endpoint.model_id,
            tokens_in=usage.get("prompt_tokens", 0),
            tokens_out=usage.get("completion_tokens", 0),
            latency_ms=round((perf_counter() - started) * 1000),
            tool_calls=[
                ToolCall(call["function"]["name"], arguments(call["function"]["arguments"]))
                for call in message.get("tool_calls") or []
            ],
        )
