Track decisions. Binding for this track only. Linked from docs/DECISIONS.md when the track merges.

# Track D: frontend foundation

Scope: tokens and components (Section 16.2, 16.4), Screens 1 to 3 (Section 16.3), the SSE
client with polling fallback, Zod validation of API responses, and the accessibility rules
of Section 16.7 for those screens. Screens 4 to 6 are out of scope.

## No reference screenshot in the repo

- Section 16 asks to sample the colours of the reference screenshot. No screenshot is in the
  repository, so nothing was sampled or compared.
- The tokens in `apps/web/src/styles/tokens.css` are the Section 16.2 values unchanged
  (Prettier writes the hex digits in lower case; the values are the same).
- Tokens used: `--color-primary` (buttons, badges, selected pill border, done steps),
  `--color-primary-strong` (button hover, focus ring, spinner, stat icon), `--color-primary-soft`
  (selected pill, stat circle, spinner track), `--color-primary-offset` (button offset shadow),
  `--color-bg` and `--color-dot` (page and dot grid), `--color-surface`, `--color-text`,
  `--color-text-muted` (counter, timeout note, pending steps, stat label), `--color-border`,
  `--color-danger` (field errors, failed step, error toast), `--color-warning` (warning step),
  both radii, `--shadow-card`, the font family, the three weights, the three sizes and all
  six spaces.
- Pending: the owner's visual review against the reference theme (Phase 10 acceptance).

## Contrast of the Section 16.2 tokens (owner decision)

Measured with the WCAG 2 formula (AA needs 4.5 for normal text):

| Pair | Ratio | AA normal text |
|---|---|---|
| `--color-text` on surface, bg, primary-soft, primary-offset | 11.9 to 14.8 | pass |
| white label on `--color-primary` (Section 16.4 primary button) | 2.26 | fail |
| `--color-text-muted` on surface | 4.00 | fail |
| `--color-text-muted` on bg | 3.79 | fail |
| `--color-danger` on surface (13 px field errors, Section 16.5) | 3.96 | fail |

The tokens were kept exactly as written because the task asks for Section 16.2 as is and a
colour change is a visual decision. Options for the owner: a darker label colour on the
primary button (`--color-text` gives 6.56), or darker values for `--color-primary`,
`--color-text-muted` and `--color-danger`. Until then the contrast criterion of Section 16.7
is marked fail for those pairs.

## Choices made in this track

- Zod schemas are hand-written (`apps/web/src/api/schemas.ts`), as Section 20.3 allows when no
  generator exists. A compile-time check proves each schema yields exactly the generated type,
  and `contract.test.ts` compares property names, required properties, closed objects and enum
  values with the JSON Schema snapshots.
- Section 16.8 asks for a client generated from the OpenAPI document. No OpenAPI export is in
  the repository yet, so the client is a small hand-written module over the generated types.
- A parse failure shows a generic message and logs the schema name and the failing paths to the
  console, never the body. There is no report endpoint yet (shortcut noted in the code).
- The learner token: a 401 from any call issues one with `POST /v1/learners` and retries once.
  The token lives only in the HTTP-only cookie the API sets; the app never stores it.
- SSE uses the browser `EventSource`, which sends `Last-Event-ID` itself when it reconnects.
  After three errors in a row, or when the stream closes, the app polls `GET /v1/runs/{id}`
  every 3 seconds. Replayed events are ignored by sequence number.
- Stepper rows come from the orchestrator phases (`apps/orchestrator/state.py`). Terms,
  simulations and visuals run in parallel, so a row counts as done once a later row is reached.
- The answer timeout note uses 30 minutes from the `architect.questions` event (or from the
  run's `updated_at` when only polling). This equals the API default `answer_timeout_min`.
- Answers: "Use defaults" sends every default with source `default`; "Continue" sends the
  learner's choices with source `student` and untouched questions with source `default`.
- "Listen now" points at `/concepts/{id}?depth=d`; the player route arrives with Screen 4.
- The custom duration is entered in minutes (0.5 to 15) and sent as `time_s` 30 to 900.
- Libraries added (Section 3.2): `@tanstack/react-query`, `zod`, `zustand`, and
  `@testing-library/user-event` for keyboard tests. No component library.
- Not built: the "Recently created" list and catalog search under Screen 1 (they belong with
  Screen 5), and the desktop two-column layout, which only matters once there are secondary
  panels (Screen 4).

## Pending

- Section 18.5 Playwright end-to-end tests: need the real API (Docker not running). Phase 10.
- Owner's visual review against the reference screenshot. Phase 10.
- Lighthouse accessibility score on the player screen: the player is Screen 4. Phase 10.

## Contract requests

None.
