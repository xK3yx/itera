"""Two requests at once. SQLite has one writer and no row locks, so these need a real Postgres:
set TEST_POSTGRES_URL to an empty throwaway database (its public schema is dropped)."""
import asyncio
import os
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.database import Base
from app.models.pathway import Pathway, PathwayStep
from app.models.progress import RecallEntry, ReviewCard
from app.models.user import User
from app.pathways.service import get_pathway
from app.progress import service

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="TEST_POSTGRES_URL not set"),
]

PID = "abcdefghijklmnopqrstuv"


async def _empty_schema(engine):
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))


@pytest_asyncio.fixture
async def engine():
    engine = create_async_engine(os.environ["TEST_POSTGRES_URL"])
    await _empty_schema(engine)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    user_id = str(uuid.uuid4())
    async with AsyncSession(engine) as db:
        db.add(User(id=user_id, email="a@example.com", username="alice", hashed_password="x"))
        await db.commit()
        db.add(Pathway(id=PID, owner_id=user_id, skill="python", request={"text": "python"}, kind="anchored",
                       title="CS50P", status="ready",
                       steps=[PathwayStep(id=str(uuid.uuid4()), position=1, title="Loops", goal="g", hours=2)]))
        await db.commit()
    yield engine
    await _empty_schema(engine)  # the migration test wants an empty database
    await engine.dispose()


async def _recall(db, mark="got"):
    pathway = await get_pathway(db, PID)
    user = await db.scalar(select(User))
    return await service.record_recall(db, pathway, pathway.steps[0], user, "a loop repeats", None, mark,
                                       datetime.now(timezone.utc))


async def test_two_first_recalls_at_once_are_both_saved_on_one_card(engine):
    async with AsyncSession(engine, expire_on_commit=False) as first, \
            AsyncSession(engine, expire_on_commit=False) as second:
        await _recall(first)  # not committed yet, so the second request sees no card
        other = asyncio.create_task(_recall(second))
        await asyncio.sleep(0.5)  # it is now waiting on the first one's card row
        await first.commit()
        _, card = await asyncio.wait_for(other, 10)
        await second.commit()

    assert card.box == 3  # got it twice: 1 -> 2 -> 3, neither mark lost
    async with AsyncSession(engine) as db:
        assert await db.scalar(select(func.count()).select_from(RecallEntry)) == 2
        assert await db.scalar(select(func.count()).select_from(ReviewCard)) == 1
