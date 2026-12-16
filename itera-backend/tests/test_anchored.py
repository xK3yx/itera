import time

import httpx
import pytest

from app.models.catalogue import Course, CourseUnit
from app.pathways import books, matcher
from app.pathways.anchored import build_anchored

pytestmark = pytest.mark.asyncio

PLATFORMS = [{"id": "ex", "name": "Exercism", "url": "https://exercism.org/tracks/python", "tags": ["python"]}]
READINGS = [{"title": "Automate the Boring Stuff", "author": "Al Sweigart", "chapter_note": "Chapter 2", "unit": 2}]


def _unit(n, url=None, hours=10.0, problem=True):
    return CourseUnit(
        position=n, title=f"Unit {n}", url=url or f"https://c.example/unit{n}", hours=hours,
        problem_sets=[{"name": f"Set {n}", "url": f"https://c.example/set{n}"}] if problem else [],
        key_points=[f"point {n}a", f"point {n}b", f"point {n}c"],
    )


def _course(cid="cs50p", prerequisites=(), next_id=None, readings=()):
    return Course(id=cid, title=f"Course {cid}", institution="Harvard", url=f"https://c.example/{cid}",
                  level="beginner", priority=1, tags=["python"], aliases=[], prerequisites=list(prerequisites),
                  next_course_id=next_id, readings=list(readings))


def _client(dead=()):
    def handler(request):
        return httpx.Response(404 if str(request.url) in dead else 200)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    async def forbidden(*args, **kwargs):
        raise AssertionError("an anchored build must not call an LLM")

    monkeypatch.setattr(books, "tracked_llm_call_with_json_retry", forbidden)
    monkeypatch.setattr(matcher, "tracked_llm_call_with_json_retry", forbidden)


async def _build(db, course=None, units=None, background=None, all_courses=None, dead=(), **kwargs):
    course = course or _course()
    units = units if units is not None else [_unit(1), _unit(2), _unit(3)]
    async with _client(dead) as client:
        return await build_anchored(course, units, background, all_courses or {course.id: course},
                                    client, db, platforms=PLATFORMS, **kwargs)


async def test_one_step_per_unit_in_order(db_session):
    started = time.perf_counter()
    draft = await _build(db_session, units=[_unit(2), _unit(1), _unit(3)])
    assert time.perf_counter() - started < 2
    assert (draft.kind, draft.course_id, draft.title) == ("anchored", "cs50p", "Course cs50p")
    assert [s.title for s in draft.steps] == ["Unit 1", "Unit 2", "Unit 3"]
    step = draft.steps[1]
    assert (step.goal, step.hours, step.key_points) == ("point 2a", 10.0, ["point 2a", "point 2b", "point 2c"])
    assert step.resources == [{"kind": "lecture", "title": "Unit 2", "url": "https://c.example/unit2",
                               "source": "Harvard"}]
    assert step.problem_sets == [{"name": "Set 2", "url": "https://c.example/set2"}]
    assert draft.budget_note is None and draft.pending_books is False and draft.books == []


async def test_dead_unit_falls_back_to_the_course_page(db_session):
    draft = await _build(db_session, dead={"https://c.example/unit2"})
    lecture = draft.steps[1].resources[0]
    assert (lecture["url"], lecture["note"]) == ("https://c.example/cs50p", "Unit page unavailable")


async def test_dead_course_page_leaves_no_unverified_link(db_session):
    draft = await _build(db_session, dead={"https://c.example/unit2", "https://c.example/cs50p"})
    assert draft.steps[1].resources == []


async def test_dead_problem_set_and_practice_are_dropped(db_session):
    draft = await _build(db_session, dead={"https://c.example/set1", PLATFORMS[0]["url"]})
    assert draft.steps[0].problem_sets == []
    assert [r["kind"] for r in draft.steps[0].resources] == ["lecture"]


async def test_a_url_appears_once_and_practice_is_on_the_first_step(db_session):
    shared = "https://c.example/shared"
    draft = await _build(db_session, units=[_unit(1, url=shared), _unit(2, url=shared)])
    urls = [r["url"] for s in draft.steps for r in s.resources]
    assert urls == [shared, PLATFORMS[0]["url"]]
    assert [r["kind"] for r in draft.steps[0].resources] == ["lecture", "practice"]


@pytest.mark.parametrize("background, expected", [(None, 1), ("I finished CS50x", 0)])
async def test_before_you_start(db_session, background, expected):
    cs50x = _course("cs50x")
    cs50w = _course("cs50w", prerequisites=["cs50x"])
    draft = await _build(db_session, course=cs50w, background=background,
                         all_courses={"cs50w": cs50w, "cs50x": cs50x})
    assert len(draft.before_you_start) == expected
    if expected:
        assert draft.before_you_start[0] == {"course_id": "cs50x", "title": "Course cs50x",
                                             "url": "https://c.example/cs50x"}


async def test_next_course(db_session):
    first, second = _course("cs50p", next_id="cs50x"), _course("cs50x")
    draft = await _build(db_session, course=first, all_courses={"cs50p": first, "cs50x": second})
    assert draft.next_course == {"course_id": "cs50x", "title": "Course cs50x", "url": "https://c.example/cs50x"}


@pytest.mark.parametrize("weeks, note", [
    (10, "This plan needs about 24 weeks at your pace, 14 more than you asked for."),
    (22, None),  # 120 h against a 110 h budget is within 10 %
    (None, None),
])
async def test_budget_note_and_no_units_cut(db_session, weeks, note):
    units = [_unit(n, hours=40.0) for n in (1, 2, 3)]
    draft = await _build(db_session, units=units, weeks=weeks, hours_per_week=5)
    assert draft.budget_note == note and len(draft.steps) == 3


async def test_formal_route_is_set(db_session):
    draft = await _build(db_session, skill="law")
    assert draft.formal_route["id"] == "law" and draft.formal_route_collapsed is False


async def test_uncached_books_do_not_block_the_build(db_session):
    draft = await _build(db_session, course=_course(readings=READINGS))
    assert draft.pending_books is True and draft.books == []


async def test_cached_books_are_used_and_placed_on_their_unit(db_session):
    course = _course(readings=READINGS)
    doc = {"key": "/works/OL1W", "title": "Automate the Boring Stuff", "author_name": ["Al Sweigart"]}
    async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"docs": [doc]}))) as client:
        await books.find_books(course.title, course.readings, client, db_session, None,
                               cache_key=books.reading_cache_key(course.id, course.readings))
    draft = await _build(db_session, course=course)
    assert draft.pending_books is False and [b["work_key"] for b in draft.books] == ["/works/OL1W"]
    assert [s.book and s.book["work_key"] for s in draft.steps] == [None, "/works/OL1W", None]


def test_changed_readings_get_a_new_cache_key():
    other = [{**READINGS[0], "title": "Another"}]
    assert books.reading_cache_key("cs50p", READINGS) != books.reading_cache_key("cs50p", other)
