"""Integration tests use the real Postgres and Redis from docker compose, in their own databases."""

import os
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path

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
SLOT = int(os.environ.get("TEST_SLOT", "0"))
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

    engine = create_engine(database_url, poolclass=NullPool)
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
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


def pass_time(client: redis.Redis, seconds: float) -> None:
    """Make every recorded request older, as if this much time had passed."""
    with client.pipeline() as pipeline:
        for key in client.scan_iter("rl:*"):
            for member in client.zrange(key, 0, -1):
                pipeline.zincrby(key, -seconds * 1_000_000, member)
        pipeline.execute()
