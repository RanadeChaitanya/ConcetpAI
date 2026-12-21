"""The one way to call a model or worker: limits, retries, repair, cache, audit (spec 7.4, 9.1)."""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from typing import Any, TypeVar, get_args

from contracts.models.common import Provenance
from pydantic import BaseModel, ValidationError
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_chain, wait_fixed

from orchestrator.budget import Budget
from orchestrator.clients.base import (
    Clients,
    ModelReply,
    ModelRequest,
    ToolCall,
    ToolSpec,
    TransientError,
)
from orchestrator.records import Records, digest
from orchestrator.store import RAW_PREFIX, ObjectStore

T = TypeVar("T", bound=BaseModel)
MAX_TURNS = 10


@dataclass(frozen=True)
class Tool:
    description: str
    arguments: type[BaseModel]
    run: Callable[[dict[str, Any], str], dict[str, Any]]


@dataclass(frozen=True)
class Policy:
    attempts: int
    backoff_s: tuple[float, ...]
    timeout_s: float


SMALL_LLM = Policy(2, (2, 4), 60)
LARGE_LLM = Policy(2, (5, 10), 240)
# The maker's three attempts are made by the graph, each with feedback about the last one.
MAKER = Policy(1, (5,), 300)
GPU = Policy(2, (10,), 600)
SANDBOX = Policy(2, (3,), 180)


@dataclass(frozen=True)
class Job:
    role: str
    client: str
    model: str  # the setting that holds the model id
    prompt_version: str
    policy: Policy
    temperature: float = 0
    top_p: float = 1
    max_tokens: int = 0

    @property
    def is_llm(self) -> bool:
        return self.client == "llm"


STORYTELLER_PROMPT = "storyteller.user.v1+storyteller.system.v1"
JOBS = {
    "architect_a": Job(
        "architect", "llm", "model_small_id", "architect.phase_a.v1", SMALL_LLM, 0.1, 0.9, 800
    ),
    "sanitizer": Job(
        "sanitizer", "llm", "model_small_id", "architect.sanitizer.v1", SMALL_LLM, 0, 1, 600
    ),
    "storyteller": Job(
        "storyteller", "llm", "model_story_id", STORYTELLER_PROMPT, LARGE_LLM, 0.7, 0.95, 12000
    ),
    "revise": Job(
        "storyteller", "llm", "model_story_id", STORYTELLER_PROMPT, LARGE_LLM, 0.7, 0.95, 12000
    ),
    "r1": Job("reviewer", "llm", "model_review_id", "reviewer.r1.v1", LARGE_LLM, 0.1, 0.9, 4000),
    "r2": Job("reviewer", "llm", "model_review_id", "reviewer.r2.v1", LARGE_LLM, 0.1, 0.9, 4000),
    "r3": Job("reviewer", "llm", "model_review_id", "reviewer.r3.v1", LARGE_LLM, 0.1, 0.9, 4000),
    "r4": Job("reviewer", "llm", "model_review_id", "reviewer.r4.v1", LARGE_LLM, 0.1, 0.9, 4000),
    "comparator": Job("comparator", "llm", "model_small_id", "comparator.v1", SMALL_LLM, 0, 1, 300),
    "term_writer": Job(
        "term_writer",
        "llm",
        "model_story_id",
        "term_writer.user.v1+term_writer.system.v1",
        SMALL_LLM,
        0.5,
        0.95,
        400,
    ),
    "maker": Job(
        "maker",
        "llm",
        "model_maker_id",
        "maker.user.v1+maker.system.v1",
        MAKER,
        0.2,
        0.95,
        16000,
    ),
    "tts": Job("tts", "tts", "tts_model_id", "tts.v1", GPU),
    "align": Job("align", "align", "align_model_id", "align.v1", GPU),
    "image": Job("image", "image", "image_model_id", "image.v1", GPU),
    "sandbox": Job("sandbox", "sandbox", "", "sandbox.v1", SANDBOX),
    "mermaid": Job("mermaid", "mermaid", "", "mermaid.v1", SANDBOX),
    "web_search": Job("web_search", "search", "", "web_search.v1", SMALL_LLM),
}
PROVENANCE_ROLES = get_args(Provenance.model_fields["role"].annotation)


class SchemaError(Exception):
    """The answer was still invalid after the repair call. Carries the hash of the raw answer."""

    def __init__(self, job: str, output_hash: str) -> None:
        super().__init__(f"{job}: invalid output")
        self.job = job
        self.output_hash = output_hash


def answer_schema(schema: type[BaseModel], stamp: dict[str, Any]) -> dict[str, Any]:
    """What the model has to write: the contract without the fields that code fills in."""
    result = schema.model_json_schema()
    for name in ("provenance", *stamp):
        result["properties"].pop(name, None)
    result["required"] = [n for n in result.get("required", []) if n in result["properties"]]
    result.get("$defs", {}).pop("Provenance", None)
    return result


class Caller:
    def __init__(
        self,
        run_id: str,
        clients: Clients,
        records: Records,
        store: ObjectStore,
        budget: Budget,
        sleep: Callable[[float], None],
    ) -> None:
        self.run_id = run_id
        self.clients = clients
        self.records = records
        self.store = store
        self.budget = budget
        self.sleep = sleep

    def call(
        self,
        job_name: str,
        payload: BaseModel,
        schema: type[T],
        *,
        log: list[Provenance],
        subject: str = "",
        attempt: int = 1,
        feedback: list[str] | None = None,
        stamp: dict[str, Any] | None = None,
        prepare: Callable[[dict[str, Any]], None] | None = None,
        check: Callable[[T], list[str]] | None = None,
        tools: dict[str, Tool] | None = None,
    ) -> T:
        """A valid answer, or SchemaError. `stamp` holds the fields code decides, not the model."""
        job = JOBS[job_name]
        request = ModelRequest(
            run_id=self.run_id,
            job=job_name,
            subject=subject,
            attempt=attempt,
            repair=False,
            model_id=self.model_id(job),
            prompt_version=job.prompt_version,
            input=payload.model_dump(mode="json"),
            feedback=feedback or [],
            tool_results=[],
            temperature=job.temperature,
            top_p=job.top_p,
            max_tokens=job.max_tokens,
            timeout_s=job.policy.timeout_s,
            schema=answer_schema(schema, stamp or {}),
            tools=[
                ToolSpec(name, tool.description, tool.arguments.model_json_schema())
                for name, tool in (tools or {}).items()
            ],
        )
        # Only a model can use the error messages: a worker would return the same thing again.
        for repair in (False, True) if job.is_llm else (False,):
            request = replace(request, repair=repair or bool(feedback))
            final, reply = self.converse(job, request, tools or {})
            provenance = {
                "role": job.role,
                "model_id": final.model_id,
                "model_version": reply.model_version,
                "temperature": final.temperature,
                "prompt_version": final.prompt_version,
                "input_hash": self.input_hash(final),
                "output_tokens": reply.tokens_out if job.is_llm else None,
                "latency_ms": reply.latency_ms,
            }
            if job.role in PROVENANCE_ROLES:
                log.append(Provenance.model_validate(provenance))
            try:
                data = json.loads(reply.text)
                if not isinstance(data, dict):
                    raise ValueError("the answer must be a JSON object")
                if prepare:
                    prepare(data)
                data |= stamp or {}
                if "provenance" in schema.model_fields:
                    data["provenance"] = provenance if job.role in PROVENANCE_ROLES else None
                value = schema.model_validate(data)
                problems = check(value) if check else []
            except ValidationError as error:
                problems = [f"{e['loc']}: {e['msg']}" for e in error.errors()]
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                problems = [str(error) or type(error).__name__]
            if not problems:
                return value
            self.records.mark_call_invalid(self.call_id(final))
            request = replace(request, feedback=[*request.feedback, *problems])
        raise SchemaError(job_name, digest(reply.text))

    def converse(
        self, job: Job, request: ModelRequest, tools: dict[str, Tool]
    ) -> tuple[ModelRequest, ModelReply]:
        """Run the tools the model asks for until it answers."""
        for _ in range(MAX_TURNS):
            reply = self.send(job, request)
            if not reply.tool_calls:
                break
            results = [
                self.run_tool(tools, call, f"{self.call_id(request)}:{index}")
                for index, call in enumerate(reply.tool_calls)
            ]
            request = replace(request, tool_results=[*request.tool_results, {"results": results}])
        return request, reply

    def run_tool(self, tools: dict[str, Tool], call: ToolCall, call_id: str) -> dict[str, Any]:
        tool = tools.get(call.name)
        result = tool.run(call.args, call_id) if tool else {"error": "this tool is not available"}
        return {"name": call.name, "args": call.args, "result": result}

    def send(self, job: Job, request: ModelRequest) -> ModelReply:
        """One request, with retries for transient errors. Never pays twice for the same request."""
        key = f"{RAW_PREFIX}{self.run_id}/{digest(self.call_id(request))}.json"
        if cached := self.store.get(key):
            data = json.loads(cached)
            data["tool_calls"] = [ToolCall(**call) for call in data["tool_calls"]]
            reply = ModelReply(**data)
            self.count(job, request, reply)  # does nothing unless the worker died before counting
            return reply
        backoff = wait_chain(*(wait_fixed(seconds) for seconds in job.policy.backoff_s))
        for attempt in Retrying(
            stop=stop_after_attempt(job.policy.attempts),
            wait=backoff,
            retry=retry_if_exception_type(TransientError),
            sleep=self.sleep,
            reraise=True,
        ):
            with attempt:
                reply = self.send_once(job, request)
        self.store.put(key, json.dumps(asdict(reply)).encode())
        self.count(job, request, reply)
        return reply

    def send_once(self, job: Job, request: ModelRequest) -> ModelReply:
        if job.role == "reviewer":
            self.budget.take_reviewer_call()
        if job.role == "storyteller":
            left = self.budget.story_tokens_left()
            request = replace(request, max_tokens=min(request.max_tokens, left))
        client = getattr(self.clients, job.client)
        try:
            reply: ModelReply = client.call(request)
        except TransientError:
            self.records.add_call(request, job.role, self.input_hash(request), None, None)
            raise
        return reply

    def count(self, job: Job, request: ModelRequest, reply: ModelReply) -> None:
        added = self.records.add_call(
            request, job.role, self.input_hash(request), self.call_id(request), reply
        )
        if not added:
            return
        if job.is_llm:
            self.budget.count_output(job.role, reply.tokens_out)
        else:
            self.budget.count_worker(reply.latency_ms)

    def model_id(self, job: Job) -> str:
        return str(getattr(self.budget.settings, job.model)) if job.model else job.role

    @staticmethod
    def input_hash(request: ModelRequest) -> str:
        """The hash of the input alone, unless something was appended to the prompt."""
        appended = {"feedback": request.feedback, "tool_results": request.tool_results}
        if any(appended.values()):
            return digest({"input": request.input, **appended})
        return digest(request.input)

    @classmethod
    def call_id(cls, request: ModelRequest) -> str:
        parts = (request.job, request.subject, str(request.attempt), request.prompt_version)
        return ":".join((*parts, request.model_id, cls.input_hash(request)))
