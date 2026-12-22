"""The interface every model client and worker client implements."""

from dataclasses import dataclass, field
from typing import Any, Protocol


class TransientError(Exception):
    """A timeout, 429, 503 or dropped connection: worth trying again."""


class NotConfigured(Exception):
    pass


class RateLimited(Exception):
    """The provider still refuses after the client's retries. The run pauses, then resumes."""

    def __init__(self, wait_s: float) -> None:
        super().__init__(f"rate limited, wait {wait_s:.0f} s")
        self.wait_s = wait_s


@dataclass(frozen=True)
class ModelRequest:
    run_id: str
    job: str
    subject: str  # the segment, term or simulation this call is about, or ""
    attempt: int  # the attempt of the graph, not of the retry policy
    repair: bool  # this call repairs an invalid answer to the same request
    model_id: str
    prompt_version: str
    input: dict[str, Any]
    feedback: list[str]  # appended to the prompt
    tool_results: list[dict[str, Any]]
    temperature: float
    top_p: float
    max_tokens: int
    timeout_s: float
    schema: dict[str, Any] = field(default_factory=dict)  # of the answer
    tools: list["ToolSpec"] = field(default_factory=list)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class ModelReply:
    text: str
    model_version: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    tool_calls: list[ToolCall] = field(default_factory=list)


class Client(Protocol):
    def call(self, request: ModelRequest) -> ModelReply: ...


@dataclass(frozen=True)
class Clients:
    llm: Client
    tts: Client
    align: Client
    image: Client
    sandbox: Client
    mermaid: Client
    search: Client
