Track decisions. Binding for this track only. Linked from docs/DECISIONS.md when the track merges.

## Mermaid validation

- `apps/workers/mermaid/validate.mjs` runs `mermaid.parse` (mermaid 13.0.0) in Node. It reads
  `{"source"}` on stdin and writes `{"ok", "error"}`. No DOM shim is needed: `mermaid.parse` runs in
  plain Node. Only rendering needs a browser, and that is the frontend's part.
- An empty or blank source, a syntax error and an unknown diagram type are rejected.
- `MermaidClient` in `apps/orchestrator/clients/mermaid.py` is real, not a stub, because it calls no
  model. It starts one Node process per diagram. It raises `NotConfigured` when Node or the
  installed package is missing. In fixture mode the run still uses `mermaid.json`.
- `apps/workers/mermaid` is a pnpm workspace package, so `pnpm install` installs the parser. CI
  installs Node and that package before pytest.
- `test_real_clients_refuse_to_pretend` no longer expects `NotConfigured` from the Mermaid client.

## Image validator

- Size: Section 9.3 says "under 2 MB". An image of 2,000,000 bytes or more is rejected
  (`IMAGE_MAX_BYTES`, decimal megabytes, as the existing code had it). 1,999,999 bytes pass.
- Dimensions: `VisualRequest` carries no size, so the request's kind sets it. A scene is 1280 x 720
  (Section 5.10). An equation must have the size the worker reports in `width` and `height`.
- Format: the PNG signature and an IHDR chunk. An equation image must also be transparent
  (Section 5.10): color type 4 or 6, or a tRNS chunk. The code is `image_opaque`.
- The pendulum fixture gets `equation.png` (640 x 160, transparent) for `seg-004`.

## Image safety check

- `apps/orchestrator/guards/output_guard.py` holds the `ImageClassifier` interface. The fixture
  classifier flags an image that contains the bytes `fixture-nsfw` (the `image_unsafe` scenario
  puts them in a PNG text chunk). The real classifier raises `NotConfigured`. `MODEL_CLIENTS`
  chooses between them.
- A flagged image is discarded with the error `image_unsafe`. The segment then gets the Mermaid
  diagram in `VisualState.fallback_mermaid` if there is one, or no visual (Section 13.3).
- Contract request (not made, owner to decide): `VisualSpec` has one `kind`, so an image segment has
  no Mermaid source to fall back to, and `fallback_mermaid` is never filled by a run today. An
  optional `VisualSpec.fallback_mermaid: str | None` (Section 8.6) written by the storyteller would
  fill it. Until then a discarded image always leaves the segment without a visual.

## Alt text

- Every visual, Mermaid diagrams included, needs alt text that is not blank (`alt_text_missing`).
- An equation's alt text is the storyteller's alt text followed by "Read aloud:" and the spoken
  reading of the LaTeX, made by code (`apps/orchestrator/alt_text.py`), unless the reading is
  already in it. So it is never empty, and it always has the reading (Section 16.7). The reading
  covers fractions, roots, powers, indices and named symbols, not matrices or cases.
- The storyteller's own alt text is kept first, because the reviewer's phase 2 compares it with
  the LaTeX (Section 5.10).

## Assembler

- The assembler already puts each segment's `VisualResult` (Section 8.12) in `PackageSegment.visual`,
  or `None` when the segment has no visual. No code change was needed; the integration test
  `test_the_package_carries_one_visual_result_per_drawn_segment` covers it. It needs Postgres and
  MinIO, so it runs in CI only.
