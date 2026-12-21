from typing import Literal

from contracts.models.common import Contract


class GraphLink(Contract):
    concept_id: str
    title: str
    relation: Literal["requires", "extends", "contrasts_with"]


class ConceptGraph(Contract):
    concept_id: str
    prerequisites: list[GraphLink]
    follow_ups: list[GraphLink]


class GraphNeighbor(Contract):
    """One result of the concept_graph_neighbors tool (spec 6.1)."""

    concept_id: str
    title: str
    one_line_summary: str
    relation: str
