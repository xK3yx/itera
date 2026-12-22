"""Sign-in protection, always on. A try is counted before the password is checked, in one step, so
tries sent at once can't pass the limit; one that works is taken back.

Nothing here depends on whether the email has an account.
"""
import math
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import case, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usage import SignInAttempt
from app.pathways.verify import as_utc
from app.usage import counted, insert_into, keyed_hash

EMAIL_LIMIT, EMAIL_WINDOW = 10, timedelta(minutes=15)  # for one email from one address
ADDRESS_LIMIT, ADDRESS_WINDOW = 50, timedelta(hours=1)


def now() -> datetime:
    return datetime.now(timezone.utc)


def _keys(email: str, address: str) -> tuple[str, str]:
    return f"e:{keyed_hash(f'{email.strip().lower()} {address}')}", f"a:{keyed_hash(address)}"


async def reserve(db: AsyncSession, key: str, limit: int, window: timedelta) -> int | None:
    """Count a try and commit. None when it may go ahead, else the seconds left in the window."""
    moment = now()
    over = SignInAttempt.window_start <= moment - window  # the old window has ended
    counted = await db.scalar(
        insert_into(db, SignInAttempt).values(key=key, count=1, window_start=moment).on_conflict_do_update(
            index_elements=[SignInAttempt.key],
            set_={"count": case((over, 1), else_=SignInAttempt.count + 1),
                  "window_start": case((over, moment), else_=SignInAttempt.window_start)},
            where=or_(over, SignInAttempt.count < limit),
        ).returning(SignInAttempt.count))
    wait = None
    if counted is None:
        start = await db.scalar(select(SignInAttempt.window_start).where(SignInAttempt.key == key))
        wait = max(1, math.ceil((as_utc(start) + window - moment).total_seconds()))
    await db.commit()
    return wait


async def _take_back(db: AsyncSession, key: str) -> None:
    await db.execute(update(SignInAttempt).where(SignInAttempt.key == key, SignInAttempt.count > 0)
                     .values(count=SignInAttempt.count - 1))


def _refuse(wait: int) -> HTTPException:
    return HTTPException(
        status_code=429, headers={"Retry-After": str(wait)},
        detail=f"Too many failed sign-ins. Try again in {counted(math.ceil(wait / 60), 'minute')}.")


async def check(db: AsyncSession, email: str, address: str) -> None:
    """Count this try, or answer 429."""
    email_key, address_key = _keys(email, address)
    if wait := await reserve(db, address_key, ADDRESS_LIMIT, ADDRESS_WINDOW):
        raise _refuse(wait)
    if wait := await reserve(db, email_key, EMAIL_LIMIT, EMAIL_WINDOW):
        await _take_back(db, address_key)  # no password was tried
        await db.commit()
        raise _refuse(wait)


async def succeeded(db: AsyncSession, email: str, address: str) -> None:
    """It wasn't a failure: forget the email's count, and give the address's try back."""
    email_key, address_key = _keys(email, address)
    await db.execute(delete(SignInAttempt).where(SignInAttempt.key == email_key))
    await _take_back(db, address_key)
    await db.commit()
