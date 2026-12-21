"""What a request means, for both the API and the orchestrator."""

from contracts.models.request import ConceptRequest


def fit_depth(request: ConceptRequest, defaults: dict[int, int]) -> ConceptRequest:
    """Lower the depth to the deepest one whose default time fits the requested time."""
    if request.time_s is None:
        return request
    fitting = [d for d in range(1, request.depth + 1) if defaults[d] <= request.time_s]
    return ConceptRequest.model_validate(request.model_dump() | {"depth": max(fitting, default=1)})


def slug(concept: str) -> str:
    return "-".join(concept.casefold().split())
