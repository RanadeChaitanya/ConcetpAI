# Plan for phases 4 to 11

Phases 0 to 3 are merged into `main`, with the gaps recorded in `docs/DECISIONS.md` ("Known gaps after
Phase 3"). The Phase 4 work below is on the branch `phase-4` and is not merged. This plan follows the
build specification. Section numbers refer to it, and "Decision:" names an entry in
`docs/DECISIONS.md`.

The phase order is the one in Section 21, and each phase starts only when the previous one meets its
acceptance criteria (Section 0). "Pending" means that the item needs a real model or a GPU, or waits for
an earlier phase.

"Without a GPU" means that the work can be built and tested on an ordinary computer and in CI. The
rest needs running model servers or GPU workers.

| Phase | Without a GPU | Needs model servers or GPUs | Done when (Section 21) |
|---|---|---|---|
| 4 Real model serving | Prompt files, model client, serving scripts, switch between fixtures and models | A real run, saved real answers, measured cost values | Every role gives a valid answer with at most one repair, and provenance names model ids and revisions |
| 5 Reviewer and revision | SearXNG client, evidence checks, the 20 seeded errors | Detection rate on the seeded errors | Revisions converge or reach human review within the attempt limit, and the detection rate meets Section 18.4 or the gap is recorded |
| 6 Terms | Creating glossary entries for mechanics, lookup, terms API checks | Written definitions, term audio | Every term of the test concepts has a passing entry with audio of at most 35 s, and the terms list returns the right first-appearance segment |
| 7 Simulations | Static scan, browser sandbox, invariants, reference cases, serving with CSP, iframe bridge, three golden simulations | First-pass rate of the maker, the claims review (R4) | Golden tests pass, every forbidden pattern is rejected, first-pass rate and attempts meet Section 18.4 or the shortfall is recorded, and the bridge handles `seek`, `setParam`, `reset`, `getTrace` |
| 8 Audio and sync | Concatenation, loudness, boundary checks, the player | Speech and alignment on real narration | Duration within 5 percent, word sync meets Section 18.4 on the hand-marked sample, scrubbing keeps visuals and simulations in step |
| 9 Visuals and assembly | Mermaid validation, three depths with the superset check, ETag | Images, the image safety check | Packages of all three depths validate, and provenance names every model and prompt version |
| 10 Frontend | Screens, components, SSE client, Zod validation, accessibility, against fixture packages | The end-to-end tests that change depth or follow real audio need the outputs of Phases 8 and 9 | End-to-end tests of Section 18.5 pass on desktop and mobile, the visual comparison is reviewed by a person, accessibility score of at least 90 |
| 11 Hardening | Metrics, traces, admin review queue, security review, load test with fixtures, runbooks | Load test on real serving, exercising the runbooks | Load test meets Section 18.6, runbooks exercised once, feature flags at their documented defaults |

## Rules from earlier decisions that later phases must keep

- **One depth per run until Phase 9.** The orchestrator generates only the requested depth. Phase 9
  generates several depths, with `RunState` keyed by depth. (Decision: "Phase 3 generates one depth".)
- **Superset check.** It is a standalone validator, first used in Phase 9. (Decision: "The depth
  superset check is a standalone validator".)
- **Which depth is still generating.** The package endpoint returns 409 `not_ready` for the depth a
  run really creates, and 404 for every other depth without a package. Phase 9 keeps this rule when a
  run creates several depths. (Decision: "Which depth is still being generated".)
- **Internal orchestrator types.** `SegmentStatus`, `BudgetLedger`, `RunError` and `ProvenanceLog`
  stay in `apps/orchestrator`. One that reaches the API or a table moves into the contracts through
  the full procedure. (Decision: "Internal orchestrator types stay out of the contracts".)
- **Glossary.** It is seeded for the fixture concept only. A term outside the glossary fails
  validation. Creating entries belongs to Phase 6. (Decision: "The glossary is seeded for the fixture
  concept".)
- **Reviewer failures.** Segment status stays `passed`, `revise` or `human_review`. Why a review failed
  is the internal field `review_failure_reason` (`content_failed` or `reviewer_error`). A failed R1 or
  R2 call affects the segments in that call, and a failed comparator check only its segment. Phase 5
  keeps both rules. (Decisions: "Why a segment review failed is a separate field", "A reviewer failure
  covers the call that failed", "Orchestrator behaviour the specification leaves open".)
- **Cost cap.** `RUN_COST_CAP_GPU_S` (3600) and `TOKENS_PER_GPU_S` (50) are **UNMEASURED**
  placeholders. The cap is enforced anyway. Phase 4 replaces both with measured values. (Decision:
  "The cost cap uses unmeasured numbers".)
- **Missing terms.** A term without a verified definition is listed in `provenance.verdicts` of the
  package. Phase 10 shows it in the Terms panel. (Decision: "The package names its missing terms".)
- **Audio length.** Audio more than 5 percent off the budget writes an `audio.progress` event with stage
  `duration_off_target`. Phase 11 makes the admin review queue read these events. (Decision: "Audio
  that misses the time budget is reported".)
- **`fact_sensitive`** is always false until Phase 5, which needs the owner to say who decides it.
  (Decision: "Orchestrator behaviour the specification leaves open".)

## Phase 4 in steps

Steps 1 to 4 are on `phase-4`. Its 494 tests pass locally and in CI, and no test calls a model.

1. Prompt files in `prompts/`, loaded by version. *Built.*
2. Model client: JSON Schema output, tools, timeouts, token counts, pinned revisions. *Built, tested
   against a local stand-in server only.*
3. Serving scripts for the four models and a pinned vLLM image. *Written, never started.*
4. `MODEL_CLIENTS` chooses between fixtures and models. *Built. The default is `fixtures`.*
5. Run the architect and the storyteller on "pendulum" and save the answers as fixtures. **Pending:
   needs model servers.**
6. Replace the **UNMEASURED** values `RUN_COST_CAP_GPU_S` and `TOKENS_PER_GPU_S` with measured ones.
   **Pending: needs step 5.**
7. The small-model part of the input guard (Section 13.1). **Pending: needs a prompt file, which
   Section 20.1 does not list (owner decision 3).**
8. Pausing the run for a concept-level `ask_followup` (Section 6.2). **Pending: Section 7.3 has no edge
   for it (owner decision 3).** Until then the default sense is used and recorded. (Decision: "Known
   gaps after Phase 3".)
9. The `prompt_versions` table (Section 5.1). **Pending: not built, Section 11 must define it first
   (owner decision 3).** (Decision: "Known gaps after Phase 3".)

## Phase 7 pending list

Every task of Phase 7 is pending, because Phase 4 has not met its criteria.

1. Static scan in a Node worker with acorn (Section 14.1), one test per forbidden pattern.
2. Playwright runner, trace collection, invariant and reference-case evaluators (Sections 14.2 to 14.4).
3. Maker prompts and the attempt loop with `SimFailure` feedback. The loop exists with fixtures since
   Phase 3, the prompts are on `phase-4`, and running them needs the maker server.
4. The claims job R4 on a real model.
5. Serving with the CSP headers of Section 14.5, and the iframe bridge.
6. Three hand-built mechanics simulations as golden tests for the sandbox.

## Owner decisions required

1. **Where the models run.** The pinned weights take about 865 GB (story), 960 GB (maker), 245 GB
   (review) and 48 GB (small), according to the Hugging Face listings, plus memory for running
   requests. Phase 4 cannot meet its criteria without them.
2. **The license of the review model.** `Mistral-Large-Instruct-2411` is published under the Mistral
   Research License, which allows non-commercial use only. **A commercial launch is blocked until this
   is resolved**: with a license from Mistral, or with another review model from a family other than
   DeepSeek and Qwen (Section 2.1), which needs a new bake-off record (Section 22, rule 3). The other
   three are MIT or Apache 2.0.
3. **Specification gaps**
   - An edge in Section 7.3 for a run that pauses for a concept-level question of the storyteller
     (Phase 4).
   - A definition of the `prompt_versions` table in Section 11 (Phase 4, spec amendment required).
   - A prompt file for the small-model input guard (Phase 4).
   - Who decides that a concept is `fact_sensitive` (Phase 5).
   - Which phase builds the output guard of Section 13.3 and the signed file links.
4. **Work without a GPU before Phase 4 passes.** Section 0 starts a phase only when the previous one
   meets its criteria, so everything after Phase 4 waits. If the owner allows the "without a GPU"
   column to go first, one possible order is: the Phase 7 sandbox and golden simulations, then the
   Phase 10 screens on fixture packages, then the Phase 5 search client and seeded errors, then
   Phase 6 glossary entries, then Phase 9 Mermaid validation and depths, then the Phase 11 review queue
   and metrics. This is a proposal only. No decision allows it yet.
5. **Splitting phases into a GPU part and a model part.** The table above shows which tasks need models,
   but no decision allows finishing part of a phase. Until one does, each phase is done only when all of
   its acceptance criteria pass.
