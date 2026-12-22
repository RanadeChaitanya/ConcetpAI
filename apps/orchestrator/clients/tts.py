"""Speech for the worker tool `tts_synthesize` (spec 5.9, 6.6). No model is called here."""

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from contracts.models.audio import SegmentBoundary, TtsRequest, TtsSegmentInput

from orchestrator.clients.audio import concatenate, duration_s, normalize
from orchestrator.clients.base import NotConfigured
from orchestrator.clients.fixtures import FIXTURES

AUDIO_FIXTURES = FIXTURES / "audio"


class Voice(Protocol):
    def speak(self, segment: TtsSegmentInput, voice_id: str) -> bytes:
        """The narration of one segment as a mono 16-bit WAV at 44.1 kHz."""
        ...


class FixtureVoice:
    """Replays the test tones in evals/fixtures/audio, one file per segment id."""

    def __init__(self, folder: Path = AUDIO_FIXTURES) -> None:
        self.folder = folder

    def speak(self, segment: TtsSegmentInput, voice_id: str) -> bytes:
        path = self.folder / f"{segment.segment_id}.wav"
        if not path.exists():
            raise NotConfigured(f"no fixture audio for {segment.segment_id}")
        return path.read_bytes()


class KokoroVoice:
    def speak(self, segment: TtsSegmentInput, voice_id: str) -> bytes:
        raise NotConfigured("Kokoro speech synthesis runs in the GPU worker, built in Phase 8")


def speak_segments(
    request: TtsRequest,
    voice: Voice,
    previous: dict[str, bytes] | None = None,
    again: Collection[str] = (),
) -> dict[str, bytes]:
    """One WAV per segment. With `previous`, only the segments in `again` are spoken anew."""
    kept = previous or {}
    return {
        segment.segment_id: kept[segment.segment_id]
        if segment.segment_id in kept and segment.segment_id not in again
        else voice.speak(segment, request.voice_id)
        for segment in request.segments
    }


@dataclass(frozen=True)
class Narration:
    segments: dict[str, bytes]  # kept, so that speaking one segment again changes only that one
    wav: bytes
    mp3: bytes
    duration_s: float  # measured on the normalized file
    boundaries: list[SegmentBoundary]


def narrate(
    request: TtsRequest,
    voice: Voice,
    previous: dict[str, bytes] | None = None,
    again: Collection[str] = (),
) -> Narration:
    segments = speak_segments(request, voice, previous, again)
    joined, boundaries = concatenate(request.segments, segments)
    wav, mp3 = normalize(joined)
    return Narration(segments, wav, mp3, duration_s(wav), boundaries)
