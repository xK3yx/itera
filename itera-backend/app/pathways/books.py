"""Books to read alongside, each confirmed in Open Library before anyone sees it."""
import asyncio
import hashlib
import json
import logging
import re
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
from app.spelling import same_spelling

logger = logging.getLogger(__name__)

SEARCH_URL = "https://openlibrary.org/search.json"
FIELDS = "key,title,author_name,first_publish_year,cover_i"
TIMEOUT_S = 5.0
CACHE_FOR = timedelta(days=30)
EMPTY_CACHE_FOR = timedelta(days=1)  # nothing found is more often a bad moment than a bare shelf
CACHE_VERSION = "v2"  # bump when the lookup changes enough that saved results shouldn't be reused
TOP_UP_BELOW = 2  # fewer confirmed suggestions than this and the skill's own title search adds more
TITLE_THRESHOLD = 90
AUTHOR_THRESHOLD = 85
MAX_PROPOSED = 6
MAX_BOOKS = 4


def _main_title(title: str) -> str:
    """Without the subtitle: Open Library's title search misses a book over a subtitle it words differently."""
    return re.split(r":| [-–—] ", title, maxsplit=1)[0].strip() or title


_SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}


def _name(author: str) -> list[str]:
    """The name's words, given names first and the surname last."""
    words = re.findall(r"[^\W\d_]+", same_spelling(author))
    return [w for w in words if w not in _SUFFIXES] or words


def _one_person(a: str, b: str) -> bool:
    """"James H. Schwartz" and "J.H. Schwartz": one surname, and given names that don't disagree."""
    a, b = _name(a), _name(b)
    if not a or not b:
        return a == b
    return a[-1] == b[-1] and all(
        x == y or (min(len(x), len(y)) == 1 and x[0] == y[0]) for x, y in zip(a[:-1], b[:-1]))


def unique_authors(authors: list[str]) -> list[str]:
    """Each person once, under the fullest form of their name."""
    found: list[str] = []
    for author in authors:
        at = next((n for n, other in enumerate(found) if _one_person(author, other)), None)
        if at is None:
            found.append(author)
        elif sum(map(len, _name(author))) > sum(map(len, _name(found[at]))):
            found[at] = author
    return found


def own_book(candidate: dict, own: list[dict]) -> dict | None:
    """The pathway's own book that is this one: the same title without its subtitle, by an author it names."""
    title = utils.default_process(same_spelling(_main_title(candidate["title"])))
    named = set(_name(candidate["author"]))
    for book in own:
        theirs = utils.default_process(same_spelling(_main_title(book["title"])))
        if (fuzz.ratio(title, theirs) >= TITLE_THRESHOLD
                and any(_name(a) and _name(a)[-1] in named for a in book["authors"] or [])):
            return book
    return None


def _words(text: str) -> set[str]:
    found = re.findall(r"[a-z0-9+#]+", same_spelling(text))
    return {w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in found}


_FILLER = _words("a an the of for to in on and with how learn learning basics beginner beginners")


def _record(doc: dict) -> dict:
    return {
        "work_key": doc["key"], "title": doc["title"], "authors": unique_authors(doc["author_name"]),
        "year": doc.get("first_publish_year"), "cover_id": doc.get("cover_i"),
        "url": "https://openlibrary.org" + doc["key"],
    }


def _alike(a: str, b: str) -> float:
    return fuzz.token_set_ratio(same_spelling(a), same_spelling(b), processor=utils.default_process)


async def _confirm(candidate: dict, client: httpx.AsyncClient) -> dict | None:
    """The Open Library record for a candidate, None when there is none. Raises when the lookup fails."""
    title = _main_title(candidate["title"])
    resp = await client.get(SEARCH_URL, timeout=TIMEOUT_S, params={
        "title": title, "author": candidate["author"], "limit": 5, "fields": FIELDS,
    })
    resp.raise_for_status()
    for doc in resp.json().get("docs", []):
        authors = doc.get("author_name") or []
        if (doc.get("key") and _alike(title, _main_title(doc.get("title", ""))) >= TITLE_THRESHOLD
                and any(_alike(candidate["author"], a) >= AUTHOR_THRESHOLD for a in authors)):
            book = _record(doc)
            book.update({k: candidate[k] for k in ("chapter_note", "unit") if candidate.get(k)})
            return book
    return None


async def _search_by_title(skill: str, client: httpx.AsyncClient) -> list[dict]:
    """English books with all the skill's words in the title, most read first."""
    wanted = _words(skill) - _FILLER
    if not wanted:
        return []
    resp = await client.get(SEARCH_URL, timeout=TIMEOUT_S, params={
        "title": skill, "language": "eng", "sort": "readinglog", "limit": 20, "fields": FIELDS,
    })
    resp.raise_for_status()
    return [
        _record(doc) for doc in resp.json().get("docs", [])
        if doc.get("key") and doc.get("author_name") and wanted <= _words(doc.get("title", ""))
    ]


def reading_cache_key(course_id: str, readings: list[dict]) -> str:
    """Changes with the readings, so an edited catalogue never serves old books."""
    digest = hashlib.sha256(json.dumps(readings, sort_keys=True).encode()).hexdigest()[:12]
    return f"course:{course_id}:{digest}"


async def cached_books(key: str, db: AsyncSession, max_age: timedelta = CACHE_FOR) -> list[dict] | None:
    """Books cached under the key, or None when there is nothing recent enough."""
    cached = await db.get(BookCache, f"{CACHE_VERSION}:{key}", populate_existing=True)
    if cached and not cached.books:
        max_age = min(max_age, EMPTY_CACHE_FOR)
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
    if llm_propose is not None and len(books) < TOP_UP_BELOW:
        try:
            seen = {(_main_title(b["title"]).lower(), b["authors"][0].lower()) for b in books.values()}
            for book in await _search_by_title(skill, client):
                same = (_main_title(book["title"]).lower(), book["authors"][0].lower())
                if same not in seen:
                    seen.add(same)
                    books.setdefault(book["work_key"], book)
        except Exception as e:  # noqa: BLE001 - books are optional
            complete = False
            logger.warning("[Books] title search failed for '%s': %r", skill, e)
    found = list(books.values())[:MAX_BOOKS]

    if (candidates or llm_propose is not None) and complete:
        row = {"skill_key": f"{CACHE_VERSION}:{key}", "books": found, "cached_at": datetime.now(timezone.utc)}
        await upsert(db, BookCache, [row], "skill_key")
    return found


async def llm_propose_books(skill: str) -> list[dict]:
    """Up to six title and author pairs. They are only suggestions until Open Library confirms them."""
    messages = [
        {"role": "system", "content": (
            "You recommend real, English-language books. Only name widely known books you are sure exist, "
            "by their main titles without subtitles. "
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
