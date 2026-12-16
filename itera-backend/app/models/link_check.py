from sqlalchemy import Boolean, Column, DateTime, Integer, Text

from app.database import Base


class LinkCheck(Base):
    """Cached result of checking one URL."""
    __tablename__ = "link_checks"

    url = Column(Text, primary_key=True)
    ok = Column(Boolean, nullable=False)
    status = Column(Integer, nullable=True)  # None when the request never got a response
    checked_at = Column(DateTime(timezone=True), nullable=False)
