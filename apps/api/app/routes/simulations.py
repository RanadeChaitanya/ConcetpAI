from contracts.models.simulation import SimSpec
from fastapi import APIRouter, Response
from sandbox.headers import SIM_HEADERS
from sqlalchemy import select

from app.deps import LearnerDep, SessionDep
from app.errors import not_found
from app.tables import SimArtifactRow

router = APIRouter(prefix="/v1")


@router.get("/simulations/{sim_id}")
def read_simulation(sim_id: str, _: LearnerDep, session: SessionDep) -> Response:
    """Section 14.5. The newest artifact decides, and only one that passed is served."""
    row = session.scalar(
        select(SimArtifactRow)
        .where(SimArtifactRow.sim_id == sim_id)
        .order_by(SimArtifactRow.created_at.desc())
        .limit(1)
    )
    if row is None or row.status != "passed" or row.spec_json is None:
        raise not_found()
    html = SimSpec.model_validate(row.spec_json).html
    return Response(html, media_type="text/html; charset=utf-8", headers=SIM_HEADERS)
