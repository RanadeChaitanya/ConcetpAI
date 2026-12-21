# Plan for phases 4 to 11

Phases 0 to 3 are merged. This plan follows the build specification. Section numbers refer to it.

"Without a GPU" means that the work can be built and tested on an ordinary computer and in CI. The
rest needs running model servers.

| Phase | Without a GPU | Needs model servers | Done when |
|---|---|---|---|
| 4 Real model serving | Prompt files, model client, serving scripts, switch between fixtures and models | A real run, saved real answers, measured cost values | Every role gives a valid answer with at most one repair, and provenance names the revision |
| 5 Reviewer and revision | SearXNG client, evidence checks, the 20 seeded errors | Detection rate on the seeded errors | Revisions converge or reach human review, and the rate is recorded |
| 6 Terms | Glossary seed for mechanics, lookup, creating entries, terms API checks | Written definitions, term audio | Every term of the test concepts has a verified definition of at most 35 s |
| 7 Simulations | Static scan, browser sandbox, invariants, reference cases, serving with CSP, three golden simulations | First-pass rate of the maker, the claims review | Golden tests pass, every forbidden pattern is rejected, and the rate is recorded |
| 8 Audio and sync | Concatenation, loudness, boundary checks, the player | Speech and alignment on real narration | Duration within 5 percent, words within 100 ms on 90 percent of the sample |
| 9 Visuals and assembly | Mermaid validation, three depths with the superset check, ETag | Images, the image safety check | Packages of all depths validate |
| 10 Frontend | Everything, against the fixture packages | Nothing | End-to-end tests pass on desktop and mobile, accessibility score of at least 90 |
| 11 Hardening | Metrics, traces, admin review queue, security review, load test with fixtures | Load test on real serving, exercised runbooks | Load test thresholds hold |

## Phase 4 in steps

1. Prompt files in `prompts/`, loaded by version. *Built.*
2. Model client: JSON Schema output, tools, timeouts, token counts, pinned revisions. *Built, tested
   against a local stand-in server only.*
3. Serving scripts for the four models and a pinned vLLM image. *Written, never started.*
4. `MODEL_CLIENTS` chooses between fixtures and models. *Built. The default is `fixtures`.*
5. Run the architect and the storyteller on "pendulum" and save the answers as fixtures. **Blocked:
   needs model servers.**
6. Replace the two unmeasured cost values with measured ones. **Blocked by step 5.**
7. The small-model part of the input guard (Section 13.1). **Not started: Section 20.1 lists no prompt
   file for it.**

## Order

The specification starts a phase only when the previous one meets its criteria. Phase 4 cannot meet
them without model servers, so everything after it waits, unless the owner allows the work in the
"without a GPU" column to go first. In that case the order would be:

1. Phase 7 sandbox and golden simulations. It is the largest unknown, and it protects learners from
   generated code.
2. Phase 10 frontend on the fixture packages. It makes the product visible.
3. Phase 5 search client and seeded errors, then Phase 6 glossary.
4. Phase 9 Mermaid validation and the three depths, then the Phase 11 review queue and metrics.

## Decisions the owner has to make

1. **Where the models run.** The pinned weights take about 865 GB (story), 960 GB (maker), 245 GB
   (review) and 48 GB (small), plus memory for running requests.
2. **The license of the review model.** `Mistral-Large-Instruct-2411` is published under the Mistral
   Research License, which allows non-commercial use only. A commercial launch needs a license from
   Mistral or another review model from a family other than DeepSeek and Qwen. The other three are
   MIT or Apache 2.0.
3. **Specification gaps**
   - An edge in Section 7.3 for a run that pauses for a concept-level question of the storyteller.
   - A definition of the `prompt_versions` table in Section 11.
   - Who decides that a concept is `fact_sensitive` (needed in Phase 5).
   - A prompt file for the input guard (Phase 4, step 7).
   - Which phase builds the output guard of Section 13.3 and the signed file links.
