"""Turn an article title the model suggested into a real English Wikipedia page, or nothing.

The model never writes URLs: they are built here, from what Wikipedia's own search returns.
"""
import asyncio
import logging
import re
from datetime import datetime, timezone
from urllib.parse import quote
from weakref import WeakKeyDictionary

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.resource_cache import ResourceCache
from app.pathways.matcher import close_match, content_words, normalise_skill
from app.pathways.upsert import upsert
from app.pathways.verify import MAX_AGE, as_utc

logger = logging.getLogger(__name__)

SEARCH_URL = "https://en.wikipedia.org/w/api.php"
PAGE_URL = "https://en.wikipedia.org/wiki/"
TIMEOUT_S = 5.0

_SUFFIX = re.compile(r"\s*\([^)]*\)$")  # "Wash (visual arts)"
# Anonymous clients get 429 for parallel requests, so the whole process takes turns. One per event loop.
_turns: WeakKeyDictionary = WeakKeyDictionary()


def _same_subject(title: str, wanted: str) -> bool:
    """A fuzzy match that a repeated word can't fake ("Wet Wet Wet" for "wet on wet")."""
    return close_match(title, wanted) and len(content_words(title)) <= len(content_words(wanted))


def _user_agent() -> str:
    return f"Itera/1.0 ({get_settings().wikipedia_contact}) httpx/{httpx.__version__}"


async def _search(query: str, client: httpx.AsyncClient) -> httpx.Response:
    async with _turns.setdefault(asyncio.get_running_loop(), asyncio.Lock()):
        return await client.get(SEARCH_URL, timeout=TIMEOUT_S, headers={"User-Agent": _user_agent()}, params={
            "action": "query", "list": "search", "srsearch": query, "srlimit": 1, "format": "json",
        })


async def _top_result(query: str, client: httpx.AsyncClient, db: AsyncSession, lock) -> str | None:
    """The first search hit's title, remembered as long as a link check. Failures are not remembered."""
    key = f"wikipedia:{normalise_skill(query)}"
    async with lock:
        cached = (await db.execute(
            select(ResourceCache.resources, ResourceCache.created_at).where(ResourceCache.search_query == key)
        )).first()
    if cached and datetime.now(timezone.utc) - as_utc(cached.created_at) < MAX_AGE:
        return cached.resources[0] if cached.resources else None
    try:
        resp = await asyncio.wait_for(_search(query, client), TIMEOUT_S)  # the wait for a turn counts
        resp.raise_for_status()
        hits = resp.json()["query"]["search"]
        title = hits[0]["title"] if hits else None
    except (asyncio.TimeoutError, httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        logger.warning("[Wikipedia] search for '%s' failed: %s", query, type(e).__name__)
        return None
    async with lock:
        await upsert(db, ResourceCache, [{
            "search_query": key, "resources": [title] if title else [], "created_at": datetime.now(timezone.utc),
        }], "search_query")
        await db.commit()
    return title


async def readings(
    titles: list[str],
    step_title: str,
    client: httpx.AsyncClient,
    db: AsyncSession,
    *,
    lock: asyncio.Lock | None = None,
) -> list[dict]:
    """A reading for each suggested title whose top hit is about that title or about the step.
    The links are not verified yet."""
    lock = lock or asyncio.Lock()
    found = await asyncio.gather(*(_top_result(t, client, db, lock) for t in titles))
    out = []
    for suggested, title in zip(titles, found):
        if not title:
            continue
        name = normalise_skill(_SUFFIX.sub("", title))
        if not any(_same_subject(name, normalise_skill(wanted)) for wanted in (suggested, step_title)):
            continue
        out.append({"kind": "reading", "title": title, "url": PAGE_URL + quote(title.replace(" ", "_")),
                    "source": "Wikipedia"})
    return out
