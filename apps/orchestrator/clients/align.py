"""Word timings for the worker tool `align_words` (spec 5.8, 15.2). No model is called here."""

from dataclasses import dataclass
from typing import Protocol

from contracts.models.audio import AlignInput

from orchestrator.clients.base import NotConfigured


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
