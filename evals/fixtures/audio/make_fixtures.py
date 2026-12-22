"""Write the short test WAVs in this folder. Test fixtures only: tones, not speech.

Run from the repository root: `uv run python evals/fixtures/audio/make_fixtures.py`.
The output is deterministic, so a test checks that the committed files match it.
"""

import io
import math
import wave
from array import array
from pathlib import Path

SAMPLE_RATE = 44100
FOLDER = Path(__file__).parent
# segment id: (seconds, frequency in Hz, peak amplitude). Quiet on purpose, to test loudness.
TONES = {
    "seg-001": (0.4, 220.0, 0.05),
    "seg-002": (0.5, 330.0, 0.1),
    "seg-003": (0.3, 440.0, 0.02),
}


def tone(seconds: float, frequency: float, amplitude: float) -> bytes:
    """A mono 16-bit WAV with a short fade in and out, so the joins do not click."""
    count = round(seconds * SAMPLE_RATE)
    fade = SAMPLE_RATE // 100
    samples = array("h")
    for n in range(count):
        envelope = min(1.0, n / fade, (count - 1 - n) / fade)
        value = amplitude * envelope * math.sin(2 * math.pi * frequency * n / SAMPLE_RATE)
        samples.append(round(value * 32767))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(samples.tobytes())
    return buffer.getvalue()


def fixtures() -> dict[str, bytes]:
    return {f"{id_}.wav": tone(*values) for id_, values in TONES.items()}


if __name__ == "__main__":
    for name, data in fixtures().items():
        (FOLDER / name).write_bytes(data)
