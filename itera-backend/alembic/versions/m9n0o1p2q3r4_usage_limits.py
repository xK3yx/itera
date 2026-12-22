"""Daily usage counts, and the ticket a building pathway holds

Revision ID: m9n0o1p2q3r4
Revises: l8m9n0o1p2q3
Create Date: 2026-12-22 18:00:00.000000

"""
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "m9n0o1p2q3r4"
down_revision: Union[str, None] = "l8m9n0o1p2q3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usage_counts",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("kind", sa.String(16), primary_key=True),
        sa.Column("who", sa.String(80), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
    )
    op.add_column("pathways", sa.Column("usage_hold", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("pathways", "usage_hold")
    op.drop_table("usage_counts")
