"""Login sessions (F-04).

The browser keeps a random token in the hc_session cookie. The database keeps only its
SHA-256, so a leaked database cannot be turned back into working cookies.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import AuthSession, User
from app.security import hash_password, hash_token, verify_password

SESSION_COOKIE = "hc_session"
SESSION_LIFETIME = timedelta(hours=8)

# Checked when the username does not exist, so a wrong username takes as long as a wrong password
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def utcnow() -> datetime:
    return datetime.now(UTC)


def authenticate(db: Session, username: str, password: str) -> User | None:
    """The user if the password is right, otherwise None (without saying which part was wrong)."""
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        verify_password(_DUMMY_HASH, password)
        return None
    return user if verify_password(user.password_hash, password) else None


def start_session(db: Session, user: User, now: datetime | None = None) -> str:
    """Store a new session for the user and return the token for the cookie."""
    now = now or utcnow()
    # tidy up this user's expired sessions while we are here
    db.execute(
        delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at <= now)
    )
    token = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            user_id=user.id, token_hash=hash_token(token), expires_at=now + SESSION_LIFETIME
        )
    )
    db.commit()
    return token


def user_for_token(db: Session, token: str | None, now: datetime | None = None) -> User | None:
    """The user behind a cookie token, or None if the token is missing, unknown or expired."""
    if not token:
        return None
    now = now or utcnow()
    return db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(AuthSession.token_hash == hash_token(token), AuthSession.expires_at > now)
    )


def end_session(db: Session, token: str) -> None:
    db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    db.commit()
