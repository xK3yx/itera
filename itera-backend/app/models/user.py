from sqlalchemy import Column, String, Boolean, DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import uuid


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, nullable=False, index=True)
    username = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    recovery_code_hash = Column(String(64), nullable=True)  # None: made before there were codes
    # A sign-in carries the number it was made with; a new password moves it on.
    token_version = Column(Integer, nullable=False, default=0, server_default="0")

    # v3 profile fields
    full_name = Column(String, nullable=True)
    bio = Column(Text, nullable=True)
    github_url = Column(String, nullable=True)
    linkedin_url = Column(String, nullable=True)
    education = Column(String, nullable=True)
    current_role = Column(String, nullable=True)
    primary_domain = Column(String, default="general")
    experience_years = Column(Integer, default=0)
    tech_stack = Column(ARRAY(String), default=list)
    profile_completed = Column(Boolean, default=False)

    # Relationships
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")

    @property
    def has_recovery_code(self) -> bool:
        return self.recovery_code_hash is not None

    def __repr__(self):
        return f"<User {self.email}>"
