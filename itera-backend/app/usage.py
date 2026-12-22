"""Daily limits per person, for a hosted Itera (USAGE_LIMITS). Days are UTC.

A use is counted before the AI is called and given back if it fails.
"""
import hashlib
import hmac
from datetime import date, datetime, timezone

from fastapi import HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.client_address import client_address
from app.config import get_settings
from app.models.usage import UsageCount
from app.models.user import User

KEY = [UsageCount.day, UsageCount.kind, UsageCount.who]


def today() -> date:
    return datetime.now(timezone.utc).date()


def keyed_hash(value: str) -> str:
    """So an address can be counted without being kept."""
    return hmac.new(get_settings().secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


def address_key(request: Request) -> str:
    return f"a:{keyed_hash(client_address(request))}"


def insert_into(db: AsyncSession, model):
    """An insert that can say what to do on a conflict."""
    return (sqlite if db.get_bind().dialect.name == "sqlite" else postgresql).insert(model)


async def take(db: AsyncSession, kind: str, limit: int, who: str, address: str) -> dict | None:
    """Count one use and commit. Returns the ticket that gives it back, or None at the limit.

    What the address used signed out counts against its accounts too, so signing in resets nothing."""
    day = today()

    def row(person: str, count: int):
        return insert_into(db, UsageCount).values(day=day, kind=kind, who=person, count=count)

    # Touching the address's row locks it: everyone at one address waits their turn.
    await db.execute(row(address, 0).on_conflict_do_update(index_elements=KEY, set_={"count": UsageCount.count}))
    room = limit
    if who != address:
        room -= await db.scalar(select(UsageCount.count).where(
            UsageCount.day == day, UsageCount.kind == kind, UsageCount.who == address))
    counted = None
    if room > 0:
        counted = await db.scalar(row(who, 1).on_conflict_do_update(
            index_elements=KEY, set_={"count": UsageCount.count + 1}, where=UsageCount.count < room,
        ).returning(UsageCount.count))
    await db.commit()
    return None if counted is None else {"day": day.isoformat(), "kind": kind, "who": who}


async def give_back(db: AsyncSession, ticket: dict | None) -> None:
    """The caller commits."""
    if ticket:
        await db.execute(update(UsageCount).where(
            UsageCount.day == date.fromisoformat(ticket["day"]), UsageCount.kind == ticket["kind"],
            UsageCount.who == ticket["who"], UsageCount.count > 0,
        ).values(count=UsageCount.count - 1))


def _limit(kind: str, signed_in: bool) -> int:
    settings = get_settings()
    if kind == "pathway":
        return settings.daily_pathways_signed_in if signed_in else settings.daily_pathways_signed_out
    return {"guide": settings.daily_guide_questions, "feedback": settings.daily_recall_feedback}[kind]


# What the learner reads at a limit.
REACHED = {
    "pathway": "You've made {} today, the daily limit. Course pathways, recall and review still work.",
    "guide": "You've asked the guide {} today, the daily limit. Your pathway, recall and review still work.",
    "feedback": "You've had AI feedback {} today, the daily limit. Your self-check is saved, "
                "and recall and review still work.",
}
UNITS = {"pathway": "AI-written pathway", "guide": "question", "feedback": "time"}


def counted(number: int, unit: str) -> str:
    return f"{number} {unit}{'' if number == 1 else 's'}"


async def allow(db: AsyncSession, kind: str, request: Request, user: User | None) -> dict | None:
    """Count one use of an AI feature, or answer 429. None when limits are off."""
    if not get_settings().usage_limits:
        return None
    address = address_key(request)
    limit = _limit(kind, user is not None)
    ticket = await take(db, kind, limit, f"u:{user.id}" if user else address, address)
    if ticket is None:
        raise HTTPException(status_code=429, detail=REACHED[kind].format(counted(limit, UNITS[kind])))
    return ticket
