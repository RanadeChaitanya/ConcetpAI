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
