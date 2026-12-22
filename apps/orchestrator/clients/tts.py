"""Speech for the worker tool `tts_synthesize` (spec 5.9, 6.6). No model is called here."""

from pathlib import Path
from typing import Protocol

from contracts.models.audio import TtsSegmentInput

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
