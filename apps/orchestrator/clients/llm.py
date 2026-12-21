"""Calls the vLLM servers through their OpenAI-compatible API (spec 2.2)."""

import json
from time import perf_counter
from typing import Any

import httpx
from app.settings import Settings

from orchestrator.clients.base import (
    ModelReply,
    ModelRequest,
    NotConfigured,
    ToolCall,
    TransientError,
)
from orchestrator.prompts import data_block, render


def messages(request: ModelRequest) -> list[dict[str, Any]]:
    system, user = render(request.prompt_version, request.input)
    # The server only constrains the answer. The model itself never sees the response format.
    system += (
        "\n\nOUTPUT\nAnswer with one JSON object that matches this JSON Schema, no other text.\n"
    )
    system += json.dumps(request.schema, ensure_ascii=False)
    if request.feedback:
        problems = "\n".join(f"- {problem}" for problem in request.feedback)
        user += f"\n\nYour last answer was rejected. Answer again in full and fix this:\n{problems}"
    result: list[dict[str, Any]] = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    for turn, exchange in enumerate(request.tool_results):
        calls, answers = [], []
        for index, call in enumerate(exchange["results"]):
            id_ = f"call{turn:02}{index:03}"  # Mistral accepts nine letters or digits only
            function = {"name": call["name"], "arguments": json.dumps(call["args"])}
            calls.append({"id": id_, "type": "function", "function": function})
            answers.append(
                {"role": "tool", "tool_call_id": id_, "content": data_block(call["result"])}
            )
        result += [{"role": "assistant", "content": None, "tool_calls": calls}, *answers]
    return result


def output_rules(request: ModelRequest) -> dict[str, Any]:
    # A response format forbids tool calls, because it applies to every token. So an answer that may
    # use tools is only validated afterwards, and the repair call has the format again.
    if request.tools and not request.repair:
        return {
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                        "strict": True,
                    },
                }
                for tool in request.tools
            ]
        }
    schema = {"name": request.job, "schema": request.schema, "strict": True}
    return {"response_format": {"type": "json_schema", "json_schema": schema}}


def arguments(text: str) -> dict[str, Any]:
    """Invalid arguments become empty ones, which the tool refuses with an explanation."""
    try:
        value = json.loads(text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


class LlmClient:
    def __init__(self, settings: Settings) -> None:
        self.servers = {
            getattr(settings, f"model_{role}_id"): (
                getattr(settings, f"model_{role}_url"),
                getattr(settings, f"model_{role}_revision"),
            )
            for role in ("small", "review", "maker", "story")
        }

    def call(self, request: ModelRequest) -> ModelReply:
        if request.model_id not in self.servers:
            raise NotConfigured(f"no server for {request.job}")
        url, revision = self.servers[request.model_id]
        started = perf_counter()
        try:
            response = httpx.post(
                f"{url}/chat/completions",
                json={
                    # The server is started under this name, so another revision answers 404.
                    "model": f"{request.model_id}@{revision}",
                    "messages": messages(request),
                    "temperature": request.temperature,
                    "top_p": request.top_p,
                    "max_tokens": request.max_tokens,
                    **output_rules(request),
                },
                timeout=request.timeout_s,
            )
        except httpx.TransportError as error:
            raise TransientError(type(error).__name__) from error
        if response.status_code == 429 or response.status_code >= 500:
            raise TransientError(str(response.status_code))
        response.raise_for_status()
        body = response.json()
        message = body["choices"][0]["message"]
        return ModelReply(
            text=message.get("content") or "",
            model_version=revision,
            tokens_in=body["usage"]["prompt_tokens"],
            tokens_out=body["usage"]["completion_tokens"],
            latency_ms=round((perf_counter() - started) * 1000),
            tool_calls=[
                ToolCall(call["function"]["name"], arguments(call["function"]["arguments"]))
                for call in message.get("tool_calls") or []
            ],
        )
