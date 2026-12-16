from sqlalchemy import Column, DateTime, String
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base


class BookCache(Base):
    """Confirmed books per skill."""
    __tablename__ = "book_cache"

    skill_key = Column(String, primary_key=True)
    books = Column(JSONB, nullable=False)
    cached_at = Column(DateTime(timezone=True), nullable=False)
