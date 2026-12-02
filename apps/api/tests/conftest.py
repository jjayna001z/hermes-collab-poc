"""Shared test setup for apps/api: every database test gets its own empty database."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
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


# ---------- F-04: the app with mock data ----------

SEED_PASSWORD = "seed-password-for-tests"
# one Fernet key per test run: seed encrypts each room's Hermes key with it,
# and the app under test decrypts with it
ENCRYPTION_KEY = Fernet.generate_key().decode()


@pytest.fixture
def seeded_url(migrated_url):
    """A migrated database with the mock rooms and users from app.seed."""
    from fake_hermes import hermes_key
    from sqlalchemy.orm import Session

    from app.seed import TENANTS, seed

    engine = create_engine(migrated_url)
    hermes = {slug: (f"http://hermes-{slug}:8642", hermes_key(slug)) for slug, _, _ in TENANTS}
    with Session(engine) as session:
        seed(session, hermes=hermes, encryption_key=ENCRYPTION_KEY, user_password=SEED_PASSWORD)
    engine.dispose()
    return migrated_url


@pytest.fixture
def fake_hermes():
    """Stands in for every room's Hermes (F-05); see tests/fake_hermes.py."""
    from fake_hermes import FakeHermes

    return FakeHermes()


@pytest.fixture
def client(seeded_url, fake_hermes):
    """A test browser for the API. https, because the session cookie is Secure."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(
        seeded_url, encryption_key=ENCRYPTION_KEY, hermes_transport=fake_hermes.transport()
    )
    with TestClient(app, base_url="https://testserver") as c:
        yield c


@pytest.fixture
def login(client):
    """login("somchai") logs the test browser in as that mock user."""

    def _login(username: str, password: str = SEED_PASSWORD):
        return client.post("/auth/login", json={"username": username, "password": password})

    return _login


@pytest.fixture
def add_user(seeded_url):
    """add_user("somsri", ["dev"]) adds one more mock person with the seed password (F-05)."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.models import Membership, Tenant, User
    from app.security import hash_password

    def _add(username: str, rooms: list[str]) -> None:
        engine = create_engine(seeded_url)
        with Session(engine) as db:
            user = User(
                username=username, display_name=username, password_hash=hash_password(SEED_PASSWORD)
            )
            db.add(user)
            db.flush()
            for slug in rooms:
                tenant_id = db.scalar(select(Tenant.id).where(Tenant.slug == slug))
                db.add(Membership(user_id=user.id, tenant_id=tenant_id))
            db.commit()
        engine.dispose()

    return _add
