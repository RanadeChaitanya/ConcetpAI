"""Deterministic checks on model output (spec 5.5, 8 and 9). No model is called here."""

import re
from collections import Counter
from collections.abc import Collection

from contracts.models.architect import ArchitectPhaseAResult
from contracts.models.audio import AlignResult, SegmentBoundary, TtsResult
from contracts.models.common import ValidationIssue
from contracts.models.story import Segment, StoryDraft
from contracts.models.terms import TermEntry
from contracts.models.visual import VisualResult

DRAFT_WORDS_TOLERANCE = 0.10
TERM_WORDS = (60, 90)
TERM_ESTIMATE_MAX_S = 32
BOUNDARY_TOLERANCE_S = 0.15
IMAGE_MAX_BYTES = 2_000_000
SCENE_SIZE = (1280, 720)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SENTENCE_END = re.compile(r"[.!?][\"')\]]*$")
MENTIONS_EQUATION = re.compile(r"\b(equation|formula)\b", re.IGNORECASE)


def issue(
    code: str, message: str, segment_id: str | None = None, *, warning: bool = False
) -> ValidationIssue:
    severity = "warning" if warning else "error"
    return ValidationIssue.model_validate(
        {"code": code, "severity": severity, "segment_id": segment_id, "message": message}
    )


def count_words(text: str) -> int:
    return len(text.split())


def target_words(time_budget_s: int, wpm: int) -> int:
    return round(time_budget_s * 0.95 * wpm / 60)


# Architect


def architect_problems(result: ArchitectPhaseAResult) -> list[str]:
    """The rules of section 8.4 that the schema cannot express."""
    problems = []
    fields = [question.field for question in result.questions]
    senses = fields.count("concept_sense")
    if senses > 1:
        problems.append("at most one concept_sense question is allowed")
    if result.verdict == "clear" and result.questions:
        problems.append("verdict clear must not have questions")
    if result.verdict == "concept_ambiguous" and senses != 1:
        problems.append("verdict concept_ambiguous needs exactly one concept_sense question")
    if len(set(fields)) != len(fields):
        problems.append("each field can be asked once")
    for question in result.questions:
        if question.default not in [option.value for option in question.options]:
            problems.append(f"the default of {question.field} is not one of its options")
    return problems


# Story


def balanced(latex: str) -> bool:
    """Braces and \\left \\right pairs match. This does not render the equation."""
    depth = 0
    for character in re.sub(r"\\[{}\\]", "", latex):
        depth += (character == "{") - (character == "}")
        if depth < 0:
            return False
    return depth == 0 and len(re.findall(r"\\left\b", latex)) == len(
        re.findall(r"\\right\b", latex)
    )


def segment_issues(segment: Segment, glossary: Collection[str]) -> list[ValidationIssue]:
    issues = []
    id_ = segment.segment_id
    for term_id in segment.terms_introduced:
        if term_id not in glossary:
            issues.append(issue("unknown_term", f"{term_id} is not in the glossary", id_))
    if segment.equation:
        if segment.visual.kind == "mermaid":
            issues.append(issue("equation_visual", "an equation cannot be a diagram", id_))
        if not balanced(segment.equation.latex):
            issues.append(issue("equation_unbalanced", "the equation has unmatched braces", id_))
    elif MENTIONS_EQUATION.search(segment.narration):
        message = "the narration mentions an equation, but the segment has none"
        issues.append(issue("equation_missing", message, id_, warning=True))
    return issues


def word_budget_issues(story: StoryDraft, target: int) -> list[ValidationIssue]:
    words = sum(count_words(segment.narration) for segment in story.segments)
    allowed = target * DRAFT_WORDS_TOLERANCE
    if abs(words - target) <= allowed:
        return []
    difference = f"{abs(words - target)} words too {'many' if words > target else 'few'}"
    code = "word_budget_exceeded" if words > target else "word_budget_not_reached"
    return [issue(code, f"the story has {words} words, {difference} for a target of {target}")]


def story_issues(
    story: StoryDraft, glossary: Collection[str], target: int
) -> list[ValidationIssue]:
    issues = []
    expected = [f"seg-{number:03}" for number in range(1, len(story.segments) + 1)]
    if [segment.segment_id for segment in story.segments] != expected:
        issues.append(issue("segment_ids", "segment ids must be unique and count up from seg-001"))
    if not story.intuition_map.analogy_breaks.strip():
        issues.append(issue("analogy_breaks_missing", "say where the analogy fails"))
    for segment in story.segments:
        issues += segment_issues(segment, glossary)
    return issues + word_budget_issues(story, target)


def is_subsequence(lower: list[str], higher: list[str]) -> bool:
    remaining = iter(higher)
    return all(item in remaining for item in lower)


def superset_issues(lower: StoryDraft, higher: StoryDraft) -> list[ValidationIssue]:
    """A deeper story keeps everything the shallower one has. First used in Phase 9."""
    issues = []
    ids = [[segment.segment_id for segment in story.segments] for story in (lower, higher)]
    if not is_subsequence(*ids):
        issues.append(issue("superset_segments", "segments are missing or in another order"))
    topics = [story.intuition_map.building_blocks for story in (lower, higher)]
    if not is_subsequence(*topics):
        issues.append(issue("superset_topics", "building blocks are missing or in another order"))
    terms = [{t for s in story.segments for t in s.terms_introduced} for story in (lower, higher)]
    if missing := sorted(terms[0] - terms[1]):
        issues.append(issue("superset_terms", f"terms are missing: {', '.join(missing)}"))
    return issues


# Terms


def term_issues(entry: TermEntry, wpm: int) -> list[ValidationIssue]:
    issues = []
    words = count_words(entry.definition_script)
    if not TERM_WORDS[0] <= words <= TERM_WORDS[1]:
        issues.append(issue("term_words", f"the definition has {words} words, not 60 to 90"))
    seconds = words / wpm * 60
    if seconds > TERM_ESTIMATE_MAX_S:
        message = f"the definition takes about {seconds:.0f} s, the limit is {TERM_ESTIMATE_MAX_S}"
        issues.append(issue("term_duration", message))
    if not entry.gloss.strip():
        issues.append(issue("term_gloss", "the gloss is empty"))
    if not entry.has_example:
        issues.append(issue("term_example", "the definition needs an example"))
    if not entry.has_contrast:
        issues.append(issue("term_contrast", "the definition needs a contrast"))
    return issues


# Visuals


def png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20]), int.from_bytes(data[20:24])


def png_transparent(data: bytes) -> bool:
    """Color types 4 and 6 have alpha. A tRNS chunk, which comes before IDAT, adds it to others."""
    return data[25:26] in (b"\x04", b"\x06") or b"tRNS" in data[: data.find(b"IDAT")]


def visual_issues(result: VisualResult, image: bytes | None) -> list[ValidationIssue]:
    id_ = result.segment_id
    issues = []
    if not result.alt_text.strip():
        issues.append(issue("alt_text_missing", "the visual has no alt text", id_))
    if result.kind == "mermaid":
        if not (result.mermaid_ok and result.mermaid_source):
            issues.append(issue("mermaid_invalid", "the diagram source does not parse", id_))
        return issues
    size = png_size(image or b"")
    if size is None:
        issues.append(issue("image_format", "the image is not a PNG", id_))
    elif size != (result.width, result.height) or (result.kind == "scene" and size != SCENE_SIZE):
        issues.append(issue("image_size", f"the image is {size[0]} x {size[1]}", id_))
    elif result.kind == "equation" and not png_transparent(image or b""):
        issues.append(
            issue("image_opaque", "an equation image needs a transparent background", id_)
        )
    if len(image or b"") >= IMAGE_MAX_BYTES:
        issues.append(issue("image_bytes", "the image is 2 MB or larger", id_))
    return issues


# Audio and sync


def audio_budget_issues(
    duration_s: float, time_budget_s: int, tolerance_pct: float
) -> list[ValidationIssue]:
    if abs(duration_s - time_budget_s) <= time_budget_s * tolerance_pct / 100:
        return []
    return [issue("audio_duration", f"{duration_s:.1f} s of audio for a {time_budget_s} s budget")]


def boundary_problems(boundaries: list[SegmentBoundary], segment_ids: list[str]) -> list[str]:
    if [boundary.segment_id for boundary in boundaries] != segment_ids:
        return ["the audio must contain every segment once, in order"]
    times = [time for boundary in boundaries for time in (boundary.start_s, boundary.end_s)]
    if times != sorted(times):
        return ["segment boundaries must not go backwards"]
    return []


def sync_issues(
    story: StoryDraft,
    audio: TtsResult,
    alignment: AlignResult,
    *,
    unmatched_max: float,
    sentence_gap_s: float,
    boundary_gap_s: float,
) -> list[ValidationIssue]:
    """The rules of section 8.11. Every error names the segment that has to be spoken again."""
    issues = [
        issue("resynthesis_requested", "the aligner could not match this segment", segment_id)
        for segment_id in alignment.segments_needing_resynthesis
    ]
    bounds = {boundary.segment_id: boundary for boundary in audio.boundaries}
    matched = Counter(word.segment_id for word in alignment.words)
    for segment in story.segments:
        id_ = segment.segment_id
        total = count_words(segment.narration)
        if (total - matched[id_]) / total > unmatched_max:
            issues.append(issue("words_unmatched", f"{matched[id_]} of {total} words found", id_))
    for word in alignment.words:
        bound = bounds.get(word.segment_id)
        if (
            bound is None
            or word.start_s < bound.start_s - BOUNDARY_TOLERANCE_S
            or word.end_s > bound.end_s + BOUNDARY_TOLERANCE_S
        ):
            issues.append(issue("word_outside_segment", "a word lies outside", word.segment_id))
    for word, following in zip(alignment.words, alignment.words[1:], strict=False):
        if following.start_s < word.start_s:
            issues.append(issue("words_unordered", "word times go backwards", following.segment_id))
        if word.segment_id != following.segment_id:
            continue
        limit = boundary_gap_s if SENTENCE_END.search(word.text) else sentence_gap_s
        if following.start_s - word.end_s > limit:
            issues.append(issue("word_gap", f"a pause longer than {limit} s", word.segment_id))
    return issues
