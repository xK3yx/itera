from sqlalchemy import Column, Date, Integer, String

from app.database import Base


class UsageCount(Base):
    """How often one person used one AI feature on one UTC day."""
    __tablename__ = "usage_counts"

    day = Column(Date, primary_key=True)
    kind = Column(String(16), primary_key=True)
    who = Column(String(80), primary_key=True)  # "u:<account id>" or "a:<keyed hash of the address>"
    count = Column(Integer, nullable=False)
