# Fixtures

Hand-written test fixtures, not model output. No model has produced any of these files.

- `<concept>/<job>[.<subject>][.a<attempt>][.repair].json` holds the answer to one request. The most
  specific file wins. `replies` has one entry per turn: a reply with `tool_calls` is followed by the
  next one.
- `<concept>/scenarios/<name>/` overrides only the files that differ from the clear path.
- `<concept>/glossary.json` seeds the glossary with the terms of the fixture story.
- `glossary/mechanics.json` is a small mechanics glossary for the lookup tests. It is not seeded.
- Run ids, provenance and word counts are filled in by the orchestrator, as for a real model.
- The audio files are placeholders. Word timings are evenly spaced.
- `audio/` holds short test tones, not speech, written by `audio/make_fixtures.py`. They stand in for
  the voice of single segments.
