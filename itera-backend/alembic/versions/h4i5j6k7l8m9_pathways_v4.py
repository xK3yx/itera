"""v4: replace the roadmap tables with the course catalogue and pathways

BREAKING: old roadmaps, knowledge bases, enrollments and study schedules are
dropped. Users are kept.

Revision ID: h4i5j6k7l8m9
Revises: g3h4i5j6k7l8
Create Date: 2026-12-16 00:00:00.000000

"""
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "h4i5j6k7l8m9"
down_revision: Union[str, None] = "g3h4i5j6k7l8"
branch_labels = None
depends_on = None

OLD_TABLES = (
    "topic_progress_logs", "roadmap_enrollments", "knowledge_bases",
    "generated_roadmaps", "study_schedules", "roadmaps",
)


def _now():
    return sa.text("now()")


def upgrade() -> None:
    for table in OLD_TABLES:
        op.drop_table(table)

    op.create_table(
        "courses",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("institution", sa.String(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("cost_note", sa.String(), nullable=False),
        sa.Column("level", sa.String(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("next_course_id", sa.String(), nullable=True),
        sa.Column("tags", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("aliases", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("prerequisites", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("readings", postgresql.JSONB(), nullable=False),
    )
    op.create_table(
        "course_units",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("course_id", sa.String(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("hours", sa.Float(), nullable=False),
        sa.Column("problem_sets", postgresql.JSONB(), nullable=False),
        sa.Column("key_points", postgresql.JSONB(), nullable=False),
    )
    op.create_index("ix_course_units_course_id", "course_units", ["course_id"])
    op.create_table(
        "catalogue_meta",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("file_hash", sa.String(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), server_default=_now()),
    )
    op.create_table(
        "pathways",
        sa.Column("id", sa.String(22), primary_key=True),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("skill", sa.String(), nullable=False),
        sa.Column("request", postgresql.JSONB(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("course_id", sa.String(), nullable=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("before_you_start", postgresql.JSONB(), nullable=False),
        sa.Column("next_course", postgresql.JSONB(), nullable=True),
        sa.Column("budget_note", sa.Text(), nullable=True),
        sa.Column("review_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("source_pathway_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now()),
    )
    op.create_index("ix_pathways_owner_id", "pathways", ["owner_id"])
    op.create_table(
        "pathway_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("pathway_id", sa.String(22), sa.ForeignKey("pathways.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("hours", sa.Float(), nullable=False),
        sa.Column("key_points", postgresql.JSONB(), nullable=False),
        sa.Column("resources", postgresql.JSONB(), nullable=False),
        sa.Column("problem_sets", postgresql.JSONB(), nullable=False),
        sa.Column("book", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_pathway_steps_pathway_id", "pathway_steps", ["pathway_id"])
    op.create_table(
        "pathway_books",
        sa.Column("pathway_id", sa.String(22), sa.ForeignKey("pathways.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("work_key", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("authors", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("cover_id", sa.Integer(), nullable=True),
        sa.Column("url", sa.Text(), nullable=False),
    )
    op.create_table(
        "link_checks",
        sa.Column("url", sa.Text(), primary_key=True),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("status", sa.Integer(), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "book_cache",
        sa.Column("skill_key", sa.String(), primary_key=True),
        sa.Column("books", postgresql.JSONB(), nullable=False),
        sa.Column("cached_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    raise NotImplementedError("The roadmap tables and their data cannot be restored; use a database backup.")
