from typing import Literal

from contracts.models.common import Contract, Depth, Provenance


class TtsSegmentInput(Contract):
    segment_id: str
    narration: str


class TtsRequest(Contract):
    run_id: str
    depth: Depth
    voice_id: str
    sample_rate: Literal[44100] = 44100
    segments: list[TtsSegmentInput]


class SegmentBoundary(Contract):
    segment_id: str
    start_s: float
    end_s: float


class TtsResult(Contract):
    run_id: str
    depth: Depth
    audio_uri: str
    wav_uri: str
    duration_s: float
    boundaries: list[SegmentBoundary]
    provenance: Provenance


class AlignInput(Contract):
    run_id: str
    depth: Depth
    wav_uri: str
    script: str
    language: Literal["en"] = "en"
    boundaries: list[SegmentBoundary]


class WordTiming(Contract):
    segment_id: str
    text: str
    start_s: float
    end_s: float


class AlignResult(Contract):
    run_id: str
    depth: Depth
    words: list[WordTiming]
    mean_confidence: float
    unmatched_tokens: int
    segments_needing_resynthesis: list[str]
    provenance: Provenance
