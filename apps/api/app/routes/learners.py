import secrets

from contracts.models.request import LearnerCreate
from fastapi import APIRouter, Request, Response

from app.deps import TOKEN_COOKIE, SessionDep, sha256
from app.tables import Learner

router = APIRouter(prefix="/v1")


@router.post("/learners")
def create_learner(
    request: Request, response: Response, session: SessionDep, body: LearnerCreate | None = None
) -> dict[str, str]:
    token = secrets.token_hex(16)
    learner = Learner(token_hash=sha256(token), under_13=body.under_13 if body else False)
    session.add(learner)
    session.commit()
    response.set_cookie(
        TOKEN_COOKIE,
        token,
        max_age=365 * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )
    return {"learner_id": str(learner.id), "token": token}
