"""Mock data for development (F-03): 3 rooms, one member per room and one admin.

Run from the repo root after migrating:  python -m app.seed  (with apps/api as the working dir)
Safe to run again: rooms and users are matched by slug and username, never duplicated.
Every mock user gets SEED_USER_PASSWORD from the root .env; nothing secret is printed.
"""

from __future__ import annotations

import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import setting
from app.db import make_engine, make_session_factory
from app.models import Membership, Tenant, User
from app.security import encrypt_secret, hash_password

# (slug, name shown in the app, prefix of HERMES_<PREFIX>_URL / _KEY in the root .env)
TENANTS = (
    ("dev", "ห้อง Dev", "HERMES_DEV"),
    ("admin", "ห้องธุรการ", "HERMES_ADMIN"),
    ("owner", "ห้อง Owner", "HERMES_OWNER"),
)

# (username, display name, room slug or None, is_admin) — invented people, not real staff
USERS = (
    ("somchai", "สมชาย (Dev)", "dev", False),
    ("suda", "สุดา (ธุรการ)", "admin", False),
    ("prasert", "ประเสริฐ (Owner)", "owner", False),
    ("sysadmin", "ผู้ดูแลระบบ", None, True),
)


def seed(
    session: Session,
    *,
    hermes: dict[str, tuple[str, str]],
    encryption_key: str,
    user_password: str,
) -> None:
    """Create or update the mock rows. `hermes` maps slug -> (url, plain key)."""
    tenants: dict[str, Tenant] = {}
    for slug, name, _ in TENANTS:
        url, key = hermes[slug]
        tenant = session.scalar(select(Tenant).where(Tenant.slug == slug))
        if tenant is None:
            tenant = Tenant(slug=slug)
            session.add(tenant)
        # always refresh: the key in .env may have changed since the last seed
        tenant.name = name
        tenant.hermes_url = url
        tenant.hermes_key_encrypted = encrypt_secret(key, encryption_key)
        tenants[slug] = tenant

    for username, display_name, room, is_admin in USERS:
        user = session.scalar(select(User).where(User.username == username))
        if user is None:
            user = User(
                username=username,
                display_name=display_name,
                password_hash=hash_password(user_password),
                is_admin=is_admin,
            )
            session.add(user)
        session.flush()  # give new rows their id
        if room is not None:
            tenant = tenants[room]
            if session.get(Membership, (user.id, tenant.id)) is None:
                session.add(Membership(user_id=user.id, tenant_id=tenant.id))
    session.commit()


def hermes_from_env() -> dict[str, tuple[str, str]]:
    return {
        slug: (setting(f"{prefix}_URL"), setting(f"{prefix}_KEY")) for slug, _, prefix in TENANTS
    }


def main() -> int:
    try:
        hermes = hermes_from_env()
        encryption_key = setting("APP_ENCRYPTION_KEY")
        user_password = setting("SEED_USER_PASSWORD")
        engine = make_engine()
    except RuntimeError as exc:
        print("ERROR:", exc)
        return 1
    with make_session_factory(engine)() as session:
        seed(session, hermes=hermes, encryption_key=encryption_key, user_password=user_password)
        counts = {
            model.__tablename__: session.scalar(select(func.count()).select_from(model))
            for model in (Tenant, User, Membership)
        }
    engine.dispose()
    print("Seeded:", ", ".join(f"{name}={n}" for name, n in counts.items()))
    print("Mock users:", ", ".join(u[0] for u in USERS), "(password = SEED_USER_PASSWORD in .env)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
