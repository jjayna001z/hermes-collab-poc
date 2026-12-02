"""Migrations run on an empty database, roll back, and match app/models.py (F-03, F-04, F-05)."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.models import Base

TABLES = {
    "tenant",
    "app_user",
    "membership",
    "chat_session",
    "task_card",
    "task_comment",
    "approval_log",
    "mcp_token",
    "auth_session",  # F-04
    "chat_run",  # F-05
}


def tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def test_upgrade_creates_every_table(migrated_url):
    assert tables(migrated_url) == TABLES


def test_downgrade_removes_every_table(migrated_url, alembic_cfg):
    command.downgrade(alembic_cfg, "base")
    assert tables(migrated_url) == set()


def test_downgrade_one_step_at_a_time(migrated_url, alembic_cfg):
    command.downgrade(alembic_cfg, "0002")
    assert tables(migrated_url) == TABLES - {"chat_run"}
    command.downgrade(alembic_cfg, "0001")
    assert tables(migrated_url) == TABLES - {"chat_run", "auth_session"}


def test_migrations_match_the_models(migrated_url):
    # if someone edits models.py without writing a migration, this lists the difference
    engine = create_engine(migrated_url)
    try:
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    finally:
        engine.dispose()
    assert diff == []


@pytest.mark.parametrize(
    "card",
    [
        "(1, 1, 'to myself', 'x', 'new')",  # a card must go to another room
        "(1, 2, 'bad status', 'x', 'later')",  # status must be new, in_progress or done
    ],
)
def test_task_card_rules_are_enforced_by_the_database(migrated_url, card):
    engine = create_engine(migrated_url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO tenant (slug, name, hermes_url, hermes_key_encrypted) "
                    "VALUES ('a', 'A', 'http://a', 'x'), ('b', 'B', 'http://b', 'x')"
                )
            )
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text(
                    f"INSERT INTO task_card (from_tenant_id, to_tenant_id, title, body, status) "
                    f"VALUES {card}"
                )
            )
    finally:
        engine.dispose()
