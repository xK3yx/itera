"""Formal route shown on a pathway for degree- and licence-gated skills

Revision ID: i5j6k7l8m9n0
Revises: h4i5j6k7l8m9
Create Date: 2026-12-16 00:00:00.000000

"""
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "i5j6k7l8m9n0"
down_revision: Union[str, None] = "h4i5j6k7l8m9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pathways", sa.Column("formal_route", postgresql.JSONB(), nullable=True))
    op.add_column("pathways", sa.Column("formal_route_collapsed", sa.Boolean(),
                                        server_default=sa.text("false"), nullable=False))


def downgrade() -> None:
    op.drop_column("pathways", "formal_route_collapsed")
    op.drop_column("pathways", "formal_route")
