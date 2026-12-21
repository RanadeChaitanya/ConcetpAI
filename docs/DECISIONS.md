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
