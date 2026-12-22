from typing import Any

import pytest
from contracts.models.architect import ArchitectPhaseAResult
from contracts.models.audio import AlignResult, TtsResult, WordTiming
from contracts.models.common import ValidationIssue
from contracts.models.story import StoryDraft
from contracts.models.terms import TermEntry
from contracts.models.visual import VisualResult
from orchestrator.clients.fixtures import FIXTURES
from orchestrator.validators import (
    architect_problems,
    audio_budget_issues,
    balanced,
    boundary_problems,
    story_issues,
    superset_issues,
    sync_issues,
    target_words,
    term_issues,
    visual_issues,
)

from tests.contracts.samples import SAMPLES
from tests.unit.fixture_files import load

PENDULUM = FIXTURES / "pendulum"
GLOSSARY = {"pendulum", "restoring-force", "amplitude", "period"}


def codes(issues: list[ValidationIssue]) -> list[str]:
    return [issue.code for issue in issues]


@pytest.fixture
def story() -> StoryDraft:
    return load(PENDULUM / "storyteller.json", StoryDraft)


def changed(story: StoryDraft, index: int, **values: Any) -> StoryDraft:
    segments = [segment.model_dump() for segment in story.segments]
    segments[index] |= values
    return StoryDraft.model_validate(story.model_dump() | {"segments": segments})


def test_target_words_follow_time_and_speed() -> None:
    assert target_words(120, 140) == 266
    assert target_words(240, 140) == 532
    assert target_words(120, 100) == 190


def test_a_good_story_has_no_issues(story: StoryDraft) -> None:
    assert story_issues(story, GLOSSARY, 266) == []


def test_term_that_is_not_in_the_glossary_fails(story: StoryDraft) -> None:
    issues = story_issues(story, GLOSSARY - {"period"}, 266)
    assert [(i.code, i.severity, i.segment_id) for i in issues] == [
        ("unknown_term", "error", "seg-003")
    ]


@pytest.mark.parametrize(
    ("target", "expected"),
    [(276, []), (251, []), (250, ["word_budget_exceeded"]), (307, ["word_budget_not_reached"])],
)
def test_word_budget_allows_10_percent(story: StoryDraft, target: int, expected: list[str]) -> None:
    assert codes(story_issues(story, GLOSSARY, target)) == expected


def test_word_budget_issue_names_the_exact_overage(story: StoryDraft) -> None:
    [issue] = story_issues(story, GLOSSARY, 200)
    assert issue.message == "the story has 276 words, 76 words too many for a target of 200"


@pytest.mark.parametrize("wrong", ["seg-001", "seg-009"])
def test_segment_ids_must_be_unique_and_sequential(story: StoryDraft, wrong: str) -> None:
    assert codes(story_issues(changed(story, 1, segment_id=wrong), GLOSSARY, 266)) == [
        "segment_ids"
    ]


def test_blank_analogy_breaks_fail(story: StoryDraft) -> None:
    story.intuition_map.analogy_breaks = " " * 20
    assert codes(story_issues(story, GLOSSARY, 266)) == ["analogy_breaks_missing"]


def test_equation_rules(story: StoryDraft) -> None:
    diagram = {"kind": "mermaid", "spec": "flowchart LR", "alt_text": "x"}
    assert codes(story_issues(changed(story, 3, visual=diagram), GLOSSARY, 266)) == [
        "equation_visual"
    ]
    broken = changed(story, 3, equation={"latex": r"\frac{L}{g"})
    assert codes(story_issues(broken, GLOSSARY, 266)) == ["equation_unbalanced"]
    narration = story.segments[0].narration + " This equation says it."
    [issue] = story_issues(changed(story, 0, narration=narration), GLOSSARY, 266)
    assert (issue.code, issue.severity) == ("equation_missing", "warning")


@pytest.mark.parametrize(
    ("latex", "expected"),
    [
        (r"T = 2\pi\sqrt{\frac{L}{g}}", True),
        (r"\left( x \right)", True),
        (r"\{ a \}", True),
        (r"\frac{L}{g", False),
        ("}{", False),
        (r"\left( x )", False),
    ],
)
def test_balanced_latex(latex: str, expected: bool) -> None:
    assert balanced(latex) is expected


# The superset check stands alone: no Phase 3 run uses it (docs/DECISIONS.md).


def test_a_deeper_story_may_only_add(story: StoryDraft) -> None:
    longer = changed(story, 4, terms_introduced=["frequency"])
    extra = longer.segments[4].model_copy(update={"segment_id": "seg-006"})
    longer = longer.model_copy(update={"segments": [*longer.segments, extra]})
    assert superset_issues(story, longer) == []
    assert codes(superset_issues(longer, story)) == ["superset_segments", "superset_terms"]


def test_superset_keeps_order_and_topics(story: StoryDraft) -> None:
    moved = story.model_copy(update={"segments": story.segments[::-1]})
    assert codes(superset_issues(story, moved)) == ["superset_segments"]
    blocks = story.intuition_map.building_blocks[1:]
    fewer = story.intuition_map.model_copy(update={"building_blocks": blocks})
    other = story.model_copy(update={"intuition_map": fewer})
    assert codes(superset_issues(story, other)) == ["superset_topics"]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, []),
        ({"has_example": False}, ["term_example"]),
        ({"has_contrast": False}, ["term_contrast"]),
        ({"gloss": " "}, ["term_gloss"]),
        ({"definition_script": "swinging " * 50}, ["term_words"]),
        ({"definition_script": "swings " * 80}, ["term_duration"]),
        ({"definition_script": "swings " * 95}, ["term_words", "term_duration"]),
    ],
)
def test_term_rules(changes: dict[str, Any], expected: list[str]) -> None:
    entry = load(PENDULUM / "term_writer.period.json", TermEntry)
    entry = TermEntry.model_validate(entry.model_dump() | changes)
    assert codes(term_issues(entry, 140)) == expected


def visual(**changes: Any) -> VisualResult:
    values = {"run_id": "r", "segment_id": "seg-001", "kind": "scene", "image_uri": "x"}
    values |= {"mermaid_source": None, "mermaid_ok": None, "alt_text": "A swing."}
    values |= {"width": 1280, "height": 720, "provenance": None}
    return VisualResult.model_validate(values | changes)


def test_image_rules() -> None:
    image = (PENDULUM / "image.png").read_bytes()
    assert visual_issues(visual(), image) == []
    assert codes(visual_issues(visual(alt_text=" "), image)) == ["alt_text_missing"]
    assert codes(visual_issues(visual(), b"GIF89a")) == ["image_format"]
    assert codes(visual_issues(visual(), None)) == ["image_format"]
    assert codes(visual_issues(visual(width=640), image)) == ["image_size"]
    assert codes(visual_issues(visual(), image + b"\0" * 2_000_000)) == ["image_bytes"]


def test_diagram_rules() -> None:
    diagram = {"kind": "mermaid", "image_uri": None, "mermaid_source": "flowchart LR"}
    assert visual_issues(visual(**diagram, mermaid_ok=True), None) == []
    assert codes(visual_issues(visual(**diagram, mermaid_ok=False), None)) == ["mermaid_invalid"]


def test_audio_must_be_within_5_percent_of_the_time_budget() -> None:
    for duration in (114, 120, 126):
        assert audio_budget_issues(duration, 120, 5) == []
    for duration in (113.9, 126.1):
        assert codes(audio_budget_issues(duration, 120, 5)) == ["audio_duration"]


def sync(story: StoryDraft, change: Any = None) -> list[ValidationIssue]:
    audio = load(PENDULUM / "tts.json", TtsResult, audio_uri="a", wav_uri="b")
    alignment = load(PENDULUM / "align.json", AlignResult)
    if change:
        change(alignment.words)
    return sync_issues(
        story, audio, alignment, unmatched_max=0.05, sentence_gap_s=0.6, boundary_gap_s=1.2
    )


def test_good_alignment_has_no_issues(story: StoryDraft) -> None:
    assert sync(story) == []


def pause_after(words: list[WordTiming], index: int, seconds: float) -> None:
    """Move the words around one pause apart, inside a long segment."""
    for word in words:
        word.start_s, word.end_s = word.start_s / 10, word.end_s / 10
    for word in words[index + 1 :]:
        word.start_s, word.end_s = word.start_s + seconds, word.end_s + seconds


def test_pauses_inside_a_sentence_are_shorter_than_between_sentences(story: StoryDraft) -> None:
    texts = story.segments[0].narration.split()
    inside, ending = 5, next(i for i, text in enumerate(texts) if text.endswith("."))
    assert texts[inside][-1].isalpha()

    def gaps(index: int, seconds: float) -> int:
        issues = sync(story, lambda words: pause_after(words, index, seconds))
        return codes(issues).count("word_gap")

    assert (gaps(inside, 0.5), gaps(inside, 0.8)) == (0, 1)
    assert (gaps(ending, 0.8), gaps(ending, 1.1), gaps(ending, 1.4)) == (0, 0, 1)


def test_missing_words_flag_their_segment(story: StoryDraft) -> None:
    def drop(words: list[WordTiming]) -> None:
        first = next(i for i, word in enumerate(words) if word.segment_id == "seg-002")
        del words[first : first + 3]

    issues = sync(story, drop)
    assert [(i.code, i.segment_id) for i in issues] == [("words_unmatched", "seg-002")]


def test_a_word_outside_its_segment_is_flagged(story: StoryDraft) -> None:
    def move(words: list[WordTiming]) -> None:
        words[0].segment_id = "seg-004"

    assert ("word_outside_segment", "seg-004") in [
        (issue.code, issue.segment_id) for issue in sync(story, move)
    ]


def drop_from_first_segment(count: int) -> Any:
    def drop(words: list[WordTiming]) -> None:
        del words[50 - count : 50]  # the last words of seg-001, so no pause appears

    return drop


def test_more_than_5_percent_unmatched_words_flag_the_segment(story: StoryDraft) -> None:
    assert len(story.segments[0].narration.split()) == 50
    assert sync(story, drop_from_first_segment(2)) == []
    issues = sync(story, drop_from_first_segment(3))
    assert [(i.code, i.segment_id) for i in issues] == [("words_unmatched", "seg-001")]


def test_word_times_must_not_go_backwards(story: StoryDraft) -> None:
    def swap(words: list[WordTiming]) -> None:
        words[3].start_s, words[4].start_s = words[4].start_s, words[3].start_s

    assert ("words_unordered", "seg-001") in [(i.code, i.segment_id) for i in sync(story, swap)]


def test_a_word_may_end_up_to_150_ms_after_its_segment(story: StoryDraft) -> None:
    def stretch(seconds: float) -> Any:
        def change(words: list[WordTiming]) -> None:
            last = max(i for i, word in enumerate(words) if word.segment_id == "seg-001")
            words[last].end_s = 21.196 + seconds

        return change

    assert sync(story, stretch(0.14)) == []
    assert codes(sync(story, stretch(0.16))) == ["word_outside_segment"]


def test_a_word_of_an_unknown_segment_is_flagged(story: StoryDraft) -> None:
    def rename(words: list[WordTiming]) -> None:
        words[-1].segment_id = "seg-009"

    assert ("word_outside_segment", "seg-009") in [
        (issue.code, issue.segment_id) for issue in sync(story, rename)
    ]


def test_the_aligner_can_ask_to_speak_one_segment_again(story: StoryDraft) -> None:
    audio = load(PENDULUM / "tts.json", TtsResult, audio_uri="a", wav_uri="b")
    alignment = load(PENDULUM / "align.json", AlignResult)
    alignment.segments_needing_resynthesis = ["seg-004"]
    issues = sync_issues(
        story, audio, alignment, unmatched_max=0.05, sentence_gap_s=0.6, boundary_gap_s=1.2
    )
    assert [(i.code, i.segment_id) for i in issues] == [("resynthesis_requested", "seg-004")]


def test_boundaries_must_be_complete_and_in_order() -> None:
    audio = load(PENDULUM / "tts.json", TtsResult, audio_uri="a", wav_uri="b")
    ids = [boundary.segment_id for boundary in audio.boundaries]
    assert boundary_problems(audio.boundaries, ids) == []
    assert boundary_problems(audio.boundaries[1:], ids) != []
    audio.boundaries[1].start_s = 0
    assert boundary_problems(audio.boundaries, ids) != []


QUESTION = SAMPLES["ArchitectQuestion"]


@pytest.mark.parametrize(
    ("verdict", "questions", "valid"),
    [
        ("clear", [], True),
        ("clear", [{"field": "angle"}], False),
        ("concept_ambiguous", [{"field": "concept_sense"}], True),
        ("concept_ambiguous", [], False),
        ("concept_ambiguous", [{"field": "concept_sense"}] * 2, False),
        ("term_ambiguous", [{"field": "angle"}, {"field": "angle"}], False),
        ("term_ambiguous", [{"field": "angle", "default": "something else"}], False),
        ("term_ambiguous", [{"field": "angle"}, {"field": "math_level"}], True),
    ],
)
def test_architect_rules(verdict: str, questions: list[dict[str, str]], valid: bool) -> None:
    result = ArchitectPhaseAResult.model_validate(
        SAMPLES["ArchitectPhaseAResult"]
        | {"verdict": verdict, "questions": [QUESTION | question for question in questions]}
    )
    assert (architect_problems(result) == []) is valid
