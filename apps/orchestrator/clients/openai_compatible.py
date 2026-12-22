"""One chat client for any OpenAI-compatible provider. Each role has its own endpoint and key."""

import os
from dataclasses import dataclass, replace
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
    ToolCall,
    TransientError,
)
from orchestrator.clients.fixtures import fixture_clients
from orchestrator.clients.llm import arguments, messages, output_rules
from orchestrator.clients.mermaid import MermaidClient
from orchestrator.store import ObjectStore

# The workers that have no real build yet. A stand-in run says so in its report.
FIXTURE_WORKERS = ("tts", "align", "image", "sandbox", "search")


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
    return replace(
        workers, llm=OpenAICompatibleClient(endpoints(settings)), mermaid=MermaidClient()
    )


def role_of(job: str) -> str:
    """The model role of a job: `model_story_id` -> `story`."""
    return JOBS[job].model.removeprefix("model_").removesuffix("_id")


class OpenAICompatibleClient:
    def __init__(self, endpoints: dict[str, Endpoint]) -> None:
        self.endpoints = endpoints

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
        started = perf_counter()
        try:
            response = httpx.post(
                f"{endpoint.base_url.rstrip('/')}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {key}"},
                timeout=request.timeout_s,
            )
        except httpx.TransportError as error:
            raise TransientError(type(error).__name__) from error
        return self.reply(response, endpoint, started)

    @staticmethod
    def reply(response: httpx.Response, endpoint: Endpoint, started: float) -> ModelReply:
        if response.status_code == 429 or response.status_code >= 500:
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
