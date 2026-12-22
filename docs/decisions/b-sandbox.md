Track decisions. Binding for this track only. Linked from docs/DECISIONS.md when the track merges.

## Static scan

- Date: 2026-12-22
- `apps/sandbox/static_scan.js` parses the HTML with parse5 and each script and inline `on*`
  handler with acorn. `apps/sandbox/verify.py` runs it with Node and returns the first finding as
  `SimFailure(stage="static_scan", line=...)`.
- Stricter than Section 14.1, because each rule is cheap and closes a known way around it:
  - A CDN address must use `https` and name an exact version (`x.y.z`), as Section 5.4 asks.
  - Every `import` is rejected, static or dynamic.
  - `document.createElement("script")` is rejected as script injection.
  - Any `.constructor` member access is rejected, because `[].constructor.constructor` is `Function`.
  - Forbidden names are rejected wherever they appear, also as object keys or `window["fetch"]`.
- An inline handler may use the functions the widget's scripts declare at top level, and `event`.
- A computed name such as `window[a + b]` is not caught. The CSP of Section 14.5 and the blocked
  network of the runner are the next layers.
- The size limit is 60,000 bytes of UTF-8, the same number as the contract's `max_length`.
- The Node dependencies live in `apps/sandbox/package.json` with their own lock file, outside the
  pnpm workspace, so the web image and the workspace lock do not change. CI installs them with
  `pnpm install --ignore-workspace --frozen-lockfile --dir apps/sandbox`.

## Playwright runner

- Date: 2026-12-22
- The runner uses the Python `playwright` package, so `verify.py` drives the browser itself.
  `runner.js` is the code evaluated inside the widget's page for one check: it checks `window.sim`,
  calls `play`, `pause`, `reset`, `setParam` and `seek`, and returns `getTrace()`.
- Section 14.3 says `page.setContent`. Instead the page opens a fixed `.invalid` address that the
  route answers with the widget and the exact headers of Section 14.5 (`apps/sandbox/headers.py`).
  `setContent` cannot send a CSP header, and a `<meta>` CSP cannot carry `sandbox` or
  `frame-ancestors`. The widget therefore runs under the same headers it is served with.
- A run is deterministic: the runner seeks to the end instead of playing in real time. The frame
  count check compares the number of trace samples with one per 1/20 s (Section 14.2), within 10
  percent.
- NaN and infinite values come back from the browser as `null`, and fail the run like NaN.
- Limits, and what is enforced:
  - 5 s CPU per check: enforced as 5 s of wall time, which is at least the CPU time. Loading the
    page and each run are one check each. A run is stopped with the DevTools `timeout` of
    `Runtime.evaluate`, which ends the script. Tested.
  - 256 MB memory: only the V8 heap is limited (`--max-old-space-size=256`). The renderer process
    itself is not limited, because there are no cgroups on Windows and none are set up in CI. Tried
    by hand on Windows: the page ran out of heap after about 1 s, but Chromium then took about 85 s
    to report the crash, so there is no automated test. **Pending** for the `worker-sim` container.
  - 180 s wall clock: enforced by `verify` (item 8) between checks.
- Network egress: every request goes through the Playwright route. The widget's own document and the
  CDN allowlist pass; everything else is aborted. Any request outside the allowlist also fails the
  run, even when it was stopped, so the runner fails closed. Service workers are blocked, and an
  opened WebSocket fails the run.
- **Not enforced here:** OS-level egress isolation (a network namespace with the allowlist at a
  proxy, Section 14.3). It belongs to the `worker-sim` container, which does not exist yet.
- Chromium runs with Playwright's default `--no-sandbox`. Turning on its own sandbox in CI needs
  unprivileged user namespaces, which Ubuntu runners restrict. Owner: the `worker-sim` container.
- CI installs the headless shell with `uv run playwright install --with-deps --only-shell chromium`.

## Invariants

- Date: 2026-12-22
- `max_abs_drift_pct` is the largest change from the first sample, in percent of the first sample.
  A series that starts at 0 has no drift in percent, so the rule fails for it, and
  `SeriesSummary.drift_pct` is `null`.
- A rule fails when its series is missing from any sample, or holds a NaN or infinite value.
- `within_range` takes either bound alone. `monotonic_non_decreasing` allows equal neighbours and has
  no tolerance.

## Reference case

- Date: 2026-12-22
- The reference run sets `reference_case.params` through `setParam` and seeks to the widget's
  `duration()`. A value at `at_t` between two samples is interpolated linearly. A time outside the
  trace fails the case.
- Each parameter must be one of the widget's controls and lie within its range, because the host
  bridge would refuse any other value (Section 14.2).

## Iframe bridge

- Date: 2026-12-22
- `apps/web/src/sim-bridge/bridge.ts` is the host side only. No screen uses it yet; Phase 10 places
  the iframe with `sandbox={SIM_IFRAME_SANDBOX}` (`"allow-scripts"`) and `simulationUrl(sim_id)`.
- The host sends only `sim.cmd` and accepts only `sim.reply` and `sim.state` whose `event.source` is
  the iframe's window. Every other message is dropped.
- Commands go out with target origin `"*"`, because a sandboxed frame's origin is `"null"`, which
  cannot be named. They carry no secrets.
- `setParam` is checked against `controls` (known name, finite number, within `min` and `max`)
  before it is sent; `seek` needs a finite time of at least 0.
- Added: a command without a reply fails after 5 s, and state faster than 10 per second is dropped,
  so a widget cannot flood the host.

## Serving simulations

- Date: 2026-12-22
- `GET /v1/simulations/{sim_id}` (`apps/api/app/routes/simulations.py`) reads the existing
  `sim_artifacts` table. No table or migration changed.
- The newest artifact of the `sim_id` decides. It is served only when its status is `passed`;
  `human_review`, `static_fallback` and unknown ids return 404 `not_found`, as "API behaviour the
  specification leaves open" in `docs/DECISIONS.md` already says for simulations.
- The HTML comes from `spec_json`, which holds the verified `SimSpec`. `object_uri` holds the same
  bytes in object storage; reading the row avoids a second store on the request path.
- The route needs a learner token like every endpoint of Section 10. The browser sends the
  HTTP-only cookie with the iframe request, because the iframe's address is on the app's own site.
- The headers are the constants in `apps/sandbox/headers.py`, shared with the runner, so a widget
  is verified under the headers it is served with. The API image copies that one module.

## Golden simulations

- Date: 2026-12-22
- `evals/fixtures/sims/` holds three hand-written widgets: pendulum, projectile and collision. Each
  file uses the layout of every other fixture, `maker.<name>.json` with a `note` and one reply,
  and that reply is a complete `SimSpec` that validates against the contract. So the existing
  fixture tests check them too. `provenance.model_id` is `hand-written`.
- Their reference values come from closed-form physics, not from running the widget.
- A golden widget implements the widget side of Section 14.2 too: it answers `sim.cmd` messages from
  its parent with `sim.reply` to `event.origin`, and sends `sim.state` at most 10 times a second. A
  test loads the pendulum in a sandboxed iframe under the serving headers and drives `setParam`,
  `seek`, `getTrace` and `reset` through `postMessage`.
- `reset()` returns to t = 0 with the default parameters. `setParam` recomputes from t = 0 to the
  current time, so a change never depends on the order of earlier steps.

## The verify function

- Date: 2026-12-22
- `sandbox.verify.verify(spec, attempt)` runs Section 14.4 steps 1 to 4 and returns a
  `SandboxReport`. It stops at the first failed stage and names it in `failure`: `static_scan`,
  `runtime` (also for errors during the reference run), `invariant`, `reference` or `timeout`.
- A reference parameter outside the controls fails at the `reference` stage without a second run.
- The 180 s wall clock is checked between the checks. A single check is bounded by the CPU limit.
- **Not wired into the orchestrator.** The run graph still gets its sandbox report from the fixture
  client, and `SandboxClient` in `clients/real.py` still raises `NotConfigured`. The real client
  needs Chromium and Node in the worker that runs it, which is the `worker-sim` container of
  Section 14.3. Owner: Phase 7, with that container.
- The claims review (R4) is out of this track. The orchestrator keeps its fixture verdict.
