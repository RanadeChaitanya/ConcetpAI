"""Every contract, by name. Subclasses register themselves when their module is imported."""

from contracts.models import (  # noqa: F401
    api,
    architect,
    audio,
    graph,
    package,
    request,
    reviewer,
    simulation,
    story,
    terms,
    visual,
)
from contracts.models.common import Contract

ALL_MODELS = {
    model.__name__: model
    for model in sorted(Contract.__subclasses__(), key=lambda model: model.__name__)
}
