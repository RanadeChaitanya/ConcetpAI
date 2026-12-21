import hashlib
from collections.abc import Iterator
from typing import Annotated

from contracts.models.api import ApiErrorBody
from fastapi import Cookie, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ApiFailure
from app.rate_limit import RateLimiter
from app.settings import Settings
from app.tables import Learner

TOKEN_COOKIE = "learner_token"


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def client_ip(request: Request) -> str:
    """Hashed: the raw address is never stored."""
    return sha256(request.client.host if request.client else "unknown")


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.limiter
    return limiter


def get_session(request: Request) -> Iterator[Session]:
    """Handlers commit themselves, so a failed commit can never follow a success response."""
    with Session(request.app.state.engine) as session:
        yield session


def get_learner(
    request: Request,
    x_learner_token: Annotated[str | None, Header()] = None,
    learner_token: Annotated[str | None, Cookie(alias=TOKEN_COOKIE)] = None,
) -> Learner:
    token = x_learner_token or learner_token
    # Its own short session: an event stream must not hold a connection while it is open.
    with Session(request.app.state.engine) as session:
        learner = token and session.scalar(
            select(Learner).where(Learner.token_hash == sha256(token))
        )
    if not learner:
        body = ApiErrorBody(code="invalid_request", message="A valid learner token is required.")
        raise ApiFailure(401, body)
    return learner


SettingsDep = Annotated[Settings, Depends(get_settings)]
LimiterDep = Annotated[RateLimiter, Depends(get_limiter)]
SessionDep = Annotated[Session, Depends(get_session)]
LearnerDep = Annotated[Learner, Depends(get_learner)]
