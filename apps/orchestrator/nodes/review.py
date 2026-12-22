import re
from typing import Annotated, Any

from contracts.models.reviewer import (
    ComparatorVerdict,
    ReviewPhase1Result,
    ReviewReport,
)
from pydantic import Field, ValidationError, field_validator

from orchestrator.calls import SchemaError, Tool
from orchestrator.context import Node
from orchestrator.guards.isolation import (
    comparator_input,
    review_phase1_input,
    review_phase2_input,
)
from orchestrator.nodes.story import domain_glossary, take_tool
from orchestrator.state import (
    Internal,
    ReviewFailureReason,
    RunState,
    SegmentStatus,
    SegmentVersionLog,
    Update,
)


class SearchInput(Internal):
    query: str
    max_results: Annotated[int, Field(ge=1, le=5)] = 5

    @field_validator("query")
    @classmethod
    def at_most_12_words(cls, query: str) -> str:
        if not 1 <= len(query.split()) <= 12:
            raise ValueError("a query has 1 to 12 words")
        return query


class SearchHit(Internal):
    url: str
    title: str
    snippet: Annotated[str, Field(max_length=300)]
    published: str | None


class SearchResults(Internal):
    results: list[SearchHit]


# More consecutive words than this, taken from one search result, is copying (spec 6.3).
QUOTE_WORDS = 6


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def copied(report: ReviewReport, snippets: list[str]) -> list[str]:
    """Fields of the report that copy more than a few words of a search result."""
    size = QUOTE_WORDS + 1
    runs = set()
    for snippet in snippets:
        found = words(snippet)
        runs |= {tuple(found[i : i + size]) for i in range(len(found) - size + 1)}
    texts: list[str | None] = [item.claim_checked for item in report.evidence]
    texts += [text for issue in report.issues for text in (issue.explanation, issue.suggested_fix)]
    problems = []
    for text in filter(None, texts):
        found = words(text)
        if any(tuple(found[i : i + size]) in runs for i in range(len(found) - size + 1)):
            problems.append(f"paraphrase the search result instead of copying it: {text[:60]}")
    return problems


def reviewed_segments(state: RunState) -> set[str]:
    return set(state["under_review"])


def fail_review(
    node: Node, error: SchemaError, segment_ids: list[str]
) -> dict[str, ReviewFailureReason]:
    """The review call failed for exactly these segments (docs/DECISIONS.md)."""
    for segment_id in segment_ids:
        node.error("reviewer_error", str(error), segment_id, raw=error.output_hash)
    return dict.fromkeys(segment_ids, "reviewer_error")


def review_p1(node: Node, state: RunState) -> Update:
    """R1 restates the equations, and sees nothing but the equations."""
    story, reviewing = state["story"], reviewed_segments(state)
    assert story is not None
    previous = [item for item in state.get("restatements", []) if item.segment_id not in reviewing]
    reasons = {
        id_: reason
        for id_, reason in state.get("review_failure_reason", {}).items()
        if id_ not in reviewing
    }
    equations = [
        {"segment_id": segment.segment_id, "latex": segment.equation.latex}
        for segment in story.segments
        if segment.equation and segment.segment_id in reviewing
    ]
    if not equations:
        return {"restatements": previous, "review_failure_reason": reasons}
    ids = [equation["segment_id"] for equation in equations]
    payload = review_phase1_input({"run_id": state["run_id"], "equations": equations})

    def one_each(result: ReviewPhase1Result) -> list[str]:
        if sorted(item.segment_id for item in result.restatements) == sorted(ids):
            return []
        return [f"restate exactly these equations: {', '.join(ids)}"]

    try:
        result = node.call(
            "r1",
            payload,
            ReviewPhase1Result,
            attempt=state["segment_attempts"][ids[0]],
            stamp={"run_id": state["run_id"]},
            check=one_each,
        )
    except SchemaError as error:
        # The same rule as for R2: a failed call affects the segments in it.
        reasons |= fail_review(node, error, ids)
        return {"restatements": previous, "review_failure_reason": reasons}
    node.records.add_review("r1", "equations", "restated", result, result.provenance)
    return {
        "restatements": previous + result.restatements,
        "review_failure_reason": reasons,
    }


def search_tool(node: Node, seen: list[str]) -> Tool:
    def search(args: dict[str, Any], call_id: str) -> dict[str, Any]:
        try:
            query = SearchInput.model_validate(args)
        except ValidationError:
            return {"error": "invalid arguments"}
        if not take_tool(node, "web_search_tool", call_id):
            node.error("search_limit", "web search was disabled for the rest of the run")
            return {"error": "search is disabled"}
        results: SearchResults = node.call("web_search", query, SearchResults)
        seen.extend(hit.snippet for hit in results.results)
        return results.model_dump()

    return Tool("Search the web to check one fact that changes over time.", SearchInput, search)


def review_p2(node: Node, state: RunState) -> Update:
    """R2 judges the story, and the comparator each equation. Only new segments get verdicts."""
    story, architect = state["story"], state["architect_a"]
    assert story is not None and architect is not None
    reasons = dict(state["review_failure_reason"])
    restated = {item.segment_id: item.restatement for item in state["restatements"]}
    reviewing = [id_ for id_ in state["under_review"] if id_ not in reasons]
    if not reviewing:
        return {"review_failure_reason": reasons}

    # Segments that passed before are sent with the same text, as context (spec 8.8).
    known = [s for s in story.segments if not s.equation or s.segment_id in restated]
    payload = review_phase2_input(
        {
            "run_id": state["run_id"],
            "domain": architect.domain_hint,
            "depth_target": story.depth,
            "fact_sensitive": state.get("fact_sensitive", False),
            "intuition_map": story.intuition_map.model_dump(),
            "narration_segments": [
                {"segment_id": s.segment_id, "narration": s.narration}
                for s in known
                if not s.equation
            ],
            "equation_checks": [
                {
                    "segment_id": s.segment_id,
                    "restatement": restated[s.segment_id],
                    "narration_excerpt": s.narration,
                }
                for s in known
                if s.equation
            ],
            "glossary_context": [
                entry.model_dump()
                for entry in domain_glossary(node.records.glossary(), architect.domain_hint)
            ],
        }
    )
    sent = {segment.segment_id for segment in known}

    def known_segments(report: ReviewReport) -> list[str]:
        named = {item.segment_id for item in report.issues} | set(report.failed_segment_ids)
        unknown = [f"unknown segments: {', '.join(sorted(named - sent))}"] if named - sent else []
        return unknown + copied(report, snippets)

    snippets: list[str] = []

    attempt = state["segment_attempts"][reviewing[0]]
    try:
        report = node.call(
            "r2",
            payload,
            ReviewReport,
            attempt=attempt,
            stamp={"run_id": state["run_id"], "restatements": [], "equation_verdicts": []},
            check=known_segments,
            tools={"web_search": search_tool(node, snippets)} if payload.fact_sensitive else {},
        )
    except SchemaError as error:
        return {"review_failure_reason": reasons | fail_review(node, error, reviewing)}

    verdicts = []
    for segment in known:
        if not segment.equation or segment.segment_id not in reviewing:
            continue
        check = comparator_input(
            {
                "segment_id": segment.segment_id,
                "restatement": restated[segment.segment_id],
                "narration_excerpt": segment.narration,
            }
        )
        try:
            verdict: ComparatorVerdict = node.call(
                "comparator",
                check,
                ComparatorVerdict,
                subject=segment.segment_id,
                attempt=attempt,
                stamp={"segment_id": segment.segment_id},
            )
            verdicts.append(verdict)
        except SchemaError as error:
            reasons |= fail_review(node, error, [segment.segment_id])

    report = merge_review(state, report, verdicts, reviewing)
    node.records.add_review("r2", "story", report.overall, report, report.provenance)
    return {
        "review": report,
        "review_failure_reason": reasons,
        "searches_used": node.context.budget.snapshot().searches,
    }


def merge_review(
    state: RunState, new: ReviewReport, verdicts: list[ComparatorVerdict], reviewing: list[str]
) -> ReviewReport:
    """The new verdicts for the reviewed segments, and the old ones for all others."""
    old = state.get("review")

    def keep(items: list[Any]) -> list[Any]:
        return [item for item in items if item.segment_id not in reviewing]

    issues = [item for item in new.issues if item.segment_id in reviewing]
    failed = {id_ for id_ in new.failed_segment_ids if id_ in reviewing}
    failed |= {item.segment_id for item in issues if item.severity == "blocking"}
    failed |= {item.segment_id for item in verdicts if item.verdict == "mismatch"}
    if old:
        issues = keep(old.issues) + issues
        verdicts = keep(old.equation_verdicts) + verdicts
        failed |= {id_ for id_ in old.failed_segment_ids if id_ not in reviewing}
    return new.model_copy(
        update={
            "restatements": state["restatements"],
            "equation_verdicts": verdicts,
            "issues": issues,
            "evidence": (old.evidence if old else []) + new.evidence,
            "overall": "revise" if failed else "pass",
            "failed_segment_ids": sorted(failed),
        }
    )


def route_story(node: Node, state: RunState) -> Update:
    """Decide the status of the reviewed segments. The edges after this node read the result."""
    story, prompt = state["story"], state["storyteller_prompt"]
    assert story is not None and prompt is not None
    review = state.get("review")
    failed = set(review.failed_segment_ids) if review else set()
    status: dict[str, SegmentStatus] = dict(state.get("segment_status", {}))
    reasons = dict(state["review_failure_reason"])
    attempts = state["segment_attempts"]
    reviewing = reviewed_segments(state)
    versions = list(state.get("segment_versions", []))
    for segment in story.segments:
        id_ = segment.segment_id
        if id_ not in reviewing:
            continue
        if id_ in reasons:
            status[id_] = "revise"
        elif id_ in failed:
            status[id_] = "revise"
            reasons[id_] = "content_failed"
            if attempts[id_] < node.settings.max_revisions_per_segment:
                node.emit("story.segment_revising", segment_id=id_, attempt=attempts[id_] + 1)
        else:
            status[id_] = "passed"
            node.emit("story.segment_passed", segment_id=id_, attempt=attempts[id_])
        versions.append(
            SegmentVersionLog(
                segment_id=id_,
                version=attempts[id_],
                narration=segment.narration,
                prompt_version=prompt.prompt_version,
                input_hash=prompt.prompt_hash,
            )
        )
    terms = [term for segment in story.segments for term in segment.terms_introduced]
    return {
        "segment_status": status,
        "review_failure_reason": reasons,
        "segment_versions": versions,
        "term_queue": list(dict.fromkeys(terms)),
        "sim_queue": [s.segment_id for s in story.segments if s.animation.kind == "simulation"],
    }


def mark_human_review(node: Node, state: RunState) -> Update:
    """Segments out of attempts, or that could not be reviewed, wait for a person."""
    status = dict(state["segment_status"])
    for id_, value in status.items():
        if value == "revise":
            status[id_] = "human_review"
            attempts = state["segment_attempts"][id_]
            node.emit("story.segment_human_review", segment_id=id_, attempt=attempts)
    return {"segment_status": status}


def reviewer_summary(review: ReviewReport | None, segment_id: str) -> str | None:
    """The reviewer's own words about a segment, for the package."""
    if review is None:
        return None
    issues = [item.explanation for item in review.issues if item.segment_id == segment_id]
    issues += [
        item.detail
        for item in review.equation_verdicts
        if item.segment_id == segment_id and item.verdict == "mismatch" and item.detail
    ]
    return " ".join(issues) or None
