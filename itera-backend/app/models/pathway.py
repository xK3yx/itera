"""A learner's pathway. Steps are a snapshot taken at build time."""
import secrets
import uuid

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, false
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


def new_public_id() -> str:
    return secrets.token_urlsafe(16)  # 22 characters


class Pathway(Base):
    __tablename__ = "pathways"

    id = Column(String(22), primary_key=True, default=new_public_id)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    skill = Column(String, nullable=False)
    request = Column(JSONB, nullable=False)  # {text, background?, hours_per_week?, weeks?, goal?}
    kind = Column(String, nullable=False)  # anchored | generated
    course_id = Column(String, nullable=True)  # no FK: the pathway outlives catalogue edits
    title = Column(String, nullable=False)
    status = Column(String, nullable=False, default="building")  # building | ready | failed
    error = Column(String, nullable=True)
    before_you_start = Column(JSONB, nullable=False, default=list)
    next_course = Column(JSONB, nullable=True)
    budget_note = Column(Text, nullable=True)
    formal_route = Column(JSONB, nullable=True)  # shown before step 1 for degree- or licence-gated skills
    formal_route_collapsed = Column(Boolean, nullable=False, default=False)
    review_enabled = Column(Boolean, nullable=False, default=True)
    # YouTube's quota or an error cut the video search short: a job fills the gaps later.
    videos_waiting = Column(Boolean, nullable=False, default=False, server_default=false())
    # The best whole playlist, shown once beside the books. {} while a waiting pathway still wants one;
    # None when there is none, or the pathway was built before this.
    video_course = Column(JSONB(none_as_null=True), nullable=True)
    source_pathway_id = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    # While building: the daily-limit ticket, so a failed or interrupted build gives the count back.
    usage_hold = Column(JSONB(none_as_null=True), nullable=True)

    steps = relationship(
        "PathwayStep", back_populates="pathway", cascade="all, delete-orphan",
        order_by="PathwayStep.position",
    )
    books = relationship("PathwayBook", cascade="all, delete-orphan", order_by="PathwayBook.position")


class PathwayStep(Base):
    __tablename__ = "pathway_steps"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pathway_id = Column(String(22), ForeignKey("pathways.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    title = Column(String, nullable=False)
    goal = Column(Text, nullable=False)
    hours = Column(Float, nullable=False)
    key_points = Column(JSONB, nullable=False, default=list)
    resources = Column(JSONB, nullable=False, default=list)  # [{kind, title, url, source, note?}]
    problem_sets = Column(JSONB, nullable=False, default=list)
    book = Column(JSONB, nullable=True)

    pathway = relationship("Pathway", back_populates="steps")


class PathwayBook(Base):
    __tablename__ = "pathway_books"

    pathway_id = Column(String(22), ForeignKey("pathways.id", ondelete="CASCADE"), primary_key=True)
    position = Column(Integer, primary_key=True)
    work_key = Column(String, nullable=False)
    title = Column(String, nullable=False)
    authors = Column(ARRAY(String), nullable=False, default=list)
    year = Column(Integer, nullable=True)
    cover_id = Column(Integer, nullable=True)
    url = Column(Text, nullable=False)
