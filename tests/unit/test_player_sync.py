import random

from contracts.models.audio import SegmentBoundary, WordTiming
from orchestrator.player_sync import Cue, cue

BOUNDARIES = [
    SegmentBoundary(segment_id="seg-001", start_s=0.0, end_s=1.0),
    SegmentBoundary(segment_id="seg-002", start_s=1.25, end_s=2.0),
]
WORDS = [
    WordTiming(segment_id="seg-001", text="A", start_s=0.0, end_s=0.3),
    WordTiming(segment_id="seg-001", text="swing.", start_s=0.3, end_s=0.9),
    WordTiming(segment_id="seg-002", text="It", start_s=1.25, end_s=1.5),
    WordTiming(segment_id="seg-002", text="returns.", start_s=1.7, end_s=2.0),
]


def at(time_s: float) -> Cue:
    return cue(time_s, WORDS, BOUNDARIES)


def test_the_word_and_segment_at_a_time() -> None:
    assert at(0.1) == Cue(0, "seg-001", 0.1)
    assert at(0.3) == Cue(1, "seg-001", 0.3)  # a word starts where the last one ends
    assert at(1.3).word == 2
    assert at(1.3).sim_time_s is not None and abs(at(1.3).sim_time_s - 0.05) < 1e-9


def test_pauses_highlight_no_word() -> None:
    assert at(0.95) == Cue(None, "seg-001", 0.95)  # a pause inside a segment
    assert at(1.6).word is None and at(1.6).segment_id == "seg-002"


def test_visuals_are_hidden_between_and_outside_segments() -> None:
    assert at(1.1) == Cue(None, None, None)
    assert at(-0.5) == Cue(None, None, None)
    assert at(2.5) == Cue(None, None, None)


def test_seeking_and_scrubbing_give_the_same_answer_as_playing() -> None:
    times = [n / 100 for n in range(-10, 230)]
    played = [at(time) for time in times]
    order = list(range(len(times)))
    random.Random(7).shuffle(order)  # a scrub jumps back and forth
    assert {index: at(times[index]) for index in order} == dict(enumerate(played))


def test_the_simulation_seeks_to_the_time_inside_its_segment() -> None:
    for time_s in (1.25, 1.6, 2.0):
        result = at(time_s)
        assert result.segment_id == "seg-002" and result.sim_time_s == time_s - 1.25
