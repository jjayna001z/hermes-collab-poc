"""Mock data: right counts, safe to re-run, and no secret stored as plain text (F-03)."""

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.models import Base, Membership, Tenant, User
from app.security import decrypt_secret, verify_password
from app.seed import seed

KEY = Fernet.generate_key().decode()
PASSWORD = "seed-password-for-tests"
HERMES = {
    "dev": ("http://hermes-dev:8642", "plain-dev-key-0001"),
    "admin": ("http://hermes-admin:8642", "plain-admin-key-0002"),
    "owner": ("http://hermes-owner:8642", "plain-owner-key-0003"),
}


@pytest.fixture
def session(migrated_url):
    engine = create_engine(migrated_url)
    with Session(engine) as s:
        seed(s, hermes=HERMES, encryption_key=KEY, user_password=PASSWORD)
        yield s
    engine.dispose()


def count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_seed_creates_three_rooms_three_members_and_one_admin(session):
    assert count(session, Tenant) == 3
    users = session.scalars(select(User)).all()
    assert len(users) == 4
    assert [u.username for u in users if u.is_admin] == ["sysadmin"]
    assert count(session, Membership) == 3


def test_each_member_is_in_exactly_their_own_room(session):
    rows = session.execute(
        select(User.username, Tenant.slug)
        .select_from(Membership)
        .join(User, User.id == Membership.user_id)
        .join(Tenant, Tenant.id == Membership.tenant_id)
    ).all()
    assert sorted(rows) == [("prasert", "owner"), ("somchai", "dev"), ("suda", "admin")]


def test_seed_can_run_again_without_duplicates(session):
    seed(session, hermes=HERMES, encryption_key=KEY, user_password=PASSWORD)
    assert (count(session, Tenant), count(session, User), count(session, Membership)) == (3, 4, 3)


def test_hermes_keys_are_encrypted_and_still_usable(session):
    for tenant in session.scalars(select(Tenant)):
        plain = HERMES[tenant.slug][1]
        assert tenant.hermes_key_encrypted != plain
        assert decrypt_secret(tenant.hermes_key_encrypted, KEY) == plain


def test_passwords_are_hashed(session):
    for user in session.scalars(select(User)):
        assert user.password_hash.startswith("$argon2")
        assert verify_password(user.password_hash, PASSWORD)


def test_no_plain_secret_anywhere_in_the_database(session):
    # read every column of every table as text and look for the plain values
    secrets = [PASSWORD, KEY] + [key for _, key in HERMES.values()]
    for table in Base.metadata.sorted_tables:
        for row in session.execute(text(f"SELECT * FROM {table.name}")):
            for value in row:
                for secret in secrets:
                    assert secret not in str(value), f"plain secret found in {table.name}"
