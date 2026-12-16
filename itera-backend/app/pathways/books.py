"""Books to read alongside, each confirmed in Open Library before anyone sees it."""
import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

import httpx
from rapidfuzz import fuzz, utils
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.book_cache import BookCache
from app.pathways.matcher import normalise_skill
from app.pathways.upsert import upsert
from app.pathways.verify import as_utc
from app.services.llm_tracker import tracked_llm_call_with_json_retry

logger = logging.getLogger(__name__)

SEARCH_URL = "https://openlibrary.org/search.json"
FIELDS = "key,title,author_name,first_publish_year,cover_i"
TIMEOUT_S = 5.0
CACHE_FOR = timedelta(days=30)
TITLE_THRESHOLD = 90
AUTHOR_THRESHOLD = 85
MAX_PROPOSED = 6
MAX_BOOKS = 4


def _alike(a: str, b: str) -> float:
    return fuzz.token_set_ratio(a, b, processor=utils.default_process)


async def _confirm(candidate: dict, client: httpx.AsyncClient) -> dict | None:
    """The Open Library record for a candidate, None when there is none. Raises when the lookup fails."""
    resp = await client.get(SEARCH_URL, timeout=TIMEOUT_S, params={
        "title": candidate["title"], "author": candidate["author"], "limit": 5, "fields": FIELDS,
    })
    resp.raise_for_status()
    for doc in resp.json().get("docs", []):
        authors = doc.get("author_name") or []
        if (doc.get("key") and _alike(candidate["title"], doc.get("title", "")) >= TITLE_THRESHOLD
                and any(_alike(candidate["author"], a) >= AUTHOR_THRESHOLD for a in authors)):
            book = {
                "work_key": doc["key"], "title": doc["title"], "authors": authors,
                "year": doc.get("first_publish_year"), "cover_id": doc.get("cover_i"),
                "url": "https://openlibrary.org" + doc["key"],
            }
            book.update({k: candidate[k] for k in ("chapter_note", "unit") if candidate.get(k)})
            return book
    return None


def reading_cache_key(course_id: str, readings: list[dict]) -> str:
    """Changes with the readings, so an edited catalogue never serves old books."""
    digest = hashlib.sha256(json.dumps(readings, sort_keys=True).encode()).hexdigest()[:12]
    return f"course:{course_id}:{digest}"


async def cached_books(key: str, db: AsyncSession, max_age: timedelta = CACHE_FOR) -> list[dict] | None:
    """Books cached under the key, or None when there is nothing recent enough."""
    cached = await db.get(BookCache, key, populate_existing=True)
    if cached and datetime.now(timezone.utc) - as_utc(cached.cached_at) < max_age:
        return cached.books
    return None


async def find_books(
    skill: str,
    readings: list[dict],
    client: httpx.AsyncClient,
    db: AsyncSession,
    llm_propose: Callable[[str], Awaitable[list[dict]]] | None,
    *,
    cache_key: str | None = None,
    max_age: timedelta = CACHE_FOR,
) -> list[dict]:
    """Up to four confirmed books, course readings first. Never raises for an outside failure."""
    key = cache_key or normalise_skill(skill)
    cached = await cached_books(key, db, max_age)
    if cached is not None:
        return cached

    candidates, complete = list(readings or []), True
    if llm_propose is not None:
        try:
            candidates += (await llm_propose(skill))[:MAX_PROPOSED]
        except Exception as e:  # noqa: BLE001 - books are optional
            complete = False
            logger.warning("[Books] could not propose titles for '%s': %s", skill, e)

    books: dict[str, dict] = {}
    for result in await asyncio.gather(*(_confirm(c, client) for c in candidates), return_exceptions=True):
        if isinstance(result, BaseException):
            complete = False
            logger.warning("[Books] Open Library lookup failed: %r", result)
        elif result:
            books.setdefault(result["work_key"], result)
    found = list(books.values())[:MAX_BOOKS]

    if candidates and complete:
        await upsert(db, BookCache, [{"skill_key": key, "books": found, "cached_at": datetime.now(timezone.utc)}],
                     "skill_key")
    return found


async def llm_propose_books(skill: str) -> list[dict]:
    """Up to six title and author pairs. They are only suggestions until Open Library confirms them."""
    messages = [
        {"role": "system", "content": (
            "You recommend well-known, real, English-language books. Only name books you are sure exist. "
            'Reply with JSON only: {"books": [{"title": "...", "author": "..."}]} with at most 6 books.'
        )},
        {"role": "user", "content": f"Books for someone learning: {skill}"},
    ]
    reply = await tracked_llm_call_with_json_retry(
        messages, call_type="propose_books", temperature=0, max_tokens=600, max_retries=1,
    )
    items = reply.get("books", []) if isinstance(reply, dict) else []
    return [
        {"title": b["title"], "author": b["author"]}
        for b in items if isinstance(b, dict) and b.get("title") and b.get("author")
    ][:MAX_PROPOSED]
