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
