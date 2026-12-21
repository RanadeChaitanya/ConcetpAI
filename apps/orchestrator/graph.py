"""The execution graph (spec 7.2 and 7.3)."""

from collections.abc import Callable, Hashable
from typing import Any, cast

from contracts.models import ALL_MODELS
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.config import get_config
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Send

from orchestrator import state as state_module
from orchestrator.context import Context, Node
from orchestrator.nodes.context import architect_a, await_answers, load_context
from orchestrator.nodes.media import align, sync_check, synthesize, visual_requests, visualize
from orchestrator.nodes.publish import assemble, finalize, persist
from orchestrator.nodes.review import mark_human_review, review_p1, review_p2, route_story
from orchestrator.nodes.sims import may_retry, review_sims, sim_make, sim_requests, sim_verify
from orchestrator.nodes.story import (
    architect_b,
    errors_of,
    is_revision,
    revise,
    segments_to_revise,
    storyteller,
    validate_story,
)
from orchestrator.nodes.terms import (
    review_terms,
    term_is_done,
    term_requests,
    terms_done,
    write_terms,
)
from orchestrator.records import Event
from orchestrator.state import (
    BudgetLedger,
    Internal,
    Phase,
    ProvenanceLog,
    RunState,
    SimOutput,
    SimState,
    TermOutput,
    TermState,
    Update,
)

NodeFunction = Callable[[Node, Any], Update]

# Node, the phase it belongs to, and the progress of the run when it starts.
NODES: list[tuple[NodeFunction, Phase, float]] = [
    (load_context, "created", 0.01),
    (architect_a, "architect_a", 0.03),
    (await_answers, "awaiting_answers", 0.05),
    (architect_b, "architect_b", 0.08),
    (storyteller, "storytelling", 0.10),
    (validate_story, "validating_story", 0.25),
    (review_p1, "reviewing_story", 0.27),
    (review_p2, "reviewing_story", 0.30),
    (route_story, "reviewing_story", 0.38),
    (revise, "revising", 0.40),
    (mark_human_review, "reviewing_story", 0.45),
    (terms_done, "reviewing_terms", 0.55),
    (synthesize, "synthesizing", 0.75),
    (align, "aligning", 0.80),
    (sync_check, "aligning", 0.85),
    (assemble, "assembling", 0.95),
    (persist, "persisting", 0.97),
    (finalize, "completed", 0.99),
]
TERM_NODES: list[tuple[NodeFunction, Phase, float]] = [
    (write_terms, "writing_terms", 0.47),
    (review_terms, "reviewing_terms", 0.50),
]
SIM_NODES: list[tuple[NodeFunction, Phase, float]] = [
    (sim_make, "simulating", 0.57),
    (sim_verify, "simulating", 0.65),
    (review_sims, "reviewing_sims", 0.70),
]


def bind(
    function: NodeFunction,
    phase: Phase,
    progress: float,
    context: Context,
    *,
    parallel: bool = False,
) -> Callable[[Any], Update]:
    """Wrap a node with what every node boundary does: stop checks, events and the ledger."""
    name = function.__name__

    def run(state: Any) -> Update:
        context.budget.check_cost()
        context.records.start_node(phase, progress)  # stops here if the run was cancelled
        node = Node(name, context)
        update = function(node, state)
        if node.final_status is None:
            details = {"node": name, "phase": phase, "progress": progress, **node.details}
            node.events.append(Event("run.status", details))
        # The same when LangGraph runs an interrupted task again, so its events are written once.
        task = get_config()["configurable"]["checkpoint_ns"]
        context.records.add_events(task, node.events, node.final_status)
        shared: Update = {
            "budget": context.budget.snapshot(),
            "errors": node.errors,
            "provenance": ProvenanceLog(calls=node.calls),
        }
        # Nodes that run in parallel would write the phase at the same time.
        return shared | ({} if parallel else {"phase": phase}) | update

    run.__name__ = name
    return run


def add_nodes(
    builder: StateGraph[Any, Any, Any, Any],
    nodes: list[tuple[NodeFunction, Phase, float]],
    context: Context,
    *,
    parallel: bool = False,
) -> None:
    for function, phase, progress in nodes:
        bound = bind(function, phase, progress, context, parallel=parallel)
        builder.add_node(function.__name__, cast(Any, bound))


def term_graph(context: Context) -> Any:
    builder = StateGraph(TermState, output_schema=TermOutput)
    add_nodes(builder, TERM_NODES, context, parallel=True)
    builder.add_edge(START, "write_terms")
    builder.add_edge("write_terms", "review_terms")
    builder.add_conditional_edges(
        "review_terms",
        lambda state: END if term_is_done(state) else "write_terms",
        ["write_terms", END],
    )
    return builder.compile()


def sim_graph(context: Context) -> Any:
    limit = context.settings.max_sim_attempts
    builder = StateGraph(SimState, output_schema=SimOutput)
    add_nodes(builder, SIM_NODES, context, parallel=True)
    builder.add_edge(START, "sim_make")
    builder.add_edge("sim_make", "sim_verify")
    builder.add_conditional_edges(
        "sim_verify",
        lambda state: "sim_make" if may_retry(state, limit) else "review_sims",
        ["sim_make", "review_sims"],
    )
    builder.add_conditional_edges(
        "review_sims",
        lambda state: "sim_make" if state.get("failure") else END,
        ["sim_make", END],
    )
    return builder.compile()


def build_graph(
    context: Context, checkpointer: BaseCheckpointSaver[Any]
) -> CompiledStateGraph[Any, Any, Any, Any]:
    settings = context.settings
    builder = StateGraph(RunState)
    add_nodes(builder, NODES, context)
    builder.add_node("terms", term_graph(context))
    builder.add_node("sims", sim_graph(context))
    show = bind(visualize, "visualizing", 0.90, context, parallel=True)
    builder.add_node("visualize", cast(Any, show))

    def after_architect(state: RunState) -> str:
        architect = state["architect_a"]
        return "await_answers" if architect and architect.questions else "architect_b"

    def after_validation(state: RunState) -> str:
        if not errors_of(state):
            return "review_p1"
        return "revise" if is_revision(state) else "storyteller"

    def start_terms(state: RunState) -> list[Hashable]:
        requests = term_requests(state, context.records.glossary())
        return [Send("terms", {"request": request}) for request in requests] or ["terms_done"]

    def after_route(state: RunState) -> list[Hashable]:
        if segments_to_revise(state, settings.max_revisions_per_segment):
            return ["revise"]
        if "revise" in state["segment_status"].values():
            return ["mark_human_review"]
        return start_terms(state)

    def start_sims(state: RunState) -> list[Hashable]:
        return [
            Send("sims", {"request": request, "claims": claims})
            for request, claims in sim_requests(state, settings.wpm)
        ] or ["synthesize"]

    def after_sync(state: RunState) -> list[Hashable]:
        if state["to_resynthesize"]:
            return ["synthesize"]
        requests = visual_requests(state, settings.visual_style_profile)
        return [Send("visualize", request) for request in requests] or ["assemble"]

    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "architect_a")
    builder.add_conditional_edges("architect_a", after_architect, ["await_answers", "architect_b"])
    builder.add_edge("await_answers", "architect_b")
    builder.add_edge("architect_b", "storyteller")
    builder.add_edge("storyteller", "validate_story")
    builder.add_conditional_edges(
        "validate_story", after_validation, ["storyteller", "revise", "review_p1"]
    )
    builder.add_edge("review_p1", "review_p2")
    builder.add_edge("review_p2", "route_story")
    builder.add_conditional_edges(
        "route_story", after_route, ["revise", "mark_human_review", "terms", "terms_done"]
    )
    builder.add_edge("revise", "validate_story")
    builder.add_conditional_edges("mark_human_review", start_terms, ["terms", "terms_done"])
    builder.add_edge("terms", "terms_done")
    builder.add_conditional_edges("terms_done", start_sims, ["sims", "synthesize"])
    builder.add_edge("sims", "synthesize")
    builder.add_edge("synthesize", "align")
    builder.add_edge("align", "sync_check")
    builder.add_conditional_edges("sync_check", after_sync, ["synthesize", "visualize", "assemble"])
    builder.add_edge("visualize", "assemble")
    builder.add_edge("assemble", "persist")
    builder.add_edge("persist", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer)


def initial_state(run_id: str, learner_id: str | None, request: Any) -> RunState:
    return {
        "run_id": run_id,
        "learner_id": learner_id,
        "request": request,
        "phase": "created",
        # Nothing in the contracts says which concepts need fact checks yet (Phase 5).
        "fact_sensitive": False,
        "budget": BudgetLedger(),
        "provenance": ProvenanceLog(),
        "errors": [],
    }


def serializer() -> JsonPlusSerializer:
    """Checkpoints may hold our own models, and nothing else that would run code on loading."""
    internal = [
        value
        for value in vars(state_module).values()
        if isinstance(value, type) and issubclass(value, Internal)
    ]
    models = [*ALL_MODELS.values(), *internal]
    return JsonPlusSerializer(
        allowed_msgpack_modules=[(model.__module__, model.__name__) for model in models]
    )
