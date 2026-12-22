Track decisions. Binding for this track only. Linked from docs/DECISIONS.md when the track merges.

## Scope

- Track C builds the model-free part of Phase 8 with fixtures. Kokoro and WhisperX, the GPU worker
  and the player UI are not part of it.
- `TtsClient` and `AlignClient` in `clients/real.py` stay as they are. The graph still gets speech
  and word timings through them, or through the JSON fixtures. Wiring `narrate` and the aligner into a
  worker belongs to the GPU worker of Phase 8.

## Decisions

- **Paragraphs.** The story has no paragraph field. A segment whose narration ends with a blank line
  ends a paragraph, and the next segment follows after 450 ms. Otherwise segments are 250 ms apart
  (Section 15.1). Whether the Storyteller writes such blank lines is open until real models run.
- **No new dependency.** WAV files are read and joined with the standard `wave` module, because the
  audio is always mono 16-bit at 44.1 kHz. numpy and soundfile are not needed yet.
- **Loudness.** One ffmpeg `loudnorm` pass to -16 LUFS integrated, true peak -1.5 dB. The normalized
  WAV is the alignment file and the source of the measured duration. The MP3 is 128 kbps, mono,
  44.1 kHz. CI installs ffmpeg when the runner lacks it. Without ffmpeg the tests are skipped with the
  reason "ffmpeg is not installed".
- **Words outside their segment** (Section 15.2) go to the nearest segment and count as unmatched
  there. The worker compares that count with the words it gave the segment, because it has no
  per-segment script. The orchestrator still checks each segment against the story's word count.
- **Fixture aligner.** It needs one script line per segment. The real aligner has no such limit.
- **Player sync** is a pure Python function in `apps/orchestrator/player_sync.py`. Track D owns the
  player and will port it to TypeScript or consume its rules. The tests there are the reference.

## Contract requests

None.
