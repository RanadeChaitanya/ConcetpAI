Track decisions. Binding for this track only. Linked from docs/DECISIONS.md when the track merges.

## Glossary lookup is a function, not yet a model tool

- Date: 2026-12-22
- Section: 6.1.
- Decision: `glossary_lookup` lives in `apps/orchestrator/glossary.py`. It matches label and aliases
  fuzzily (same words, the query as whole words of the name, or an edit ratio of at least 0.8), then the exact
  `term_id`. A domain keeps only the senses used in that domain. Query and limit are checked. It
  only reads the glossary it is given.
- No model calls it yet: offering it as a tool to the architect, storyteller, term writer and R3
  needs real models, which this track does not use. `load_context` keeps its own scan of the request
  text, because the request can be longer than the 64 characters a query allows.
- The tests use `evals/fixtures/glossary/mechanics.json`, a small mechanics glossary with only the
  entries they need. It is not seeded, so the fixture runs see the same glossary as before.

## Creating glossary entries stays deferred

- Date: 2026-12-22
- Decision: "The glossary is seeded for the fixture concept" in docs/DECISIONS.md gives creation to
  Phase 6. Creating an entry needs a model to write the senses, and real models are out of scope for
  this track, so creation stays deferred. A term that is not in the glossary still fails validation
  (`unknown_term`).

## Contract request: label in GlossaryMatch

- Date: 2026-12-22
- Section 6.1 lists `label` in each match of `glossary_lookup`, but `GlossaryMatch` (Section 8.10)
  has only `term_id` and `senses`.
- Request: add `label: str` to `GlossaryMatch`, with the usual version bump, schema snapshot and
  TypeScript types. Until the owner decides, the lookup returns `GlossaryMatch` unchanged.
- Not changed by this track.
