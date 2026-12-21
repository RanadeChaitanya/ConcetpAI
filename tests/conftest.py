"""Integration tests use the real Postgres and Redis from docker compose, in their own databases."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import redis
from alembic import command
from alembic.config import Config
from sqlalchemy import NullPool, create_engine, make_url, text

SERVER_URL = make_url(
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://concept:dev-only-password@127.0.0.1:5432/concept",
    )
)
# Database 15 is only ever used by tests, which flush it.
REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/15")
ALEMBIC_INI = Path(__file__).parents[1] / "apps/api/alembic.ini"


def empty_database(name: str) -> str:
    """Drop and recreate one test database, and return its URL."""
    assert name.startswith("test_")
    engine = create_engine(SERVER_URL, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with engine.connect() as connection:
        connection.execute(text(f"drop database if exists {name} with (force)"))
        connection.execute(text(f"create database {name}"))
    return SERVER_URL.set(database=name).render_as_string(hide_password=False)


def alembic_config(url: str) -> Config:
    config = Config(ALEMBIC_INI)
    config.attributes["url"] = url
    return config


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    url = empty_database("test_api")
    command.upgrade(alembic_config(url), "head")
    yield url


@pytest.fixture
def redis_client() -> Iterator[redis.Redis]:
    with redis.Redis.from_url(REDIS_URL, decode_responses=True) as client:
        client.flushdb()
        yield client
