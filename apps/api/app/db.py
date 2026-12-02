"""Database connection (F-03)."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import setting


def make_engine(url: str | None = None) -> Engine:
    # pre_ping checks the connection before use, so a restarted db container does not break us
    return create_engine(url or setting("DATABASE_URL"), pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
