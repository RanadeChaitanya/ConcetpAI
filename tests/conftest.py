"""Integration tests use the real Postgres and Redis from docker compose, in their own databases."""

import os
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest
import redis
from alembic import command
from alembic.config import Config
from app.main import create_app
from app.settings import Settings
from app.tables import Base
from fastapi.testclient import TestClient
from sqlalchemy import NullPool, create_engine, make_url, text

SERVER_URL = make_url(
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://concept:dev-only-password@127.0.0.1:5432/concept",
    )
)
# Test processes running side by side each need their own slot (0 to 9).
SLOT = int(os.environ.get("TEST_SLOT") or os.environ.get("PYTEST_XDIST_WORKER", "gw0")[2:])
# Redis databases 6 to 15 are only ever used by tests, which flush them.
REDIS_URL = f"redis://127.0.0.1:6379/{15 - SLOT}"
ENV_EXAMPLE = Path(__file__).parents[1] / ".env.example"
ALEMBIC_INI = Path(__file__).parents[1] / "apps/api/alembic.ini"


def empty_database(name: str) -> str:
    """Drop and recreate one test database, and return its URL."""
    name = f"test_{name}_{SLOT}"
    engine = create_engine(SERVER_URL, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with engine.connect() as connection:
        connection.execute(text(f"drop database if exists {name} with (force)"))
        connection.execute(text(f"create database {name}"))
        # Test data need not survive a crash, and waiting for the disk dominates the run time.
        connection.execute(text(f"alter database {name} set synchronous_commit = off"))
    return SERVER_URL.set(database=name).render_as_string(hide_password=False)


def alembic_config(url: str) -> Config:
    config = Config(ALEMBIC_INI)
    config.attributes["url"] = url
    return config


@pytest.fixture(scope="session")
def database_url() -> str:
    url = empty_database("api")
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
def redis_client() -> Iterator[redis.Redis]:
    with redis.Redis.from_url(REDIS_URL, decode_responses=True) as client:
        client.flushdb()
        yield client


def clear(database_url: str) -> None:
    engine = create_engine(database_url, poolclass=NullPool)
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())


ClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_client(database_url: str, redis_client: redis.Redis) -> Iterator[ClientFactory]:
    """Build a client for an app with some settings changed, on an empty database."""
    engines = []
    clients = ExitStack()

    def build(**overrides: object) -> TestClient:
        values = {"database_url": database_url, "redis_url": REDIS_URL, **overrides}
        app = create_app(Settings(_env_file=ENV_EXAMPLE, **values))
        engines.append(app.state.engine)
        client = TestClient(app, raise_server_exceptions=False)
        clients.enter_context(client)
        return client

    clear(database_url)
    with clients:
        yield build
    for used in engines:
        used.dispose()


def sign_up(client: TestClient, **body: object) -> str:
    """Create a learner; the client then sends its token on every request. Returns its id."""
    created = client.post("/v1/learners", json=body).json()
    client.cookies.clear()
    client.headers["X-Learner-Token"] = created["token"]
    learner_id: str = created["learner_id"]
    return learner_id


def assert_exact(attempt: Callable[[], bool], capacity: int, window_s: float) -> None:
    """Keep trying for over two windows; no window may hold more than `capacity` accepted requests.

    Uses real time and knows nothing about how the limiter stores its state.
    """
    accepted = []
    end = time.perf_counter() + 2.5 * window_s
    while (started := time.perf_counter()) < end:
        if attempt():
            accepted.append((started, time.perf_counter()))
        time.sleep(0.005)
    for (first, _), (_, last) in zip(accepted, accepted[capacity:], strict=False):
        assert last - first > 0.99 * window_s, f"{capacity + 1} requests in {last - first:.2f}s"
    assert len(accepted) > 2 * capacity, "room must come back once old requests leave the window"


@pytest.fixture
def orchestra(database_url: str) -> Iterator[Callable[..., Any]]:
    """Build a run on an empty database, with some settings, answers or a scenario changed."""
    from tests.integration.orchestration import Orchestra, make_settings

    engine = create_engine(database_url, pool_size=10)
    clear(database_url)
    settings = make_settings(database_url)
    Orchestra(engine, settings).runner().prepare()

    def build(scenario: str = "", answers: Any = None, **changes: Any) -> Orchestra:
        used = make_settings(database_url, **changes) if changes else settings
        return Orchestra(engine, used, scenario, answers or {})

    yield build
    engine.dispose()


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=ENV_EXAMPLE)
