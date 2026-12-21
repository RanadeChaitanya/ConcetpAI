from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx
import redis
from fastapi import APIRouter, Request, Response
from sqlalchemy import NullPool, create_engine, text

from app.settings import Settings

router = APIRouter(prefix="/v1")

TIMEOUT_S = 2


def check_database(settings: Settings) -> None:
    engine = create_engine(
        settings.database_url.get_secret_value(),
        poolclass=NullPool,
        connect_args={"connect_timeout": TIMEOUT_S},
    )
    with engine.connect() as connection:
        connection.execute(text("select 1"))


def check_redis(settings: Settings) -> None:
    with redis.Redis.from_url(
        settings.redis_url, socket_connect_timeout=TIMEOUT_S, socket_timeout=TIMEOUT_S
    ) as client:
        client.ping()


def check_model(base_url: str) -> None:
    httpx.get(f"{base_url}/models", timeout=TIMEOUT_S).raise_for_status()


def passes(check: Callable[[], None]) -> bool:
    try:
        check()
    except Exception:  # any failure at all means "not ready"
        return False
    return True


@router.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@router.get("/ready")
def ready(request: Request, response: Response) -> dict[str, bool | dict[str, bool]]:
    settings: Settings = request.app.state.settings
    checks: dict[str, Callable[[], None]] = {
        "database": lambda: check_database(settings),
        "redis": lambda: check_redis(settings),
        "model_story": lambda: check_model(settings.model_story_url),
        "model_maker": lambda: check_model(settings.model_maker_url),
        "model_review": lambda: check_model(settings.model_review_url),
        "model_small": lambda: check_model(settings.model_small_url),
    }
    with ThreadPoolExecutor(len(checks)) as pool:
        results = dict(zip(checks, pool.map(passes, checks.values()), strict=True))
    ok = all(results.values())
    response.status_code = 200 if ok else 503
    return {"ok": ok, "checks": results}
