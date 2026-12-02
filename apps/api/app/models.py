"""Tables of the app database (F-03). See specs/TECH.md section 3."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Fixed names for constraints, so every migration names them the same way
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

CARD_STATUSES = ("new", "in_progress", "done")
CARD_SOURCES = ("web", "agent")
APPROVAL_CHOICES = ("once", "session", "always", "deny")


def one_of(column: str, values: tuple[str, ...]) -> str:
    """SQL that allows only the given values, e.g. status IN ('new', 'done')."""
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class Tenant(Base):
    """One room, backed by one Hermes container."""

    __tablename__ = "tenant"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    hermes_url: Mapped[str] = mapped_column(String(200))
    hermes_key_encrypted: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = now()


class User(Base):
    __tablename__ = "app_user"  # "user" is a reserved word in PostgreSQL

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(Text)
    is_admin: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = now()


class Membership(Base):
    """Which user may use which room. A user can be in several rooms."""

    __tablename__ = "membership"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = now()


class ChatSession(Base):
    """Points to a session that lives inside a room's Hermes."""

    __tablename__ = "chat_session"
    __table_args__ = (UniqueConstraint("tenant_id", "hermes_session_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    hermes_session_id: Mapped[str] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(String(200), server_default="")
    created_at: Mapped[datetime] = now()


class TaskCard(Base):
    """A card on the shared board, sent from one room to another."""

    __tablename__ = "task_card"
    __table_args__ = (
        CheckConstraint("from_tenant_id <> to_tenant_id", name="different_tenants"),
        CheckConstraint(one_of("status", CARD_STATUSES), name="status"),
        CheckConstraint(one_of("created_via", CARD_SOURCES), name="created_via"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    from_tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    to_tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), server_default="new")
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_via: Mapped[str] = mapped_column(String(10), server_default="web")
    created_at: Mapped[datetime] = now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TaskComment(Base):
    __tablename__ = "task_comment"

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("task_card.id", ondelete="CASCADE"), index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"))
    author: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = now()


class ApprovalLog(Base):
    """Who approved or denied which agent action (F-06)."""

    __tablename__ = "approval_log"
    __table_args__ = (CheckConstraint(one_of("choice", APPROVAL_CHOICES), name="choice"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id", ondelete="SET NULL"))
    run_id: Mapped[str] = mapped_column(String(128))
    request_id: Mapped[str] = mapped_column(String(128))
    choice: Mapped[str] = mapped_column(String(10))
    at: Mapped[datetime] = now()


class McpToken(Base):
    """Token a room's agent uses to call the board MCP server (F-07). Only the hash is stored."""

    __tablename__ = "mcp_token"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = now()
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthSession(Base):
    """One logged-in browser (F-04). The cookie holds the token; only its SHA-256 is stored."""

    __tablename__ = "auth_session"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChatRun(Base):
    """One answer the agent started for a chat (F-05). run_id is Hermes's own id for the run.

    Kept so the backend can tell whose run a stream request is for: everyone in a room shares
    the same Hermes key, so Hermes itself cannot tell the people apart.
    """

    __tablename__ = "chat_run"

    run_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    chat_session_id: Mapped[int] = mapped_column(
        ForeignKey("chat_session.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = now()
