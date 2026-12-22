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
