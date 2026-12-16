from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.models.book_cache import BookCache
from app.pathways import books
from app.pathways.books import find_books, llm_propose_books

pytestmark = pytest.mark.asyncio


def _doc(n, title, author):
    return {"key": f"/works/OL{n}W", "title": title, "author_name": [author], "first_publish_year": 2015, "cover_i": n}


LIBRARY = {
    "Automate the Boring Stuff with Python": _doc(1, "Automate the Boring Stuff with Python", "Al Sweigart"),
    "Fluent Python": _doc(2, "Fluent Python", "Luciano Ramalho"),
    "Python Crash Course": _doc(3, "Python Crash Course", "Eric Matthes"),
    "Effective Python": _doc(4, "Effective Python", "Brett Slatkin"),
    "Learning Python": _doc(5, "Learning Python", "Mark Lutz"),
}
READINGS = [{"title": "Automate the Boring Stuff with Python", "author": "Al Sweigart",
             "chapter_note": "Chapter 2", "unit": 2}]


def _library(request):
    doc = LIBRARY.get(request.url.params["title"])
    return httpx.Response(200, json={"docs": [doc] if doc else []})


def _client(handler=_library):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _propose(*titles):
    async def propose(skill):
        return [{"title": t, "author": LIBRARY[t]["author_name"][0] if t in LIBRARY else "Nobody Real"}
                for t in titles]
    return propose


async def test_confirmed_book_has_a_url(db_session):
    async with _client() as client:
        found = await find_books("python", READINGS, client, db_session, None)
    assert found == [{
        "work_key": "/works/OL1W", "title": "Automate the Boring Stuff with Python", "authors": ["Al Sweigart"],
        "year": 2015, "cover_id": 1, "url": "https://openlibrary.org/works/OL1W",
        "chapter_note": "Chapter 2", "unit": 2,
    }]


@pytest.mark.parametrize("doc", [
    None,
    _doc(9, "A Completely Different Book", "Nobody Real"),
    _doc(9, "The Invented Python Grimoire", "Somebody Else"),
])
async def test_unconfirmed_book_is_dropped(db_session, doc):
    async with _client(lambda r: httpx.Response(200, json={"docs": [doc] if doc else []})) as client:
        found = await find_books("python", [], client, db_session, _propose("The Invented Python Grimoire"))
    assert found == []


async def test_readings_come_first_duplicates_go_and_four_is_the_cap(db_session):
    propose = _propose("Fluent Python", "Automate the Boring Stuff with Python", "Python Crash Course",
                       "Effective Python", "Learning Python")
    async with _client() as client:
        found = await find_books("python", READINGS, client, db_session, propose)
    assert [b["work_key"] for b in found] == ["/works/OL1W", "/works/OL2W", "/works/OL3W", "/works/OL4W"]


async def test_second_call_is_served_from_the_cache(db_session):
    async with _client() as client:
        first = await find_books("Python", READINGS, client, db_session, None)
    await db_session.commit()

    def refuse(request):
        raise AssertionError("cache should have been used")

    async with _client(refuse) as client:
        assert await find_books("python", READINGS, client, db_session, None) == first


async def test_stale_cache_is_refreshed(db_session):
    db_session.add(BookCache(skill_key="python", books=[], cached_at=datetime.now(timezone.utc) - timedelta(days=31)))
    await db_session.commit()
    async with _client() as client:
        assert await find_books("python", READINGS, client, db_session, None)


@pytest.mark.parametrize("handler", [
    lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("slow", request=r)),
    lambda r: httpx.Response(503),
    lambda r: httpx.Response(200, text="<html>maintenance</html>"),
])
async def test_open_library_down_gives_no_books_and_caches_nothing(db_session, handler):
    async with _client(handler) as client:
        assert await find_books("python", READINGS, client, db_session, None) == []
    assert await db_session.get(BookCache, "python") is None


async def test_failing_proposer_still_returns_readings(db_session):
    async def broken(skill):
        raise RuntimeError("no LLM")

    async with _client() as client:
        found = await find_books("python", READINGS, client, db_session, broken)
    assert len(found) == 1
    assert await db_session.get(BookCache, "python") is None


async def test_llm_propose_books_keeps_six_complete_pairs(monkeypatch):
    async def fake(messages, **kwargs):
        assert kwargs["call_type"] == "propose_books" and kwargs["temperature"] == 0
        return {"books": [{"title": f"T{i}", "author": "A"} for i in range(8)] + [{"title": "no author"}]}

    monkeypatch.setattr(books, "tracked_llm_call_with_json_retry", fake)
    assert [b["title"] for b in await llm_propose_books("python")] == [f"T{i}" for i in range(6)]
