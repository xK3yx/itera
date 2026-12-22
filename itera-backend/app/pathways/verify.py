"""Check that a link works before a learner sees it, and remember the answer."""
import asyncio
import logging
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.link_check import LinkCheck
from app.pathways.upsert import upsert

logger = logging.getLogger(__name__)

MAX_AGE = timedelta(days=7)
# A network error, a rate limit or a server error says little about the link: ask again soon.
TRANSIENT_MAX_AGE = timedelta(hours=1)
TIMEOUT_S = 5.0  # for each connect or read
TOTAL_S = 10.0  # for one link, redirects and a second try included
MAX_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 20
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


def is_transient(status: int | None) -> bool:
    return status is None or status == 429 or status >= 500


async def _ask(client: httpx.AsyncClient, method: str, url: str, markers: list[str]) -> tuple[int, bool]:
    """(final status, whether the page holds a marker). The body is read only when there are markers
    to look for, and no further than MAX_BYTES."""
    request = client.build_request(method, url, timeout=TIMEOUT_S)
    # Followed by hand: httpx would read each redirect's body in full.
    for _ in range(MAX_REDIRECTS + 1):
        response = await client.send(request, stream=True, follow_redirects=False)
        try:
            if response.next_request is not None:
                request = response.next_request
                continue
            body = bytearray()
            if markers and method == "GET" and response.is_success:
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) >= MAX_BYTES:
                        break
            return response.status_code, any(marker.encode() in body for marker in markers)
        finally:
            await response.aclose()
    raise httpx.TooManyRedirects("too many redirects", request=request)


async def _fetch(url: str, client: httpx.AsyncClient) -> tuple[bool, int | None]:
    """(ok, final status). Status is None when no response arrived in time."""
    try:
        host = urlsplit(url).hostname or ""
        soft = [text for part, text in SOFT_404 if part in host]
        async with asyncio.timeout(TOTAL_S):
            status, gone = await _ask(client, "GET" if soft else "HEAD", url, soft)
            if not soft and status in HEAD_REFUSED:
                status, gone = await _ask(client, "GET", url, soft)
        return 200 <= status < 300 and not gone, status
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, ValueError) as e:
        logger.info("[Verify] %s failed: %s", url, type(e).__name__)
        return False, None


async def verify_many(urls, client: httpx.AsyncClient, db: AsyncSession, concurrency: int = 8,
                      *, max_age: timedelta = MAX_AGE, lock: asyncio.Lock | None = None) -> dict[str, bool]:
    """{url: ok}. The database is only used before and after the concurrent requests,
    and only while `lock` is held, so callers can share one session."""
    lock = lock or nullcontext()
    urls = list(dict.fromkeys(urls))
    if not urls:
        return {}
    now = datetime.now(timezone.utc)
    async with lock:
        cached = (await db.execute(
            select(LinkCheck.url, LinkCheck.ok, LinkCheck.status, LinkCheck.checked_at)
            .where(LinkCheck.url.in_(urls))
        )).all()
    result = {}
    for url, ok, status, checked_at in cached:
        limit_age = min(max_age, TRANSIENT_MAX_AGE) if not ok and is_transient(status) else max_age
        if now - as_utc(checked_at) < limit_age:
            result[url] = ok

    stale = sorted(url for url in urls if url not in result)  # one lock order, so writers never deadlock
    if stale:
        limit = asyncio.Semaphore(concurrency)

        async def check(url):
            async with limit:
                return await _fetch(url, client)

        rows = []
        for url, (ok, status) in zip(stale, await asyncio.gather(*map(check, stale))):
            result[url] = ok
            rows.append({"url": url, "ok": ok, "status": status, "checked_at": now})
        async with lock:
            await upsert(db, LinkCheck, rows, "url")
    return {url: result[url] for url in urls}


async def verify_url(url: str, client: httpx.AsyncClient, db: AsyncSession, *,
                     max_age: timedelta = MAX_AGE) -> bool:
    return (await verify_many([url], client, db, max_age=max_age))[url]
