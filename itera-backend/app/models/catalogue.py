"""The course catalogue, synced from data/catalogue/courses.yaml on start."""
import uuid

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Course(Base):
    __tablename__ = "courses"

    id = Column(String, primary_key=True)  # slug
    title = Column(String, nullable=False)
    institution = Column(String, nullable=False)
    url = Column(Text, nullable=False)
    cost_note = Column(String, nullable=False)
    level = Column(String, nullable=False)  # beginner | intermediate | advanced
    priority = Column(Integer, nullable=False)
    next_course_id = Column(String, nullable=True)
    tags = Column(ARRAY(String), nullable=False, default=list)
    aliases = Column(ARRAY(String), nullable=False, default=list)
    prerequisites = Column(ARRAY(String), nullable=False, default=list)
    readings = Column(JSONB, nullable=False, default=list)

    units = relationship(
        "CourseUnit", back_populates="course", cascade="all, delete-orphan",
        order_by="CourseUnit.position",
    )


class CourseUnit(Base):
    __tablename__ = "course_units"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id = Column(String, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    title = Column(String, nullable=False)
    url = Column(Text, nullable=False)
    hours = Column(Float, nullable=False)
    problem_sets = Column(JSONB, nullable=False, default=list)
    key_points = Column(JSONB, nullable=False, default=list)

    course = relationship("Course", back_populates="units")


class CatalogueMeta(Base):
    """One row: which version of the catalogue file is in the database."""
    __tablename__ = "catalogue_meta"

    id = Column(Integer, primary_key=True)
    file_hash = Column(String, nullable=False)
    synced_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
