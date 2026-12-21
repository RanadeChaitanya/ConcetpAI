from contracts.models.architect import (
    ArchitectPhaseAInput,
    ArchitectPhaseAResult,
    SkippedReason,
)
from contracts.models.common import Provenance
from contracts.models.request import AnswerItem, Answers, ConceptRequest
from contracts.models.terms import GlossaryEntry, GlossaryMatch
from langgraph.types import interrupt

from orchestrator.calls import SchemaError
from orchestrator.context import Node
from orchestrator.state import RunState, Update
from orchestrator.validators import architect_problems


def lookup(glossary: list[GlossaryEntry], text: str, limit: int = 5) -> list[GlossaryMatch]:
    """Glossary terms whose label, alias or id appears in the text. Never creates entries."""
    padded = f" {' '.join(text.casefold().split())} "
    found = [
        entry
        for entry in glossary
        if any(
            f" {name.casefold()}" in padded for name in (entry.label, entry.term_id, *entry.aliases)
        )
    ]
    return [GlossaryMatch(term_id=entry.term_id, senses=entry.senses) for entry in found[:limit]]


def fit_depth(request: ConceptRequest, defaults: dict[int, int]) -> ConceptRequest:
    """Lower the depth to the deepest one whose default time fits the requested time."""
    if request.time_s is None:
        return request
    fitting = [d for d in range(1, request.depth + 1) if defaults[d] <= request.time_s]
    return ConceptRequest.model_validate(request.model_dump() | {"depth": max(fitting, default=1)})


def load_context(node: Node, state: RunState) -> Update:
    request = fit_depth(state["request"], node.settings.time_default_s)
    if request.depth != state["request"].depth:
        node.details["depth_adjusted"] = {"from": state["request"].depth, "to": request.depth}
    text = f"{request.concept} {request.prompt or ''}"
    return {
        "request": request,
        "glossary_matches": lookup(node.records.glossary(), text),
        "answers": Answers(run_id=state["run_id"], answers=[]),
    }


def architect_a(node: Node, state: RunState) -> Update:
    request = state["request"]
    payload = ArchitectPhaseAInput(
        run_id=state["run_id"],
        concept=request.concept,
        prompt=request.prompt,
        glossary_matches=state["glossary_matches"],
    )
    try:
        result = node.call("architect_a", payload, ArchitectPhaseAResult, check=architect_problems)
    except SchemaError as error:
        # The story is still possible without questions (spec 5.1).
        node.error("schema_error", "the architect gave no valid answer", raw=error.output_hash)
        provenance: Provenance = node.calls[-1]
        result = ArchitectPhaseAResult(
            provenance=provenance,
            verdict="clear",
            questions=[],
            resolved_senses=[],
            domain_hint="general",
            skipped_reasons=[SkippedReason(field="all", reason="model_error")],
        )
    return {"architect_a": result}


def await_answers(node: Node, state: RunState) -> Update:
    architect = state["architect_a"]
    assert architect is not None
    if not node.records.answers():
        node.records.wait_for_answers(architect.questions)
        # The run stops here. This node starts again from the top once answers are stored.
        interrupt("answers")
    answers = node.records.answers()
    answered = {answer.field for answer in answers}
    answers += [
        AnswerItem(field=question.field, value=question.default, source="default")
        for question in architect.questions
        if question.field not in answered
    ]
    return {"answers": Answers(run_id=state["run_id"], answers=answers)}
