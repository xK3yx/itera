"""Progress tables: recall journal, review cards, problem-set ticks; guide sessions belong to a pathway

Revision ID: j6k7l8m9n0o1
Revises: i5j6k7l8m9n0
Create Date: 2026-12-22 00:00:00.000000

"""
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "j6k7l8m9n0o1"
down_revision: Union[str, None] = "i5j6k7l8m9n0"
branch_labels = None
depends_on = None


def _user():
    return sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"),
                     nullable=False)


def _pathway():
    return sa.Column("pathway_id", sa.String(22), sa.ForeignKey("pathways.id", ondelete="CASCADE"), nullable=False)


def _step():
    return sa.Column("step_id", postgresql.UUID(as_uuid=True),
                     sa.ForeignKey("pathway_steps.id", ondelete="CASCADE"), nullable=False)


def _refer(table: str, column: str, target: str, ondelete: str | None) -> None:
    """Replace a foreign key (Postgres default name) with one that has this ON DELETE."""
    name = f"{table}_{column}_fkey"
    op.drop_constraint(name, table, type_="foreignkey")
    op.create_foreign_key(name, table, target, [column], ["id"], ondelete=ondelete)


def upgrade() -> None:
    op.create_table(
        "recall_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _user(), _pathway(), _step(),
        sa.Column("step_position", sa.Integer(), nullable=False),
        sa.Column("step_title", sa.String(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("built", sa.Text(), nullable=True),
        sa.Column("mark", sa.String(), nullable=False),
        sa.Column("feedback", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("mark IN ('got', 'partly', 'missed')", name="ck_recall_entries_mark"),
    )
    for column in ("user_id", "pathway_id", "step_id"):
        op.create_index(f"ix_recall_entries_{column}", "recall_entries", [column])

    op.create_table(
        "review_cards",
        _user(), _step(), _pathway(),
        sa.Column("box", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("learned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_mark", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "step_id"),
        sa.CheckConstraint("box BETWEEN 1 AND 4", name="ck_review_cards_box"),
    )
    op.create_index("ix_review_cards_pathway_id", "review_cards", ["pathway_id"])

    op.create_table(
        "step_checks",
        _user(), _step(), _pathway(),
        sa.Column("done", postgresql.JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "step_id"),
    )
    op.create_index("ix_step_checks_pathway_id", "step_checks", ["pathway_id"])

    op.add_column("sessions", sa.Column("pathway_id", sa.String(22), nullable=True))
    op.create_foreign_key("sessions_pathway_id_fkey", "sessions", "pathways", ["pathway_id"], ["id"],
                          ondelete="CASCADE")
    op.create_index("ix_sessions_pathway_id", "sessions", ["pathway_id"])
    _refer("sessions", "user_id", "users", "CASCADE")
    _refer("messages", "session_id", "sessions", "CASCADE")


def downgrade() -> None:
    _refer("messages", "session_id", "sessions", None)
    _refer("sessions", "user_id", "users", None)
    op.drop_column("sessions", "pathway_id")  # takes its index and foreign key with it
    op.drop_table("step_checks")
    op.drop_table("review_cards")
    op.drop_table("recall_entries")
