"""Word timings for the worker tool `align_words` (spec 5.8, 15.2). No model is called here."""

from collections import Counter
from dataclasses import dataclass
from functools import partial
from typing import Protocol

from contracts.models.audio import AlignInput, SegmentBoundary, WordTiming

from orchestrator.clients.base import NotConfigured
from orchestrator.validators import BOUNDARY_TOLERANCE_S


@dataclass(frozen=True)
class SpokenWord:
    """One word of the script as the aligner heard it. The segment is decided afterwards."""

    text: str
    start_s: float
    end_s: float


class Aligner(Protocol):
    def align(self, wav: bytes, payload: AlignInput) -> list[SpokenWord]: ...


class FixtureAligner:
    """Spreads the words of each segment evenly over its boundary window."""

    def align(self, wav: bytes, payload: AlignInput) -> list[SpokenWord]:
        # shortcut: one script line per segment, blank lines ignored; the real aligner has no limit.
        lines = [line for line in payload.script.split("\n") if line.strip()]
        if len(lines) != len(payload.boundaries):
            raise ValueError("the fixture aligner needs one script line per segment")
        words = []
        for line, bound in zip(lines, payload.boundaries, strict=True):
            texts = line.split()
            step = (bound.end_s - bound.start_s) / len(texts)
            for index, text in enumerate(texts):
                start = bound.start_s + index * step
                words.append(SpokenWord(text, round(start, 3), round(start + step * 0.9, 3)))
        return words


class WhisperXAligner:
    def align(self, wav: bytes, payload: AlignInput) -> list[SpokenWord]:
        raise NotConfigured("WhisperX alignment runs in the GPU worker, built in Phase 8")


def distance(word: SpokenWord, bound: SegmentBoundary) -> float:
    middle = (word.start_s + word.end_s) / 2
    return max(bound.start_s - middle, middle - bound.end_s, 0.0)


def assign_segments(
    words: list[SpokenWord], boundaries: list[SegmentBoundary]
) -> tuple[list[WordTiming], Counter[str]]:
    """Give every word the segment nearest to it (spec 15.2).

    A word more than 150 ms outside that segment's window counts as unmatched for the segment.
    """
    timings, unmatched = [], Counter[str]()
    for word in words:
        bound = min(boundaries, key=partial(distance, word))
        if (
            word.start_s < bound.start_s - BOUNDARY_TOLERANCE_S
            or word.end_s > bound.end_s + BOUNDARY_TOLERANCE_S
        ):
            unmatched[bound.segment_id] += 1
        timings.append(
            WordTiming(
                segment_id=bound.segment_id, text=word.text, start_s=word.start_s, end_s=word.end_s
            )
        )
    return timings, unmatched


def needing_resynthesis(
    timings: list[WordTiming], unmatched: Counter[str], unmatched_max: float
) -> list[str]:
    """The segments whose share of unmatched words is above the limit (spec 8.11)."""
    counts = Counter(timing.segment_id for timing in timings)
    return [id_ for id_, total in counts.items() if unmatched[id_] / total > unmatched_max]
