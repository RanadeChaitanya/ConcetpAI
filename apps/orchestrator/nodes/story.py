from typing import Any

from contracts.models.architect import SanitizerFlag, StorytellerPrompt
from contracts.models.reviewer import ReviewReport, SegmentFeedback
from contracts.models.story import AskFollowup, SegmentPatch, StoryDraft
from contracts.models.terms import GlossaryEntry
from pydantic import ValidationError

from orchestrator.calls import STORYTELLER_PROMPT, SchemaError, Tool
from orchestrator.context import Node
from orchestrator.guards.sanitizer import apply_rules
from orchestrator.prompts import data_block, load, render
from orchestrator.records import digest
from orchestrator.requests import slug
from orchestrator.state import Internal, RunFailed, RunState, Update
from orchestrator.validators import (
    count_words,
    segment_issues,
    story_issues,
    target_words,
)

USER_TEMPLATE, SYSTEM_RULES = STORYTELLER_PROMPT.split("+")
STORY_REPAIRS = 1


class SanitizerInput(Internal):
    preferences: str


class SanitizerOutput(Internal):
    preferences_clean: str | None
    sanitizer_flags: list[SanitizerFlag]


def time_budget(node: Node, state: RunState) -> int:
    request = state["request"]
    return request.time_s or node.settings.time_default_s[request.depth]


def feedback_text(feedback: list[SegmentFeedback] | None, story: StoryDraft | None) -> str:
    if not feedback or not story:
        return "none"
    lines = []
    for item in feedback:
        lines += [f"- {item.segment_id}: {i.explanation}" for i in item.issues]
        lines += [
            f"- {item.segment_id}: the narration does not match the equation "
            f"({', '.join(m.mismatch_kind)}). {m.detail or ''}".rstrip()
            for m in item.mismatches
        ]
    # The model keeps no memory of its draft, and a patch has to fit the segments around it.
    draft = [segment.model_dump(mode="json") for segment in story.segments]
    return "\n".join([*lines, "CURRENT STORY:", data_block(draft)])


def build_prompt(
    node: Node,
    state: RunState,
    preferences: str | None,
    flags: list[SanitizerFlag],
    feedback: list[SegmentFeedback] | None,
) -> StorytellerPrompt:
    """The fixed template of section 8.5. Only the preferences come from a model."""
    request, architect = state["request"], state["architect_a"]
    assert architect is not None and state["answers"] is not None
    given = {answer.field: answer.value for answer in state["answers"].answers}
    glossary = node.records.glossary()
    resolved = {sense.term_id: sense.sense_id for sense in architect.resolved_senses}
    senses = [
        f"- {entry.label}: {sense.definition}"
        for entry in glossary
        for sense in entry.senses
        if resolved.get(entry.term_id) == sense.sense_id
    ]
    if "concept_sense" in given:
        senses.insert(0, f"- {request.concept}: {given['concept_sense']}")
    neighbors = node.records.neighbors(slug(request.concept)) if request.cover_nearby else []
    budget = time_budget(node, state)
    message = load(USER_TEMPLATE).format(
        concept=request.concept,
        domain=architect.domain_hint,
        depth=request.depth,
        time_budget_s=budget,
        target_words=target_words(budget, node.settings.wpm),
        cover_nearby=str(request.cover_nearby).lower(),
        nearby="\n".join(f"- {n.title}: {n.one_line_summary}" for n in neighbors) or "none",
        starting_point=given.get("starting_point", "not given"),
        angle=given.get("angle", "not given"),
        example_domain=given.get("example_domain", "not given"),
        math_level=given.get("math_level", "not given"),
        senses="\n".join(senses) or "none",
        preferences=preferences or "",
        feedback=feedback_text(feedback, state.get("story")),
    )
    context = domain_glossary(glossary, architect.domain_hint)
    sent = {
        "user_message": message,
        "glossary_context": [entry.model_dump(mode="json") for entry in context],
    }
    text = "\n\n".join(render(STORYTELLER_PROMPT, sent))
    return StorytellerPrompt(
        run_id=state["run_id"],
        prompt_version=STORYTELLER_PROMPT,
        system_rules_ref=SYSTEM_RULES,
        user_message=message,
        preferences_clean=preferences,
        sanitizer_flags=flags,
        glossary_context=context,
        feedback_block=feedback,
        prompt_text=text,
        prompt_hash=digest(text),
    )


def domain_glossary(glossary: list[GlossaryEntry], domain: str) -> list[GlossaryEntry]:
    return [entry for entry in glossary if entry.domain == domain]


def architect_b(node: Node, state: RunState) -> Update:
    text, flags = state["request"].prompt, []
    if text:
        try:
            output = node.call("sanitizer", SanitizerInput(preferences=text), SanitizerOutput)
            text, flags = output.preferences_clean, output.sanitizer_flags
        except SchemaError as error:
            # Preferences are optional: without a trusted version the story does without them.
            node.error("schema_error", "preferences were dropped", raw=error.output_hash)
            text = None
    text, removed = apply_rules(text)
    return {"storyteller_prompt": build_prompt(node, state, text, flags + removed, None)}


def set_word_counts(data: dict[str, Any]) -> None:
    for segment in data["segments"]:
        segment["word_count"] = count_words(segment["narration"])


class FollowupTool:
    """Answers the storyteller's `ask_followup` without stopping the run (spec 6.2)."""

    def __init__(self, node: Node, state: RunState) -> None:
        self.node = node
        architect = state["architect_a"]
        assert architect is not None
        chosen = {sense.sense_id for sense in architect.resolved_senses}
        self.known = {
            sense.label
            for entry in node.records.glossary()
            for sense in entry.senses
            if sense.sense_id in chosen
        }
        self.asked: list[dict[str, Any]] = []

    def __call__(self, args: dict[str, Any], call_id: str) -> dict[str, Any]:
        try:
            question = AskFollowup.model_validate(args)
        except ValidationError:
            return {"error": "invalid arguments"}
        labels = [sense.label for sense in question.candidate_senses]
        if question.default_sense not in labels:
            return {"error": "default_sense must be one of the candidate labels"}
        if not take_tool(self.node, "ask_followup", call_id):
            self.node.error("followup_limit", "the default sense was applied", question.segment_id)
            return {"sense": question.default_sense}
        self.asked.append(question.model_dump())
        if question.scope == "concept":
            # shortcut: never pauses for the learner, add that when a phase takes on section 6.2.
            self.node.error("followup_default", "the default sense was applied")
            return {"sense": question.default_sense}
        known = [label for label in labels if label in self.known]
        return {"sense": known[0] if known else question.default_sense}


def take_tool(node: Node, tool: str, call_id: str) -> bool:
    """Whether the run may use this tool again. Asking twice about one call counts once."""
    if status := node.records.tool_call_status(call_id):
        return status == "allowed"
    budget = node.context.budget
    allowed = budget.take_followup() if tool == "ask_followup" else budget.take_search()
    node.records.add_tool_call(call_id, tool, "allowed" if allowed else "refused")
    return allowed


def errors_of(state: RunState) -> list[str]:
    return [issue.message for issue in state.get("story_issues", []) if issue.severity == "error"]


def storyteller(node: Node, state: RunState) -> Update:
    prompt = state["storyteller_prompt"]
    assert prompt is not None
    problems = errors_of(state)
    followup = FollowupTool(node, state)
    try:
        story = node.call(
            "storyteller",
            prompt,
            StoryDraft,
            feedback=problems,
            stamp={"run_id": state["run_id"], "depth": state["request"].depth, "tool_calls": []},
            prepare=set_word_counts,
            tools={
                "ask_followup": Tool(
                    "Ask which sense of an ambiguous word is meant.", AskFollowup, followup
                )
            },
        )
    except SchemaError as error:
        raise RunFailed("storyteller_schema") from error
    ids = [segment.segment_id for segment in story.segments]
    return {
        "story": story.model_copy(update={"tool_calls": story_calls(followup)}),
        "story_repairs": STORY_REPAIRS if problems else 0,
        "under_review": ids,
        "segment_attempts": dict.fromkeys(ids, 1),
        "followups_used": node.context.budget.snapshot().followups,
    }


def story_calls(followup: FollowupTool) -> list[AskFollowup]:
    return [AskFollowup.model_validate(asked) for asked in followup.asked]


def validate_story(node: Node, state: RunState) -> Update:
    """The whole first draft, but only the patched segments of a revision (spec 8.8)."""
    story = state["story"]
    assert story is not None
    glossary = {entry.term_id for entry in node.records.glossary()}
    if is_revision(state):
        patched = set(state["under_review"])
        issues = [
            issue
            for segment in story.segments
            if segment.segment_id in patched
            for issue in segment_issues(segment, glossary)
        ]
    else:
        target = target_words(time_budget(node, state), node.settings.wpm)
        issues = story_issues(story, glossary, target)
    if any(issue.severity == "error" for issue in issues) and (
        state["story_repairs"] >= STORY_REPAIRS
    ):
        raise RunFailed("storyteller_schema")
    return {"story_issues": issues}


def is_revision(state: RunState) -> bool:
    return any(attempts > 1 for attempts in state["segment_attempts"].values())


def merge_patch(story: StoryDraft, patch: SegmentPatch) -> StoryDraft:
    """Replace the segments named in the patch, and nothing else (spec 8.8)."""
    patched = {segment.segment_id: segment for segment in patch.segments}
    segments = [patched.get(segment.segment_id, segment) for segment in story.segments]
    return story.model_copy(update={"segments": segments})


def segments_to_revise(state: RunState, max_attempts: int) -> list[str]:
    return [
        segment_id
        for segment_id, status in state["segment_status"].items()
        if status == "revise"
        and state["review_failure_reason"][segment_id] == "content_failed"
        and state["segment_attempts"][segment_id] < max_attempts
    ]


def feedback_for(review: ReviewReport, segment_id: str, attempt: int) -> SegmentFeedback:
    return SegmentFeedback(
        segment_id=segment_id,
        attempt=attempt,
        issues=[
            issue
            for issue in review.issues
            if issue.segment_id == segment_id and issue.severity == "blocking"
        ],
        mismatches=[
            verdict
            for verdict in review.equation_verdicts
            if verdict.segment_id == segment_id and verdict.verdict == "mismatch"
        ],
    )


def revise(node: Node, state: RunState) -> Update:
    story, review, prompt = state["story"], state["review"], state["storyteller_prompt"]
    assert story is not None and review is not None and prompt is not None
    problems = errors_of(state)
    attempts = dict(state["segment_attempts"])
    if problems:  # the last patch did not pass the validator: repair it, as the same attempt
        ids = state["under_review"]
        failed_attempt = attempts[ids[0]] - 1
    else:
        ids = segments_to_revise(state, node.settings.max_revisions_per_segment)
        # A segment that passed is never revised again, so all of these are at the same attempt.
        failed_attempt = attempts[ids[0]]
    attempt = failed_attempt + 1
    feedback = [feedback_for(review, id_, failed_attempt) for id_ in ids]
    prompt = build_prompt(node, state, prompt.preferences_clean, prompt.sanitizer_flags, feedback)

    def only_requested(patch: SegmentPatch) -> list[str]:
        if sorted(segment.segment_id for segment in patch.segments) == sorted(ids):
            return []
        return [f"the patch must contain exactly these segments: {', '.join(ids)}"]

    try:
        patch = node.call(
            "revise",
            prompt,
            SegmentPatch,
            attempt=attempt,
            feedback=problems,
            stamp={"run_id": state["run_id"], "attempt": attempt},
            prepare=set_word_counts,
            check=only_requested,
        )
    except SchemaError as error:
        raise RunFailed("storyteller_schema") from error
    return {
        "storyteller_prompt": prompt,
        "story": merge_patch(story, patch),
        "story_issues": [],
        "story_repairs": STORY_REPAIRS if problems else 0,
        "under_review": ids,
        "segment_attempts": attempts | dict.fromkeys(ids, attempt),
    }
