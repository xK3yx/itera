"""The call log keeps no learner text for feedback and guide calls

Revision ID: l8m9n0o1p2q3
Revises: k7l8m9n0o1p2
Create Date: 2026-12-22 14:00:00.000000

"""
from typing import Union

from alembic import op

revision: str = "l8m9n0o1p2q3"
down_revision: Union[str, None] = "k7l8m9n0o1p2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE llm_call_logs
        SET prompt_messages = '[]', raw_response = '', hallucination_flags = NULL,
            error_message = CASE WHEN error_message IS NULL THEN NULL ELSE 'removed' END
        WHERE call_type IN ('recall_feedback', 'guide')
    """)


def downgrade() -> None:
    pass  # the text is gone on purpose
