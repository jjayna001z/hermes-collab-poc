"""Chat runs: which agent answer belongs to which chat (F-05).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_run",
        sa.Column("run_id", sa.String(length=128), nullable=False),
        sa.Column("chat_session_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["chat_session_id"],
            ["chat_session.id"],
            name=op.f("fk_chat_run_chat_session_id_chat_session"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", name=op.f("pk_chat_run")),
    )
    op.create_index(
        op.f("ix_chat_run_chat_session_id"), "chat_run", ["chat_session_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_chat_run_chat_session_id"), table_name="chat_run")
    op.drop_table("chat_run")
