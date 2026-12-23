"""The whole course on video, shown once for a pathway

Revision ID: q3r4s5t6u7v8
Revises: p2q3r4s5t6u7
Create Date: 2026-12-24 14:00:00.000000

"""
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "q3r4s5t6u7v8"
down_revision: Union[str, None] = "p2q3r4s5t6u7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pathways", sa.Column("video_course", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("pathways", "video_course")
