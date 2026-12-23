"""Parallel requests must not pass a limit. Needs a real Postgres: see test_progress_concurrency."""
import asyncio
import os
from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app import sign_in_limit, usage
from app.config import get_settings
from app.database import Base

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="TEST_POSTGRES_URL not set"),
]


async def _empty_schema(engine):
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))


@pytest_asyncio.fixture
async def engine(monkeypatch):
    engine = create_async_engine(os.environ["TEST_POSTGRES_URL"], pool_size=20)
    await _empty_schema(engine)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    monkeypatch.setattr(get_settings(), "usage_limits", True)
    yield engine
    await _empty_schema(engine)
    await engine.dispose()


async def _takes(engine, people):
    async def take(who, address):
        async with AsyncSession(engine) as db:
            return await usage.take(db, "guide", 3, who, address)

    return await asyncio.gather(*(take(*person) for person in people))


async def test_parallel_requests_cannot_pass_the_limit(engine):
    taken = await _takes(engine, [("a:x", "a:x")] * 12)
    assert sum(ticket is not None for ticket in taken) == 3


async def test_signed_in_and_signed_out_at_once_cannot_pass_it_either(engine):
    taken = await _takes(engine, [("a:x", "a:x"), ("u:1", "a:x")] * 8)
    signed_in = sum(t is not None and t["who"] == "u:1" for t in taken)
    signed_out = sum(t is not None and t["who"] == "a:x" for t in taken)
    # Signed-out use counts against the account too, so the account never goes over with it.
    assert signed_out <= 3 and signed_in <= 3
    async with AsyncSession(engine) as db:
        assert await usage.take(db, "guide", 3, "u:1", "a:x") is None


async def test_parallel_sign_ins_cannot_pass_the_limit(engine):
    async def attempt():
        async with AsyncSession(engine) as db:
            return await sign_in_limit.reserve(db, "e:x", 3, timedelta(minutes=15))

    waits = await asyncio.gather(*(attempt() for _ in range(12)))
    assert sum(wait is None for wait in waits) == 3
