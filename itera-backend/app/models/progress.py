"""A learner's progress: the recall journal, review cards and problem-set ticks."""
import uuid

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func

from app.database import Base


def _user_fk(**kwargs):
    return Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **kwargs)


def _pathway_fk():
    return Column(String(22), ForeignKey("pathways.id", ondelete="CASCADE"), nullable=False, index=True)


def _step_fk(**kwargs):
    return Column(UUID(as_uuid=True), ForeignKey("pathway_steps.id", ondelete="CASCADE"), nullable=False, **kwargs)


class RecallEntry(Base):
    """One journal entry. Never updated except to attach AI feedback, never deleted on its own."""
    __tablename__ = "recall_entries"
    __table_args__ = (CheckConstraint("mark IN ('got', 'partly', 'missed')", name="ck_recall_entries_mark"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = _user_fk(index=True)
    pathway_id = _pathway_fk()
    step_id = _step_fk(index=True)
    step_position = Column(Integer, nullable=False)
    step_title = Column(String, nullable=False)  # copied, so the journal reads well if titles change
    text = Column(Text, nullable=False)
    built = Column(Text, nullable=True)
    mark = Column(String, nullable=False)  # got | partly | missed
    feedback = Column(JSONB(none_as_null=True), nullable=True)  # {covered, missed, advice, wrong?}
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ReviewCard(Base):
    __tablename__ = "review_cards"
    __table_args__ = (CheckConstraint("box BETWEEN 1 AND 4", name="ck_review_cards_box"),)

    user_id = _user_fk(primary_key=True)
    step_id = _step_fk(primary_key=True)
    pathway_id = _pathway_fk()
    box = Column(Integer, nullable=False)
    due_at = Column(DateTime(timezone=True), nullable=True)
    learned_at = Column(DateTime(timezone=True), nullable=True)
    last_mark = Column(String, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class StepCheck(Base):
    __tablename__ = "step_checks"

    user_id = _user_fk(primary_key=True)
    step_id = _step_fk(primary_key=True)
    pathway_id = _pathway_fk()
    done = Column(JSONB, nullable=False, default=list)  # problem-set indexes
