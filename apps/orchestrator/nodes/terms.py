import re

from contracts.models.reviewer import TermReviewInput, TermReviewResult
from contracts.models.terms import GlossaryEntry, GlossarySense, TermEntry, TermRequest

from orchestrator.calls import SchemaError
from orchestrator.context import Node
from orchestrator.state import RunState, TermState, Update
from orchestrator.validators import term_issues

TERM_ATTEMPTS = 2


def choose_sense(entry: GlossaryEntry, resolved: dict[str, str], domain: str) -> GlossarySense:
    """The sense the architect chose, else the first one used in this domain."""
    for sense in entry.senses:
        if resolved.get(entry.term_id) == sense.sense_id:
            return sense
    return next((sense for sense in entry.senses if domain in sense.domains), entry.senses[0])


def term_requests(state: RunState, glossary: list[GlossaryEntry]) -> list[TermRequest]:
    story, architect = state["story"], state["architect_a"]
    assert story is not None and architect is not None
    entries = {entry.term_id: entry for entry in glossary}
    resolved = {sense.term_id: sense.sense_id for sense in architect.resolved_senses}
    requests = []
    for term_id in state["term_queue"]:
        entry = entries[term_id]
        segment = next(s for s in story.segments if term_id in s.terms_introduced)
        sentences = re.split(r"(?<=[.!?])\s+", segment.narration)
        label = entry.label.casefold()
        example = next((s for s in sentences if label in s.casefold()), sentences[0])
        requests.append(
            TermRequest(
                term_id=term_id,
                label=entry.label,
                domain=architect.domain_hint,
                sense=choose_sense(entry, resolved, architect.domain_hint),
                first_seen_depth=story.depth,
                example_context=example[:300],
            )
        )
    return requests


def write_terms(node: Node, state: TermState) -> Update:
    request = state["request"]
    attempt = state.get("attempt", 0) + 1
    node.details["term_id"] = request.term_id
    try:
        entry: TermEntry | None = node.call(
            "term_writer",
            request,
            TermEntry,
            subject=request.term_id,
            attempt=attempt,
            feedback=[issue.explanation for issue in state.get("issues", [])],
            stamp={
                "term_id": request.term_id,
                "sense_id": request.sense.sense_id,
                "status": "draft",
                "audio_uri": None,
                "duration_s": None,
            },
            check=lambda entry: [i.message for i in term_issues(entry, node.settings.wpm)],
        )
    except SchemaError as error:
        node.error("schema_error", "no valid definition", request.term_id, raw=error.output_hash)
        entry = None
    return {"entry": entry, "attempt": attempt, "verdict": None}


def review_terms(node: Node, state: TermState) -> Update:
    request, entry, attempt = state["request"], state["entry"], state["attempt"]
    term_id = request.term_id
    node.details["term_id"] = term_id
    result: TermReviewResult | None = None
    last = attempt >= TERM_ATTEMPTS
    if entry:
        payload = TermReviewInput(
            term_id=term_id,
            sense_label=request.sense.label,
            sense_definition=request.sense.definition,
            example_sentence=request.example_context,
            definition_script=entry.definition_script,
            gloss=entry.gloss,
        )
        try:
            result = node.call(
                "r3",
                payload,
                TermReviewResult,
                subject=term_id,
                attempt=attempt,
                stamp={"term_id": term_id},
            )
            node.records.add_review("r3", term_id, result.verdict, result, result.provenance)
        except SchemaError as error:
            # Writing the term again would not repair the reviewer.
            node.error("reviewer_error", "the term has no review", term_id, raw=error.output_hash)
            last = True
    passed = result is not None and result.verdict == "pass"
    if not passed and not last:
        return {"verdict": result, "issues": result.issues if result else []}
    status = "passed" if passed else "human_review"
    node.emit("terms.progress", term_id=term_id, status=status)
    output: Update = {"verdict": result, "term_status": {term_id: status}}
    if not passed:
        output["term_problems"] = {term_id: why_missing(entry, result)}
    if entry:
        output["term_entries"] = {term_id: entry.model_copy(update={"status": status})}
    return output


def why_missing(entry: TermEntry | None, result: TermReviewResult | None) -> str:
    if entry is None:
        return "No valid definition could be written."
    if result is None:
        return "The definition could not be reviewed."
    explanations = " ".join(issue.explanation for issue in result.issues)
    return explanations or "The definition did not pass its review."


def term_is_done(state: TermState) -> bool:
    return bool(state.get("term_status"))


def terms_done(node: Node, state: RunState) -> Update:
    """Waits for every term, so that the simulations are started once."""
    status = state.get("term_status", {})
    node.details["passed"] = sum(value == "passed" for value in status.values())
    node.details["total"] = len(status)
    return {}
