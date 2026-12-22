import redis
from fastapi import FastAPI
from sqlalchemy import create_engine

from app import errors, middleware
from app.queue import make_celery
from app.rate_limit import RateLimiter
from app.routes import concepts, health, learners, runs, simulations
from app.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Concept Learn API")
    # Required settings come from the environment; building them here fails startup if invalid.
    settings = settings or Settings()
    app.state.settings = settings
    # hide_parameters keeps learner text out of database error messages, and so out of the logs.
    app.state.engine = create_engine(
        settings.database_url.get_secret_value(), pool_pre_ping=True, hide_parameters=True
    )
    client = redis.Redis.from_url(
        settings.redis_url, socket_connect_timeout=2, socket_timeout=2, decode_responses=True
    )
    app.state.limiter = RateLimiter(client, settings)
    app.state.celery = make_celery(settings)
    errors.install(app)
    middleware.install(app)
    app.include_router(health.router)
    app.include_router(learners.router)
    app.include_router(runs.router)
    app.include_router(concepts.router)
    app.include_router(simulations.router)
    return app
