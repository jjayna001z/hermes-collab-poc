"""Shared test setup for apps/api: every database test gets its own empty database."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

API_DIR = Path(__file__).resolve().parents[1]
IN_CI = bool(os.environ.get("CI"))  # GitHub Actions sets CI=true


def server_url() -> str | None:
    """TEST_DATABASE_URL in CI, otherwise DATABASE_URL from the root .env (docker db)."""
    if os.environ.get("TEST_DATABASE_URL"):
        return os.environ["TEST_DATABASE_URL"]
    from app.config import setting

    try:
        return setting("DATABASE_URL")
    except RuntimeError:
        return None


def skip_or_fail(reason: str) -> None:
    # on your machine a missing db only skips; in CI it must fail so nothing is skipped silently
    if IN_CI:
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture
def database_url():
    """A brand-new empty database, dropped again after the test."""
    base = server_url()
    if not base:
        skip_or_fail("no database configured: run init_tenants.py and `docker compose up -d db`")
    url = make_url(base)
    name = f"test_{uuid.uuid4().hex[:12]}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    except OperationalError as exc:
        admin.dispose()
        skip_or_fail(f"cannot reach the database: {exc.orig}")
    try:
        yield url.set(database=name).render_as_string(hide_password=False)
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def alembic_config(url: str) -> Config:
    config = Config(str(API_DIR / "alembic.ini"))
    config.attributes["database_url"] = url
    return config


@pytest.fixture
def alembic_cfg(database_url) -> Config:
    """Alembic settings that point at this test's own database."""
    return alembic_config(database_url)


@pytest.fixture
def migrated_url(database_url, alembic_cfg):
    """An empty database with every migration applied."""
    command.upgrade(alembic_cfg, "head")
    return database_url
