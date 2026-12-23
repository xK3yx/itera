"""Pathways that are still waiting for videos

Revision ID: o1p2q3r4s5t6
Revises: n0o1p2q3r4s5
Create Date: 2026-12-23 12:00:00.000000

"""
from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "o1p2q3r4s5t6"
down_revision: Union[str, None] = "n0o1p2q3r4s5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pathways", sa.Column("videos_waiting", sa.Boolean(), nullable=False, server_default=sa.false()))
    # AI-written pathways built before this that have a step without a video wait too.
    op.execute("""
        UPDATE pathways p SET videos_waiting = true
        WHERE p.kind = 'generated' AND p.status = 'ready' AND EXISTS (
            SELECT 1 FROM pathway_steps s WHERE s.pathway_id = p.id AND NOT EXISTS (
                SELECT 1 FROM jsonb_array_elements(s.resources) r WHERE r->>'kind' = 'video'))
    """)


def downgrade() -> None:
    op.drop_column("pathways", "videos_waiting")
