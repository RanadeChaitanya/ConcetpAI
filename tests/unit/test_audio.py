import runpy
import wave
from io import BytesIO

import pytest
from contracts.models.audio import AlignInput, SegmentBoundary, TtsRequest, TtsSegmentInput
from orchestrator.clients.align import FixtureAligner, WhisperXAligner
from orchestrator.clients.audio import concatenate, duration_s, frames, to_wav
from orchestrator.clients.base import NotConfigured
from orchestrator.clients.tts import AUDIO_FIXTURES, FixtureVoice, KokoroVoice, speak_segments

SEGMENTS = [
    TtsSegmentInput(segment_id="seg-001", narration="A swing moves back and forth."),
    TtsSegmentInput(segment_id="seg-002", narration="Gravity pulls it back to the middle."),
    TtsSegmentInput(segment_id="seg-003", narration="That is a pendulum."),
]


def test_committed_fixture_audio_matches_the_script() -> None:
    script = runpy.run_path(str(AUDIO_FIXTURES / "make_fixtures.py"))
    for name, data in script["fixtures"]().items():
        assert (AUDIO_FIXTURES / name).read_bytes() == data


def test_the_fixture_voice_speaks_mono_44_1_khz_wav() -> None:
    for segment in SEGMENTS:
        with wave.open(BytesIO(FixtureVoice().speak(segment, "af_heart"))) as file:
            assert (file.getnchannels(), file.getsampwidth(), file.getframerate()) == (1, 2, 44100)
    unknown = TtsSegmentInput(segment_id="seg-009", narration="Not recorded.")
    with pytest.raises(NotConfigured):
        FixtureVoice().speak(unknown, "af_heart")


def test_real_speech_and_alignment_are_not_built() -> None:
    with pytest.raises(NotConfigured):
        KokoroVoice().speak(SEGMENTS[0], "af_heart")
    with pytest.raises(NotConfigured):
        WhisperXAligner().align(b"", align_input([(0, 1)]))


def align_input(windows: list[tuple[float, float]]) -> AlignInput:
    return AlignInput(
        run_id="run",
        depth=1,
        wav_uri="s3://audio",
        script="\n".join(segment.narration for segment in SEGMENTS[: len(windows)]),
        boundaries=[
            SegmentBoundary(segment_id=f"seg-00{n}", start_s=start, end_s=end)
            for n, (start, end) in enumerate(windows, 1)
        ],
    )


def test_the_fixture_aligner_keeps_words_in_order_and_inside_their_segment() -> None:
    payload = align_input([(0, 2), (2.25, 5), (5.45, 6)])
    words = FixtureAligner().align(b"", payload)
    assert [word.text for word in words] == payload.script.split()
    assert [word.start_s for word in words] == sorted(word.start_s for word in words)
    start = 0
    for bound, segment in zip(payload.boundaries, SEGMENTS, strict=True):
        own = words[start : start + len(segment.narration.split())]
        start += len(own)
        assert all(bound.start_s <= w.start_s < w.end_s <= bound.end_s for w in own)
    wrong = align_input([(0, 2), (2.25, 5)]).model_copy(update={"script": "one line only"})
    with pytest.raises(ValueError):
        FixtureAligner().align(b"", wrong)


def request(segments: list[TtsSegmentInput] = SEGMENTS) -> TtsRequest:
    return TtsRequest(run_id="run", depth=1, voice_id="af_heart", segments=segments)


def test_segments_are_joined_with_silence_and_their_boundaries_recorded() -> None:
    paragraph = SEGMENTS[1].model_copy(update={"narration": SEGMENTS[1].narration + "\n\n"})
    segments = [SEGMENTS[0], paragraph, SEGMENTS[2]]
    wav, boundaries = concatenate(segments, speak_segments(request(segments), FixtureVoice()))
    # The tones last 0.4, 0.5 and 0.3 s. 250 ms between segments, 450 ms after a paragraph.
    assert [(b.segment_id, b.start_s, b.end_s) for b in boundaries] == [
        ("seg-001", 0.0, 0.4),
        ("seg-002", 0.65, 1.15),
        ("seg-003", 1.6, 1.9),
    ]
    assert duration_s(wav) == pytest.approx(1.9)
    samples = frames(wav)
    assert samples[2 * 17640 : 2 * 28665] == bytes(2 * 11025)  # the first gap is silent


def test_speaking_one_segment_again_keeps_the_others() -> None:
    first = speak_segments(request(), FixtureVoice())

    class Longer:
        def speak(self, segment: TtsSegmentInput, voice_id: str) -> bytes:
            return to_wav(frames(FixtureVoice().speak(segment, voice_id)) * 2)

    second = speak_segments(request(), Longer(), previous=first, again={"seg-002"})
    assert {k for k in first if first[k] != second[k]} == {"seg-002"}
    _, before = concatenate(SEGMENTS, first)
    _, after = concatenate(SEGMENTS, second)
    assert before[0] == after[0]
    assert after[1].end_s - after[1].start_s == pytest.approx(1.0)
    assert after[2].end_s - after[2].start_s == pytest.approx(before[2].end_s - before[2].start_s)


def test_audio_in_another_format_is_refused() -> None:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(44100)
        file.writeframes(bytes(8))
    with pytest.raises(ValueError):
        frames(buffer.getvalue())
