# Parallel tracks report

Tracks B, E, F, C and D ran in parallel on fixtures only, each in its own worktree and branch from
`integration`. Each track was merged into `integration` locally with a merge commit, in the order
B, E, F, C, D. Each merge waited for green CI before the next. Track A (real model serving) and
track G (reviewer loop with real models) were not started.

## Integration

Base: `integration` was created from `origin/phase-4` at `53736b1`; `phase-3` is its ancestor. The
first integration commit is `49f3cfd`. PR #4 (plan reconcile) is still a draft and is not in
`integration`.

| Order | Merge commit | Track | Integration CI | Decisions link commit |
|---|---|---|---|---|
| 1 | `9d22e85` | B, deterministic sandbox | fail, then pass on `804a1d2` | `8af902a` |
| 2 | `58fa4e9` | E, terms | pass | `28d7cad` |
| 3 | `9748352` | F, visuals | pass | `e286da0` |
| 4 | `873d415` | C, audio and sync | pass | `fbb7ee8` |
| 5 | `92176e4` | D, frontend foundation | pass | `91b8ccf` |

The first CI run after track B failed in `tests/integration/test_paths.py`. The test expected
the run's steps in one fixed order, but the write and review steps of different terms run in
parallel and can interleave. Track B touched none of that code, and its own PR had hit the same
failure once. Commit `804a1d2` changed only the test: it now checks that the stages run in order.
CI passed on it, so the merge was kept and not reverted.

Merging track C conflicted in `.github/workflows/ci.yml`. The conflict was resolved by keeping
both steps: track F's Mermaid parser install and track C's ffmpeg install.

Local checks after each merge: Ruff check, Ruff format, mypy strict on `apps` and
`packages/contracts`, and pytest on `tests/unit`, `tests/contracts` and `tests/sandbox`.
After track D they also included tsc, vitest, eslint and the web build. Docker is not running
on this machine, so the integration tests ran only in CI.

## Tracks

| Track | Branch | Commits | Ruff | mypy | Tests | Criteria pass / fail / pending | PR | CI |
|---|---|---|---|---|---|---|---|---|
| B, sandbox | `track/b-sandbox` | 9 | pass | pass | 455 local, 609 in CI, 25 vitest | all built criteria pass / 0 / 6 | [#9](https://github.com/RanadeChaitanya/ConcetpAI/pull/9) | pass (one rerun) |
| E, terms | `track/e-terms` | 6 | pass | pass | 373 local, 520 in CI | 15 / 0 / 4 | [#5](https://github.com/RanadeChaitanya/ConcetpAI/pull/5) | pass |
| F, visuals | `track/f-visuals` | 7 | pass | pass | 381 local, 528 in CI | 6 groups pass / 0 / 3 | [#7](https://github.com/RanadeChaitanya/ConcetpAI/pull/7) | pass |
| C, audio | `track/c-audio` | 7 | pass | pass | 369 local, 514 in CI | 16 / 0 / 3 | [#6](https://github.com/RanadeChaitanya/ConcetpAI/pull/6) | pass |
| D, frontend | `track/d-frontend` | 9 | pass | pass | 349 local pytest, 57 vitest | all built criteria pass / 3 / 3 | [#8](https://github.com/RanadeChaitanya/ConcetpAI/pull/8) | pass |

Commit counts include the first commit of each track, which adds its decisions file. Every commit
was checked in a clean export of that commit. The test names behind each criterion are in each
PR body and in `docs/decisions/<track>.md`.

Integration after all five merges: 531 local Python tests and 81 vitest tests pass, and CI on
`92176e4` passes the python, web and images jobs.

Track D's three failures are accessibility contrast checks on colour tokens that Section 16.2 of
the spec sets:

- white text on `--color-primary`: 2.26, below the 4.5 minimum
- `--color-text-muted`: 4.00 on the surface and 3.79 on the background
- `--color-danger` on 13 px field errors: 3.96

The tokens were kept exactly as specified. The options are in `docs/decisions/d-frontend.md`.

## Pending, by owning phase

**Phase 5 and 6, real models**

- Real R3 term review output.
- Writing new glossary entries (lookup never creates them).
- The full mechanics glossary seed.

**Phase 7, worker-sim**

- The 256 MB memory limit: only the V8 heap is capped.
- Operating system level egress isolation.
- Chromium's own sandbox.
- Maker first-pass rate, real R4, and end to end runs with the real Maker.
- Connecting `SandboxClient` to the runner.

**Phase 8, audio**

- Real Kokoro speech and WhisperX alignment.
- The 100 ms word-sync target (18.4).
- Duration on the test set.
- Loudness measured on speech instead of test tones.
- Every term under 35 s of audio.
- Connecting `narrate` and the aligner to the GPU worker.

**Phase 9, visuals**

- Real FLUX output.
- A real NSFW classifier.
- Provenance with every model and prompt version.

**Phase 10, frontend and end to end**

- The colour comparison against a reference screenshot, which is not in the repo.
- The Playwright end-to-end tests (18.5), including the iframe tests in the player.
- Lighthouse on the player screen.
- The scrub check in the player.

## Contract requests

No contract was changed. Two requests wait for the owner:

1. Track E: add `label: str` to `GlossaryMatch`, which Section 6.1 lists in the lookup output.
   See `docs/decisions/e-terms.md`.
2. Track F: add an optional `VisualSpec.fallback_mermaid` (Section 8.6). Without it the Section
   13.3 fallback from an image to a diagram can never fire. A discarded image then leaves its
   segment without a visual. See `docs/decisions/f-visuals.md`.

## Skipped

- **Integration tests locally:** Docker is not running. They ran in CI on every track PR and
  every integration push.
- **Tracks A and G:** out of scope by the owner's decision.
- **Track D:** Screens 4 to 6, the recently created list, catalog search and the desktop
  two-column layout belong with Screens 4 and 5. There is no OpenAPI export yet, so the client
  is written by hand over the generated types.
- **Track B:** the generator script for the golden simulations is not committed. Later edits go
  straight into the JSON files.

## Confirmations

- No branch was deleted.
- No pull request was merged on GitHub, and none was marked ready. GitHub shows PRs #5 to #9 as
  merged only because their commits reached `integration` through the local merges. PR #4 is
  still an open draft.
- No file in `packages/contracts`, no Phase 2 table and no migration changed.
- `main` was not touched. Merging `integration` into `main` is the owner's decision.
