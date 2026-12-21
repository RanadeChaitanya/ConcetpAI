from fastapi import FastAPI

from app.routes import health
from app.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Concept Learn API")
    # Required settings come from the environment; building them here fails startup if invalid.
    app.state.settings = settings or Settings()
    app.include_router(health.router)
    return app
