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
    def confirming_only(request):
        found = doc and "author" in request.url.params
        return httpx.Response(200, json={"docs": [doc] if found else []})

    async with _client(confirming_only) as client:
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
    db_session.add(BookCache(skill_key="v2:python", books=[], cached_at=datetime.now(timezone.utc) - timedelta(days=31)))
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
    assert await db_session.get(BookCache, "v2:python") is None


async def test_failing_proposer_still_returns_readings(db_session):
    async def broken(skill):
        raise RuntimeError("no LLM")

    async with _client() as client:
        found = await find_books("python", READINGS, client, db_session, broken)
    assert len(found) == 1
    assert await db_session.get(BookCache, "v2:python") is None


async def test_llm_propose_books_keeps_six_complete_pairs(monkeypatch):
    async def fake(messages, **kwargs):
        assert kwargs["call_type"] == "propose_books" and kwargs["temperature"] == 0
        return {"books": [{"title": f"T{i}", "author": "A"} for i in range(8)] + [{"title": "no author"}]}

    monkeypatch.setattr(books, "tracked_llm_call_with_json_retry", fake)
    assert [b["title"] for b in await llm_propose_books("python")] == [f"T{i}" for i in range(6)]


@pytest.mark.parametrize("proposed", [
    "Understanding Exposure: How to Shoot Great Photographs",
    "Understanding Exposure - Fourth Edition",
])
async def test_a_subtitle_is_left_out_of_the_search(db_session, proposed):
    asked = []

    def handler(request):
        asked.append(request.url.params.get("title"))
        doc = _doc(7, "Understanding exposure", "Bryan Peterson")
        return httpx.Response(200, json={"docs": [doc] if "author" in request.url.params else []})

    async def propose(skill):
        return [{"title": proposed, "author": "Bryan Peterson"}]

    async with _client(handler) as client:
        found = await find_books("photography", [], client, db_session, propose)
    assert asked[0] == "Understanding Exposure"
    assert [b["title"] for b in found] == ["Understanding exposure"]


def _shelf(*docs, seen=None):
    """Confirms the AI's books by title; answers the skill's title search with `docs`."""
    def handler(request):
        if "author" in request.url.params:
            return _library(request)
        if seen is not None:
            seen.append(dict(request.url.params))
        return httpx.Response(200, json={"docs": list(docs)})

    return _client(handler)


PORTRAITS = [
    _doc(11, "Studio portrait photography", "Jonathan Hilton"),
    _doc(12, "Landscape photography", "Someone Else"),  # "portrait" is missing
    _doc(13, "Lighting for portrait photography", "Steve Bavister"),
    _doc(14, "Studio Portrait Photography", "Jonathan Hilton"),  # a second record of the same book
    {"key": "/works/OL15W", "title": "Portrait photography"},  # no author
    _doc(16, "Portraits and photography: a manual", "Erin Manning"),
    _doc(17, "Techniques of portrait photography", "Bill Hurter"),
    _doc(18, "The book of portrait photography", "Jorge Lewinski"),
]


async def test_too_few_confirmed_books_are_topped_up_from_a_title_search(db_session):
    seen = []
    async with _shelf(*PORTRAITS, seen=seen) as client:
        found = await find_books("portrait photography", [], client, db_session, _propose("Fluent Python"))
    assert [b["work_key"] for b in found] == ["/works/OL2W", "/works/OL11W", "/works/OL13W", "/works/OL16W"]
    assert seen[0]["title"] == "portrait photography"
    assert (seen[0]["language"], seen[0]["sort"]) == ("eng", "readinglog")


async def test_two_confirmed_books_need_no_title_search(db_session):
    seen = []
    async with _shelf(*PORTRAITS, seen=seen) as client:
        found = await find_books("python", [], client, db_session, _propose("Fluent Python", "Effective Python"))
    assert len(found) == 2 and seen == []


async def test_a_failed_title_search_is_not_cached(db_session):
    def handler(request):
        return _library(request) if "author" in request.url.params else httpx.Response(503)

    async with _client(handler) as client:
        found = await find_books("python", [], client, db_session, _propose("Fluent Python"))
    assert [b["title"] for b in found] == ["Fluent Python"]
    assert await db_session.get(BookCache, "v2:python") is None


@pytest.mark.parametrize("key, hours, looked_up_again", [
    ("v2:python", 23, False),
    ("v2:python", 25, True),
    ("python", 1, True),  # an empty result saved by the old lookup
])
async def test_an_empty_result_is_kept_for_a_day(db_session, key, hours, looked_up_again):
    when = datetime.now(timezone.utc) - timedelta(hours=hours)
    db_session.add(BookCache(skill_key=key, books=[], cached_at=when))
    await db_session.commit()
    async with _client() as client:
        found = await find_books("python", READINGS, client, db_session, None)
    assert bool(found) is looked_up_again


async def test_the_ai_is_asked_for_main_titles_of_widely_known_books(monkeypatch):
    prompts = []

    async def fake(messages, **kwargs):
        prompts.append(messages[0]["content"])
        return {"books": []}

    monkeypatch.setattr(books, "tracked_llm_call_with_json_retry", fake)
    await llm_propose_books("python")
    assert "without subtitles" in prompts[0] and "widely known" in prompts[0]


@pytest.mark.parametrize("authors, once", [
    (["Peter Dayan", "Peter Dayan"], ["Peter Dayan"]),
    (["James H. Schwartz", "J.H. Schwartz"], ["James H. Schwartz"]),
    (["J. H. Schwartz", "Eric Kandel", "James H. Schwartz"], ["James H. Schwartz", "Eric Kandel"]),
    (["L. F. Abbott", "Laurence Abbott"], ["Laurence Abbott"]),
    (["John Smith", "Jane Smith"], ["John Smith", "Jane Smith"]),
    (["Peter Dayan", "Peter Abbott"], ["Peter Dayan", "Peter Abbott"]),
    (["Plato"], ["Plato"]),
    ([], []),
])
def test_each_author_is_listed_once(authors, once):
    assert books.unique_authors(authors) == once


async def test_a_found_book_lists_each_author_once(db_session):
    doc = {**_doc(3, "Python Crash Course", "Eric Matthes"), "author_name": ["Eric Matthes", "E. Matthes"]}
    async with _client(lambda r: httpx.Response(200, json={"docs": [doc]})) as client:
        found = await find_books("python", [{"title": "Python Crash Course", "author": "Eric Matthes"}],
                                 client, db_session, None)
    assert found[0]["authors"] == ["Eric Matthes"]
