from sqlalchemy import Column, Date, DateTime, Integer, String

from app.database import Base


class UsageCount(Base):
    """How often one person used one AI feature on one UTC day."""
    __tablename__ = "usage_counts"

    day = Column(Date, primary_key=True)
    kind = Column(String(16), primary_key=True)
    who = Column(String(80), primary_key=True)  # "u:<account id>" or "a:<keyed hash of the address>"
    count = Column(Integer, nullable=False)


class SignInAttempt(Base):
    """Failed sign-ins in the current window, for one email from an address or for the address."""
    __tablename__ = "sign_in_attempts"

    key = Column(String(80), primary_key=True)  # a keyed hash: neither email nor address is kept
    count = Column(Integer, nullable=False)
    window_start = Column(DateTime(timezone=True), nullable=False)
