"""Joining and measuring narration audio (spec 15.1, tool `audio_concat_and_measure`)."""

import re
import wave
from io import BytesIO

from contracts.models.audio import SegmentBoundary, TtsSegmentInput

SAMPLE_RATE = 44100
SEGMENT_GAP_S = 0.25
PARAGRAPH_GAP_S = 0.45
# A blank line at the end of a segment's narration ends a paragraph.
PARAGRAPH_END = re.compile(r"\n[ \t]*\n\s*$")


def gap_after(segment: TtsSegmentInput) -> float:
    return PARAGRAPH_GAP_S if PARAGRAPH_END.search(segment.narration) else SEGMENT_GAP_S


def frames(wav: bytes) -> bytes:
    """The samples of a mono 16-bit WAV at 44.1 kHz. Anything else is refused."""
    with wave.open(BytesIO(wav)) as file:
        if (file.getnchannels(), file.getsampwidth(), file.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError("audio must be mono 16-bit WAV at 44.1 kHz")
        return bytes(file.readframes(file.getnframes()))


def to_wav(samples: bytes) -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(samples)
    return buffer.getvalue()


def duration_s(wav: bytes) -> float:
    return len(frames(wav)) / 2 / SAMPLE_RATE


def concatenate(
    segments: list[TtsSegmentInput], audio: dict[str, bytes]
) -> tuple[bytes, list[SegmentBoundary]]:
    """One WAV of all segments with the silences between them, and where each segment lies.

    Boundaries come from the lengths of the segment files, not from estimates.
    """
    parts: list[bytes] = []
    boundaries = []
    position = 0  # in samples
    for index, segment in enumerate(segments):
        if index:
            silence = round(gap_after(segments[index - 1]) * SAMPLE_RATE)
            parts.append(bytes(2 * silence))
            position += silence
        samples = frames(audio[segment.segment_id])
        parts.append(samples)
        start, position = position, position + len(samples) // 2
        boundaries.append(
            SegmentBoundary(
                segment_id=segment.segment_id,
                start_s=round(start / SAMPLE_RATE, 3),
                end_s=round(position / SAMPLE_RATE, 3),
            )
        )
    return to_wav(b"".join(parts)), boundaries
