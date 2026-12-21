import pytest
from alembic import command
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from app.tables import Base, Review, Run
from sqlalchemy import NullPool, create_engine, inspect, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.conftest import alembic_config, empty_database

TEXT_KEYS = {"glossary_terms": "term_id", "glossary_senses": "sense_id"}
JSON_COLUMNS = {
    "request_json",
    "payload_json",
    "provenance_json",
    "spec_json",
    "report_json",
    "package_json",
}


def test_migrations_run_from_an_empty_database_and_back() -> None:
    url = empty_database("migrations")
    config = alembic_config(url)
    engine = create_engine(url, poolclass=NullPool)
    assert inspect(engine).get_table_names() == []

    command.upgrade(config, "head")
    assert set(inspect(engine).get_table_names()) == {*Base.metadata.tables, "alembic_version"}
    command.check(config)  # raises if the tables and the migrations differ

    command.downgrade(config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(config, "head")


def test_every_migration_goes_up_down_and_up_again() -> None:
    url = empty_database("migration_steps")
    config = alembic_config(url)
    engine = create_engine(url, poolclass=NullPool)
    revisions = [script.revision for script in ScriptDirectory.from_config(config).walk_revisions()]
    for revision in reversed(revisions):
        for step in ("up", "down", "up"):
            command.upgrade(config, "+1") if step == "up" else command.downgrade(config, "-1")
            with engine.connect() as connection:
                current = MigrationContext.configure(connection).get_current_revision()
            assert (current == revision) == (step == "up"), (revision, step)


def test_schema_follows_section_11(database_url: str) -> None:
    schema = inspect(create_engine(database_url, poolclass=NullPool))
    for table in Base.metadata.tables:
        columns = {column["name"]: column["type"] for column in schema.get_columns(table)}
        key = TEXT_KEYS.get(table, "id")
        assert schema.get_pk_constraint(table)["constrained_columns"] == [key], table
        assert str(columns[key]) == ("TEXT" if table in TEXT_KEYS else "UUID"), table
        for name, kind in columns.items():
            if str(kind) == "JSONB":
                assert name in JSON_COLUMNS, f"{table}.{name}"
            if str(kind) == "TIMESTAMP":
                assert kind.timezone, f"{table}.{name}"  # type: ignore[attr-defined]


def test_review_provenance_cannot_be_updated(database_url: str) -> None:
    engine = create_engine(database_url, poolclass=NullPool)
    with Session(engine) as session:
        run = Run(request_json={}, canonical_hash="", status="", phase="", progress=0)
        session.add(run)
        session.flush()
        review = Review(
            run_id=run.id,
            job="r1",
            subject_id="seg-001",
            verdict="pass",
            payload_json={},
            provenance_json={"model_id": "original"},
        )
        session.add(review)
        session.commit()

        for value in ({"model_id": "changed"}, {}):
            with pytest.raises(IntegrityError, match="reviews.provenance_json is write-once"):
                session.execute(update(Review).values(provenance_json=value))
            session.rollback()
        session.execute(update(Review).values(verdict="revise"))  # other columns stay editable
        session.commit()
        assert (review.verdict, review.provenance_json) == ("revise", {"model_id": "original"})


def test_indexes_of_section_11_exist(database_url: str) -> None:
    with create_engine(database_url, poolclass=NullPool).connect() as connection:
        definitions = " ".join(connection.scalars(text("select indexdef from pg_indexes")))
    for expected in (
        "runs USING btree (learner_id, created_at DESC)",
        "runs USING btree (canonical_hash)",
        "runs USING btree (status)",
        "segments USING btree (run_id, depth, segment_id)",
        "packages USING btree (concept_id, depth, version)",
        "glossary_senses USING btree (term_id)",
        "graph_edges USING btree (from_concept_id, relation)",
        "model_calls USING btree (run_id)",
    ):
        assert f"ON public.{expected}" in definitions, expected
