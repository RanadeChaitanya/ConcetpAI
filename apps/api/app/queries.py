"""Reads shared by the API and the orchestrator."""

from uuid import UUID

from contracts.models.graph import ConceptGraph, GraphLink
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.tables import Concept, GraphEdge


def concept_graph(session: Session, concept_id: UUID) -> ConceptGraph:
    """Approved edges, read from the concept outwards."""
    rows = session.execute(
        select(GraphEdge.relation, Concept.id, Concept.title)
        .join(Concept, Concept.id == GraphEdge.to_concept_id)
        .where(GraphEdge.from_concept_id == concept_id, GraphEdge.status == "approved")
        .order_by(Concept.title)
    )
    links = [
        GraphLink.model_validate({"concept_id": str(id_), "title": title, "relation": relation})
        for relation, id_, title in rows
    ]
    return ConceptGraph(
        concept_id=str(concept_id),
        prerequisites=[link for link in links if link.relation == "requires"],
        follow_ups=[link for link in links if link.relation != "requires"],
    )
