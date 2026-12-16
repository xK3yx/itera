"""Check that a link works before a learner sees it, and remember the answer."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.link_check import LinkCheck

logger = logging.getLogger(__name__)

MAX_AGE = timedelta(days=7)
TIMEOUT_S = 5.0
HEAD_REFUSED = {403, 405, 501}

# (host substring, body substring): pages that answer 200 for something that is gone.
SOFT_404: list[tuple[str, str]] = [
    ("youtube.com", "Video unavailable"),
    ("youtube.com", "This video isn't available"),
    # The messages above are translated to the viewer's location; the player status isn't.
    ("youtube.com", '"playabilityStatus":{"status":"ERROR"'),
    ("youtu.be", '"playabilityStatus":{"status":"ERROR"'),
]


def as_utc(moment: datetime) -> datetime:
    """SQLite hands timestamps back without a zone; they are stored as UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


async def _fetch(url: str, client: httpx.AsyncClient) -> tuple[bool, int | None]:
    """(ok, final status). Status is None when no response arrived."""
    try:
        host = urlsplit(url).hostname or ""
        soft = [text for part, text in SOFT_404 if part in host]
        options = {"follow_redirects": True, "timeout": TIMEOUT_S}
        if soft:
            resp = await client.get(url, **options)
        else:
            resp = await client.head(url, **options)
            if resp.status_code in HEAD_REFUSED:
                resp = await client.get(url, **options)
        ok = resp.is_success and not any(text in resp.text for text in soft)
        return ok, resp.status_code
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as e:
        logger.info("[Verify] %s failed: %s", url, type(e).__name__)
        return False, None


async def _store(db: AsyncSession, rows: list[dict]) -> None:
    """Insert or update in one statement: two builds may check the same URL at once."""
    dialect = sqlite if db.get_bind().dialect.name == "sqlite" else postgresql
    insert = dialect.insert(LinkCheck).values(rows)
    await db.execute(insert.on_conflict_do_update(
        index_elements=[LinkCheck.url],
        set_={name: insert.excluded[name] for name in ("ok", "status", "checked_at")},
    ))


async def verify_many(urls, client: httpx.AsyncClient, db: AsyncSession, concurrency: int = 8,
                      *, max_age: timedelta = MAX_AGE) -> dict[str, bool]:
    """{url: ok}. The database is only used before and after the concurrent requests."""
    urls = list(dict.fromkeys(urls))
    if not urls:
        return {}
    now = datetime.now(timezone.utc)
    cached = (await db.execute(
        select(LinkCheck.url, LinkCheck.ok, LinkCheck.checked_at).where(LinkCheck.url.in_(urls))
    )).all()
    result = {url: ok for url, ok, checked_at in cached if now - as_utc(checked_at) < max_age}

    stale = [url for url in urls if url not in result]
    if stale:
        limit = asyncio.Semaphore(concurrency)

        async def check(url):
            async with limit:
                return await _fetch(url, client)

        rows = []
        for url, (ok, status) in zip(stale, await asyncio.gather(*map(check, stale))):
            result[url] = ok
            rows.append({"url": url, "ok": ok, "status": status, "checked_at": now})
        await _store(db, rows)
    return {url: result[url] for url in urls}


async def verify_url(url: str, client: httpx.AsyncClient, db: AsyncSession, *,
                     max_age: timedelta = MAX_AGE) -> bool:
    return (await verify_many([url], client, db, max_age=max_age))[url]
