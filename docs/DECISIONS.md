# Decisions

Where the code deviates from, or adds to, the build specification.

## GraphNeighbor is defined by the code

- Date: 2026-12-21
- Deviation: the specification uses `GraphNeighbor` in Section 8.5 and describes its data in
  Section 6.1, but never defines the model.
- Decision: `packages/contracts/models/graph.py` defines it with the fields the
  `concept_graph_neighbors` tool returns: `concept_id: str`, `title: str`,
  `one_line_summary: str`, `relation: str`.
- Specification: definition added to Section 8.14.

## MinIO uses the Chainguard build

- Date: 2026-12-21
- Deviation: the specification names MinIO, but pulling `minio/minio` from Docker Hub and
  `quay.io/minio/minio` was refused.
- Decision: `docker-compose.yml` uses
  `cgr.dev/chainguard/minio@sha256:c20251e189233dc49ed79646784d8ffa01ce5571f9a77754d2a53af0447ab904`.
- Tag: `latest` when pulled on 2026-12-21, reporting MinIO `RELEASE.2026-12-21T00-09-29Z`. Compose
  pins the digest only, because `latest` moves.
- Specification: Sections 3.3 and 17 updated.

## TypeScript is pinned to 6.0.3

- Date: 2026-12-21
- Deviation: the specification gives no version, and the newest release is 7.1.2.
- Decision: stay on 6.0.3. `typescript-eslint` 8.76.0 supports TypeScript `>=4.8.4 <6.1.0`, so
  version 7 would leave linting unsupported.
- Revisit when `typescript-eslint` supports TypeScript 7.
- Specification: Section 3.2 points here.

## ApiError forbids unexpected fields

- Date: 2026-12-21
- Deviation: the specification's sample for `ApiError` had no `extra="forbid"`, although Section 8
  requires it on every model.
- Decision: keep `extra="forbid"`.
- Specification: sample in Section 8.17 corrected.

## Cached runs return RunStatus

- Date: 2026-12-21
- Conflict: Section 10.3 returns `concept_id` and `status: completed` for a repeated request, but
  `RunCreated` has no `concept_id` and only allows `queued`.
- Decision: a cached request returns HTTP 200 with `RunStatus`, status `completed` and the
  `concept_id`. A new run still returns HTTP 202 with `RunCreated`.
- A cache hit creates no run, so it does not use up the new-run limits. The per-IP limit on POST
  requests still applies.
- A run counts as cached only while its package is the one the concept serves. The package endpoint
  knows a concept and a depth, not a run, so without this rule a repeated request could get a newer
  package made for other preferences. The cost: two learners who alternate between different
  preferences for one concept cause new runs.
- The package is looked up at the depth the run really created. Requests whose depth was lowered by
  the time budget (Section 8.1) were never cached before.
- Answers to clarifying questions are not part of the key, because Section 10.3 does not list them. A
  repeated request gets the story made with the first learner's answers.
- The cache key is a hash of the normalized concept, depth, time, nearby flag, normalized prompt
  and a `cache_version`. Raise `CACHE_VERSION` when equal requests should stop sharing a package,
  for example when the prompt sanitizer arrives.
- Specification: Section 10.3 updated.

## Per-run limits are deferred to Phase 3

- Date: 2026-12-21
- Conflict: Phase 2 asks for tests of every row in Section 12.1, but five rows are counted by the
  orchestrator, which is Phase 3.
- Decision: the Phase 2 rate-limit criterion is **partial**. The deferred rows and their owners:

| Limit | Phase 3 owner |
|---|---|
| Storyteller output tokens per run | Budget ledger (`RunState.budget`), checked in the storyteller node |
| Reviewer calls per run | Budget ledger (`RunState.budget`), checked in the reviewer node |
| `ask_followup` calls per run | Storyteller node (`RunState.followups_used`) |
| Web searches per run | Reviewer node (`RunState.searches_used`) |
| Simulation attempts per widget | Simulation nodes (`SimArtifact.attempts`) |

## Rate limits use sliding-window logs

- Date: 2026-12-21
- Problem: Section 12.2 asked for token buckets. A bucket of 5 that refills at 5 per hour lets
  almost 10 runs through in one hour, so it does not keep the limits in Section 12.1.
- Decision: Redis stores the time of every accepted request, and a request is accepted only if the
  window that ends now has room. No period of the window's length can hold more than the limit.
- Scope: every windowed limit, not only the hourly ones. The daily and per-minute limits had the
  same flaw, and a new run is checked against hourly and daily limits in one atomic step.
- Evidence: the tests send real requests for several short windows and check that no window holds
  more than the limit. They do not depend on how the state is stored, and they fail against the
  token buckets of commit `901315a`.
- Refused requests are not recorded, so retrying does not extend the wait.
- Specification: Section 12.2 updated.

## Learners can declare that they are under 13

- Date: 2026-12-21
- Conflict: Section 13.1 stores and checks an age flag, but the learner endpoint took no input and
  the table had no column.
- Decision: `LearnerCreate` has an optional `under_13` boolean, stored on `learners`. When it is
  true, creating a run is refused with code `invalid_request` and a fixed message.
- Limit: this is self-declared. It is not age verification and not a parental consent process.
- Specification: Sections 8.2, 10, 11 and 13.1 updated. Contracts version 1.1.0.

## Database keys and JSON columns

- Date: 2026-12-21
- Conflict: Section 11 asked for UUID keys everywhere and JSON only for raw model outputs, but its
  own table listed text keys and other JSON columns.
- Decision:
  - UUID primary keys everywhere except `glossary_terms.term_id` and `glossary_senses.sense_id`,
    which are text.
  - JSON only for write-once snapshots: `request_json`, `payload_json`, `provenance_json`,
    `spec_json`, `report_json`, `package_json` and raw model outputs. Queried fields use typed
    columns.
- What that changes in the table:
  - `reviews.provenance_json` stays, as a write-once snapshot. It was dropped at first because
    reviewer results also carry their provenance in `payload_json`; migration `0002` restores it so
    that a review's model and prompt can be audited without its payload.
  - Write-once is enforced for `reviews.provenance_json`, not a convention: migration `0003` adds a
    trigger that rejects every `UPDATE` of the column. Other columns of the row stay editable. The
    other snapshot columns have no trigger yet, so for them write-once is still a convention.
  - `segments.visual_spec` and `segments.animation_spec` become typed columns.
  - Lists of strings are text arrays.
  - `packages.duration_s` and `runs.updated_at` are added, because `ConceptSummary` and `RunStatus`
    return them.
- Specification: Section 11 updated.

## API behaviour the specification leaves open

- Date: 2026-12-21
- A missing or invalid learner token returns HTTP 401 with code `unauthorized`. The code was added
  to `ApiError` for this (contracts version 1.2.0). The under-13 refusal is HTTP 403 with code
  `invalid_request`.
- A run that belongs to another learner returns 404.
- Answers are accepted only for questions that were asked, with one of the offered options, because
  their values later reach a model prompt.
- Graph edges are read from the concept outwards: `requires` edges are prerequisites, all other
  edges are follow-ups.
- `GET /v1/terms/{term_id}` takes an optional `sense_id`, and returns 409 when the term has several
  senses and none was named.
- Simulations return 404. Progress returns 404 while `PROGRESS_ENABLED` is false.
- `RL_ANSWERS_PER_HOUR` (default 10) is added to Section 17.

## Phase 3 generates one depth

- Date: 2026-12-21
- Conflict: Section 7.3 says one run generates all three depths, but the request names one depth and
  `RunState` holds one story.
- Decision: the orchestrator generates only the requested depth. Generating several depths, with
  `RunState` keyed by depth, is deferred to Phase 9. Phase 3 claims no multi-depth behaviour.
- The acceptance criterion "a package for depth 1" stands as written.

## The depth superset check is a standalone validator

- Date: 2026-12-21
- Conflict: Section 9.2 compares the depths of one concept, but a Phase 3 run has only one depth.
- Decision: the check is a separate validator with its own tests. No Phase 3 run uses it. It is
  first exercised in Phase 9.

## Internal orchestrator types stay out of the contracts

- Date: 2026-12-21
- Problem: Section 7.1 uses `SegmentStatus`, `BudgetLedger`, `RunError` and `ProvenanceLog` without
  defining them.
- Decision: they are defined in `apps/orchestrator`, not in `packages/contracts`, and must not leak
  out of it.
- If one of them is ever sent to the API or stored in a table, it moves into the contracts through
  the full procedure: version bump, regenerated JSON Schema snapshot and TypeScript types,
  round-trip test, and an entry here.

## The glossary is seeded for the fixture concept

- Date: 2026-12-21
- Conflict: Section 8.6 accepts a term that is in the glossary or in the term queue, but nothing in
  Phase 3 creates glossary entries.
- Decision: the glossary is seeded for the fixture concept. A term that is not in the glossary fails
  validation, and a test covers it. Creating glossary entries is deferred to Phase 6.

## Why a segment review failed is a separate field

- Date: 2026-12-21
- Conflict: Section 5.6 marks a segment `reviewer_error`, but Section 7.1 allows only `passed`,
  `revise` and `human_review`.
- Decision: segment status stays exactly as in Section 7.1. A separate internal field,
  `review_failure_reason`, is `content_failed` or `reviewer_error`. It is not in the contracts.
- This supersedes the use of `reviewer_error` as a status in Section 5.6.

## A reviewer failure covers the call that failed

- Date: 2026-12-21
- Problem: the specification does not say which segments are affected when a review call stays
  invalid after the repair call of Section 9.1.
- Decision: the scope is the call.
  - The main review call (R2 as a whole) is invalid twice: every segment in that call gets
    `reviewer_error`.
  - One segment's comparator check is invalid twice: only that segment gets `reviewer_error`.
- Both cases are tested separately.

## New runs no longer stay queued

- Date: 2026-12-21
- Problem: in Phase 2 nothing consumed the queue, so every new run stayed `queued`.
- Decision: that ends here. `POST /v1/runs` and submitted answers put a job in the Redis queue, and
  the `worker-cpu` service runs the orchestrator as its Celery consumer. There is no `worker-gpu`.
- A job only says "continue this run". Postgres holds the state and a lock per run, so a job that is
  lost, repeated or late does no harm. Every 30 seconds the worker looks for runs that were answered,
  ran out of time to answer, or have not moved for 5 minutes.
- LangGraph creates and migrates its own checkpoint tables when the worker starts. They are not part
  of the Alembic migrations.
- All model clients replay fixtures by default, so only the concept "pendulum" can succeed. Any
  other concept fails with the reason `not_configured`.

## Orchestrator behaviour the specification leaves open

- Date: 2026-12-21
- Reviews:
  - R1 stays invalid after its repair call: the rule for R2 applies, so only the equation segments in
    that call get `reviewer_error`.
  - Section 7.3 draws no way back from the claims check, but Section 14.4 counts it as an attempt. A
    contradicted claim therefore sends the simulation back to the maker while attempts are left. A
    claim that stays unclear marks the simulation `human_review`.
  - A review of a patch still receives the unchanged segments as context (Section 8.8). Complaints
    about them are ignored.
  - `fact_sensitive` is always false. Nothing says who decides it, and the search tool itself belongs
    to Phase 5. The limit of 3 searches is enforced and tested already.
- Storyteller:
  - A concept-level `ask_followup` gets its default sense and is recorded. The run does not pause.
  - The exact prompt text is kept in the run's checkpoint only.
  - Both are listed under "Known gaps after Phase 3".
- Audio: a duration outside the time budget has no route in Section 7.3. See "Audio that misses the
  time budget is reported".
- Stored results:
  - Segment rows are written with the package, once their status is final. `revise` and the internal
    failure reason never reach a table.
  - A term without a verified definition does not change the status of the run, because Section 7.5
    only names segments and simulations. See "The package names its missing terms".
  - Until a simulation is verified, its artifact in the run state has the status `human_review`.
- Cost: see "The cost cap uses unmeasured numbers".
- Term length: Section 8.10 allows 60 to 90 words but also at most 32 seconds, which is 74 words at
  140 words per minute. Both rules are enforced, so the shorter one decides.

## Which depth is still being generated

- Date: 2026-12-21
- Problem: a time budget can lower the depth of a run (Section 8.1), but the package endpoint compared
  the requested depth only. The depth being generated returned 404, and the depth that would never
  come returned 409.
- Decision: the endpoint applies the same rule as the orchestrator. The depth a run really creates
  returns 409 `not_ready` while the run is active. Every other depth without a package returns 404.
- A run is linked to its concept only when the package is assembled. Until then it is matched by the
  concept's name. The domain is not known yet, so another concept with exactly the same name in
  another domain also returns 409 during that time.

## The cost cap uses unmeasured numbers

- Date: 2026-12-21
- **UNMEASURED**: `RUN_COST_CAP_GPU_S` (3600) and the conversion of 50 output tokens to one GPU second
  (`TOKENS_PER_GPU_S`). Both are placeholders. No model or GPU has been measured.
- The cost of a run is the seconds reported by the workers plus its output tokens divided by that
  rate. The orchestrator enforces the cap at every node boundary, whatever the numbers are.
- Owner: Phase 4 replaces both with values measured on real serving.

## The package names its missing terms

- Date: 2026-12-21
- Problem: a term whose definition failed review was left out of the package without a trace.
- Decision: `ConceptPackage.terms` still holds only verified definitions. Each missing term gets an
  entry in the existing field `provenance.verdicts`, with `item` (`term:<term_id>`), `status`
  (`human_review`), `label`, `segment_id` and `reason`. The reason is the reviewer's explanation, or
  a fixed sentence when the definition could not be written or reviewed.
- No contract changed: `verdicts` is already a list of free-form records. `reviewer_summary` was not
  used, because it describes a segment, and the segment itself passed.
- Owner of showing it: the Terms panel in Phase 10.

## Audio that misses the time budget is reported

- Date: 2026-12-21
- Decision: when the measured duration is more than 5 percent off the time budget, the orchestrator
  writes a `run_events` row of the existing type `audio.progress` with `stage`
  `duration_off_target`, `measured_s` and `target_s`. The run still completes, and its status does
  not change.
- Who sees it today: everybody who reads the run's event stream.
- The admin review queue (`GET /v1/admin/review-queue`) is **not built yet**. Phase 11 owns it, and
  has to read these rows, because the queue in Section 16.3 lists `human_review` items only.

## Known gaps after Phase 3

- Date: 2026-12-21
- **Pausing for a concept-level follow-up question.** Section 6.2 pauses the run for the learner, but
  the graph in Section 7.3 has no edge for it. The default sense is used. Owner: **Phase 4**, which
  brings the first storyteller that asks real questions. Section 7.3 needs the edge first.
- **The `prompt_versions` table.** Section 5.1 names it, and Section 11 does not define it. Decision:
  **not built, spec amendment required**. Owner: **Phase 4**, which adds the versioned prompt files,
  once Section 11 defines the table.

## How the models are called

- Date: 2026-12-22
- **Revisions.** Section 17 pins model ids only, but Phase 4 records revisions. `MODEL_*_REVISION`
  pins the current commit of each repository. A server answers only to `<model id>@<revision>`, so the
  recorded revision is the one that answered.
- **Fixtures or models.** `MODEL_CLIENTS` is `fixtures` or `real`. The default stays `fixtures`,
  because no model server exists. Section 17 does not list these five settings yet.
- **Prompt versions.** A version names its files, for example
  `storyteller.user.v1+storyteller.system.v1`, so provenance records both. The job table in
  `apps/orchestrator/calls.py` holds the versions.
- **No `architect.phase_b.v1` file.** Section 20.1 lists it, but Section 5.1 makes phase B fixed
  text. Its template is `storyteller.user.v1`.
- **Glossary and current story.** The storyteller may only use known term ids, and has to patch a draft
  it cannot remember. The glossary of the domain follows the fixed message of Section 8.5, and the
  revision requests include the current story. Both are data blocks.
- **`prompt_text`** is the system rules and the whole user message. The JSON Schema of the answer, and
  the error messages of a repair, are added when the request is sent.
- **Tools and `response_format`.** vLLM applies the format to every token, so a model with a format
  cannot call a tool. A request with tools is sent without the format, and the answer is validated in
  code. Its repair call has the format and no tools.
- **Not tested with a model.** All tests use a local stand-in server. The scripts in `infra/vllm` have
  never been started.
- Still open: a real run, the measured cost values, and the model part of the input guard, for which
  Section 20.1 lists no prompt. See `docs/PLAN.md`.

## Stand-in providers

- Date: 2026-12-22
- **Why.** Hosting is undecided, so the pinned models cannot be served. A hosted OpenAI-compatible
  provider can stand in for each role, so the graph can run with real model output. Every result
  of such a run is labelled stand-in and measures nothing about the pinned models.
- **Switch.** `MODEL_CLIENTS=openai_compatible` turns it on. `fixtures` stays the default.
- **Roles.** story (also the term writer), maker, review and small. Each has `provider`,
  `model_id`, `base_url`, `key_env` and `standin`, set as `STANDIN_<ROLE>__<FIELD>`. `model_id`
  is empty by default, so a real run refuses to start until the owner fills it in.
- **Recorded stand-ins: none yet.** No provider or model id has been chosen. The owner records
  each id and provider here when they are set.
- **Keys.** Only the name of the variable is in settings. The key is read from that variable at
  call time, sent only in the `Authorization` header and never saved, logged or printed.
- **Refusals.** A run refuses to start, naming variables only, when a role has no provider, model,
  URL or key, or when story, maker and review share a family. The family is the leading letters of
  the model name, after any `owner/` prefix: `deepseek-chat` is deepseek, `Qwen/Qwen3-Coder` is
  qwen. The small role may share a family.
- **Rate limits.** On 429 or 503 the client retries up to 6 times. It waits 2 s doubling to 60 s,
  half of it random, or the `Retry-After` value. When the retries run out, or `Retry-After` is
  over 60 s, the run pauses and resumes from its last checkpoint, up to `RATE_LIMIT_MAX_PAUSES`
  times. After that it fails as `model_unavailable`.
- **Call cap.** `MAX_CALLS_PER_RUN` (200) counts HTTP requests, retries included. Past it, the run
  fails as `call_cap_reached`. The count is kept in memory, so a restarted worker starts again
  from zero.
- **Raw answers.** Each response is saved to `evals/runs/<concept>/<role>/<timestamp>.json`
  without headers.
- **Workers.** Speech, alignment, images, sandbox and search have no real build, so a stand-in run
  replays their fixtures and its summary lists them. Mermaid uses the local parser. Chat models
  never fall back to fixtures.
- **Package.** A stand-in run writes its package to the configured database like any run. Its
  `canonical_hash` starts with `standin:`, so the run cache never serves it. Run it only against
  a development database.

## Open owner decisions

None of these is decided. Each one waits for the owner.

- **Stand-in keys: pending.** No provider is chosen and no key is set.
  `python -m orchestrator.run_real` lists the missing variables and exits with code 2.
- **Hosting:** undecided. It blocks serving the pinned models (track A).
- **Mistral Large licence:** undecided. It blocks a commercial launch with the pinned review
  model.
- **Phase order:** the reordering in `docs/PLAN.md` is a proposal only. Section 21 stays the order.
- **Contract request from track E:** add `label: str` to `GlossaryMatch`, as Section 6.1 lists it.
  See `docs/decisions/e-terms.md`.
- **Contract request from track F:** add an optional `VisualSpec.fallback_mermaid` (Section 8.6),
  without which the image-to-diagram fallback of Section 13.3 never fires. See
  `docs/decisions/f-visuals.md`.
- **Track D colour contrast:** three checks are below 4.5. White on `--color-primary` is 2.26,
  `--color-text-muted` is 4.00 on the surface and 3.79 on the background, and `--color-danger` on
  13 px errors is 3.96. The tokens stay as Section 16.2 gives them. See
  `docs/decisions/d-frontend.md`.

## Parallel tracks on the integration branch

- Date: 2026-12-22
- **Integration branch.** `integration` starts from `phase-4`, so it contains the Phase 4 scaffolding
  (prompt files, model client, serving scripts), which is not merged to `main`. Merging to `main` is
  the owner's decision.
- **Owner decision: parallel tracks.** Tracks B (sandbox), C (audio and sync), D (frontend), E (terms)
  and F (visuals) may proceed with fixtures only, before Phase 4 meets its criteria.
- **Owner decision: Phase 7 split.** The deterministic sandbox parts are built now. The Simulation Maker
  and R4 with real models come later.
- **Out of scope:** track A (real model serving) and track G (the reviewer loop with real models).
  Hosting and the Mistral Large license are undecided.
- **Phase order.** The order in Section 21 stays. The reordering proposed in `docs/PLAN.md` is not
  approved.
- **Contracts.** No track edits `packages/contracts`. A track that needs a contract change writes the
  request to `docs/decisions/<track>.md` and stops that part.
- **Test isolation.** Each track runs its tests with its own `TEST_SLOT`, which gives it its own
  database `test_*_<slot>`, Redis database `15 - slot` and bucket `test-<slot>`: B 5, E 6, F 7, C 8,
  D 9. A track runs pytest in one process, because the slot replaces the per-process number.
- Each track records its own decisions in `docs/decisions/<track>.md`. They are linked here when the
  track merges.

Merged track decisions:

- Track B, deterministic sandbox: [docs/decisions/b-sandbox.md](decisions/b-sandbox.md)
- Track E, terms: [docs/decisions/e-terms.md](decisions/e-terms.md)
- Track F, visuals: [docs/decisions/f-visuals.md](decisions/f-visuals.md)
- Track C, audio and sync: [docs/decisions/c-audio.md](decisions/c-audio.md)
- Track D, frontend foundation: [docs/decisions/d-frontend.md](decisions/d-frontend.md)

## How tests are counted

- Date: 2026-12-21
- Problem: a first Phase 2 report listed six rate-limit tests under two areas, so its areas added up
  to 277 while the suite had 271 tests.
- Decision: a test file belongs to exactly one area, and a test counts once, for its file. The six
  rate-limit rows that need runs are in `test_runs.py`, so they count as API tests.
- Python tests at the end of Phase 3:

| Area | Files | Tests |
|---|---|---|
| Contracts | `test_contracts.py` 175, `test_isolation.py` 17 | 192 |
| Validators and story rules | `test_validators.py` 43, `test_story_rules.py` 25 | 68 |
| API | `test_runs.py` 27, `test_concepts.py` 12, `test_errors.py` 5, `test_cache.py` 4, `test_events.py` 4, `test_learners.py` 2, `test_health.py` 2 | 56 |
| Orchestrator runs | `test_paths.py` 25, `test_review_failures.py` 11, `test_interruptions.py` 9 | 45 |
| Fixtures | `test_fixtures.py` 33 | 33 |
| Input guard | `test_input_guard.py` 24 | 24 |
| Model calls | `test_calls.py` 21 | 21 |
| Per-run limits | `test_limits.py` 12 | 12 |
| Rate limiting | `test_rate_limit.py` 7 | 7 |
| Settings | `test_settings.py` 5 | 5 |
| Migrations | `test_migrations.py` 5 | 5 |
| **Total** | 21 files | **468** |

## Phase 5 reviewer loop and the Phase 10 player

- Date: 2026-12-22
- **Owner decisions.** None of the five open items had a reply, so the `GlossaryMatch.label` and
  `VisualSpec.fallback_mermaid` amendments were not made. Colours stay as Section 16.2 gives them,
  with the three contrast failures listed under "Open owner decisions".
- **Fact checks.** Search goes to `SEARXNG_URL` (JSON format) and is offered only when
  `fact_sensitive` is true, at most 3 times a run. A review that copies 7 or more words in a row
  from a search snippet is invalid. `fact_sensitive` cannot come from the request without a new
  `ConceptRequest` field, which is a contract change, so it stays false. Contract request pending.
- **Player.** Built on the pendulum fixture package (`apps/web/src/player/pendulum.package.json`,
  made by `evals/fixtures/pendulum/make_package.py` and checked against `ConceptPackage`). Known
  limits, each marked `shortcut:` in the code:
  - Depths 2 and 3 are shown but disabled until Phase 9. Still open; it belongs to Phase 9.
  - ~~Mermaid diagrams show their checked source as text; no Mermaid renderer is installed.~~
    Closed: the player draws diagrams with `mermaid` 12.4.1 when `mermaid_ok` is true, and shows
    the source as text with a label when it is false or drawing fails. See "Mermaid in the player".
  - ~~The simulation iframe title names the segment, because `SimPackageRef` has no
    `claims_shown`.~~ Closed by the title rule in "Player reachable and checked in a browser".
  - ~~Linked concepts call `onOpenConcept`; the app has no concept route yet, and the player is
    not yet reachable from the app's screens.~~ Closed: `/concepts/:conceptId` opens the player,
    and a linked concept navigates there.
- **Verification.** `docs/runs/verification_2026-12-22.txt` holds the full outputs. Integration
  tests need Postgres, Redis and MinIO and are pending locally while Docker is not running; CI runs
  them.

## Mermaid in the player

- Date: 2026-12-22
- **Version.** `mermaid` 12.4.1, pinned exactly in `apps/web/package.json`, published on the npm
  registry on 2026-12-01. Rule: a new dependency is pinned to a version published at least 14 days
  before it is added. 13.0.0 (published 2026-12-16) was too new.
- **Server and browser differ.** The Mermaid worker that sets `mermaid_ok` uses 13.0.0. A diagram
  valid in 13 and not in 12 is shown as its source, never as a blank area. Align the two versions
  once 13.0.0 is older than 14 days (from 2026-12-30).
- **Rendering.** Only a visual with `mermaid_ok: true` is drawn, with `securityLevel: "strict"`.
  Mermaid loads on first use, in its own chunks.

## Player reachable and checked in a browser

- Date: 2026-12-22
- **Concept route.** `/concepts/:conceptId` loads `GET /v1/concepts/{id}` (for the domain) and
  `GET /v1/concepts/{id}/packages/1`. Both are checked with Zod schemas added to
  `apps/web/src/api/schemas.ts`, compared with the contract snapshots in `contract.test.ts`; none
  existed before. A package that fails validation shows the generic error and reports only schema
  name and paths. Answers the API gave on purpose (not found, not ready, refused) are not retried.
- **Mock API.** `apps/web/mock/` serves the pendulum package for `pendulum`, 404 for any other
  concept, the golden pendulum widget with the Section 14.5 headers, the fixture images and a
  silent WAV as long as the story (with byte ranges, so seeking works). Only the dev server uses
  it, when started with `MOCK_API=1`, and tests import it directly. Nothing under `src` imports it;
  the production build contains no trace of its marker string.
- **Fixture widget.** The player fixture package now points to the golden pendulum widget
  (`evals/fixtures/sims/maker.pendulum.json`), because the pendulum `maker.json` widget does not
  answer the host messages of Section 14.2.
- **Iframe title rule.** The title is "Simulation: " followed by the segment narration's first
  sentence, because the package carries no `claims_shown`. If `SimPackageRef` gains claims, the
  title should use the first claim, as Section 14.5 says.
- **Reduced motion.** The simulation is seeked to `static_frame_t` and paused, and does not follow
  the audio.
- **Mobile bar.** On narrow screens the player bar is placed last in the column, so sticky keeps it
  at the bottom of the screen while the page scrolls.
- **Pinned versions.** `mermaid` 12.4.1 (published 2026-12-01) and `@types/node` 24.19.4
  (2026-11-25) meet the 14-day rule. `@playwright/test` 1.66.1 (2026-12-17) does not; it was chosen
  because the repository already pins Python Playwright 1.66.1 and its browser build is installed,
  so nothing had to be downloaded. Revisit on 2026-12-31.
- **What ran where.** Browser checks ran against the mock API in Chromium (headless shell 1260),
  one worker. A run against the real stack is pending: it needs Docker and the owner decisions.
