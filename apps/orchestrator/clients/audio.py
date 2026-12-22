"""Joining and measuring narration audio (spec 15.1, tool `audio_concat_and_measure`)."""

import re
import shutil
import subprocess
import wave
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from contracts.models.audio import SegmentBoundary, TtsSegmentInput

from orchestrator.clients.base import NotConfigured

SAMPLE_RATE = 44100
SEGMENT_GAP_S = 0.25
PARAGRAPH_GAP_S = 0.45
LOUDNESS = "loudnorm=I=-16:TP=-1.5:LRA=11"  # -16 LUFS integrated (spec 5.9)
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


def ffmpeg(source: Path, target: Path, *options: str) -> None:
    path = shutil.which("ffmpeg")
    if path is None:
        raise NotConfigured("ffmpeg is not installed")
    command = [path, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(source)]
    command += [*options, "-map_metadata", "-1", "-fflags", "+bitexact", "-y", str(target)]
    subprocess.run(command, check=True, capture_output=True, timeout=300)


def normalize(wav: bytes) -> tuple[bytes, bytes]:
    """The narration at -16 LUFS, mono, 44.1 kHz: a WAV for alignment and an MP3 to deliver."""
    with TemporaryDirectory() as folder:
        source, level, mp3 = (Path(folder) / name for name in ("in.wav", "out.wav", "out.mp3"))
        source.write_bytes(wav)
        rate = ["-ar", str(SAMPLE_RATE), "-ac", "1"]
        ffmpeg(source, level, "-af", LOUDNESS, *rate, "-c:a", "pcm_s16le")
        ffmpeg(level, mp3, *rate, "-c:a", "libmp3lame", "-b:a", "128k")
        return level.read_bytes(), mp3.read_bytes()
