import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.catalogue.sync import sync_catalogue
from app.config import get_settings
from app.database import Base, get_db
from app.main import app
from app.models.pathway import Pathway, PathwayBook, PathwayStep
from app.models.progress import RecallEntry, ReviewCard
from app.models.user import User
from app.pathways import books, generated, service
from app.pathways.videos import Found
from app.services import llm_tracker
from app.services.llm_client import DailyLimitError
from tests.conftest import register, with_topics

pytestmark = pytest.mark.asyncio

FIXTURE = Path(__file__).parent / "fixtures" / "catalogue_small.yaml"
BOOK = {"key": "/works/OL1W", "title": "Automate the Boring Stuff with Python", "author_name": ["Al Sweigart"]}


class Web:
    """The outside world: every link is alive; Open Library can be held back."""

    def __init__(self):
        self.library_open = asyncio.Event()
        self.library_open.set()
        self.library_calls = 0

    async def handle(self, request):
        if request.url.host == "openlibrary.org":
            self.library_calls += 1
            await self.library_open.wait()
            return httpx.Response(200, json={"docs": [BOOK]})
        return httpx.Response(200)

    def client(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handle))


class Env:
    def __init__(self, client, web, llm, factory):
        self.client, self.web, self.llm, self.factory = client, web, llm, factory


async def _finish():
    await asyncio.wait_for(asyncio.gather(*list(service.tasks)), 5)


@pytest_asyncio.fixture
async def env(tmp_path, monkeypatch):
    # A file database: the background build needs its own connection.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'api.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        await sync_catalogue(db, FIXTURE)

    async def override():
        async with factory() as db:
            yield db
            await db.commit()

    web = Web()
    llm = {"on": True}

    async def available():
        return llm["on"]

    async def outline_reply(messages, **kwargs):
        return with_topics({"title": "Watercolour", "steps": [
            {"title": f"Topic {n}", "goal": "Paint", "hours": 3, "key_points": ["a", "b", "c"],
             "reading_titles": []} for n in range(1, 7)]})

    async def no_books(skill):
        return []

    monkeypatch.setattr(service, "session_factory", factory)
    monkeypatch.setattr(service, "new_client", web.client)
    monkeypatch.setattr(service, "llm_available", available)
    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", outline_reply)
    monkeypatch.setattr(generated, "llm_propose_books", no_books)
    app.dependency_overrides[get_db] = override
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        yield Env(client, web, llm, factory)
    web.library_open.set()
    await _finish()
    app.dependency_overrides.clear()
    await engine.dispose()


async def _create(env, text="python", headers=None, **body):
    res = await env.client.post("/api/pathways/", json={"text": text, **body}, headers=headers or {})
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def _built(env, text="python", headers=None, **body):
    pid = await _create(env, text, headers, **body)
    await _finish()
    return pid


async def _get(env, pid, headers=None):
    res = await env.client.get(f"/api/pathways/{pid}", headers=headers or {})
    assert res.status_code == 200, res.text
    return res.json()


async def _next(events):
    return await asyncio.wait_for(anext(events), 3)


async def _types(pid):
    return [e["type"] async for e in service.event_stream(pid) if e]


async def _two_users(env):
    return (await register(env.client, "a@example.com", "alice"),
            await register(env.client, "b@example.com", "bob"))


async def test_anonymous_create_then_read(env):
    pid = await _built(env)
    data = await _get(env, pid)
    assert len(pid) == 22
    assert (data["status"], data["kind"], data["course_id"], data["owned_by_me"]) == (
        "ready", "anchored", "cs50p", False)
    assert [s["position"] for s in data["steps"]] == [1, 2, 3]
    assert data["budget_note"] is None
    assert "request" not in data  # the background stays private


async def test_budget_note_is_returned(env):
    data = await _get(env, await _built(env, weeks=1, hours_per_week=5))
    assert data["budget_note"].startswith("This plan needs about 5 weeks")


async def test_stream_after_ready_sends_everything_then_closes(env):
    pid = await _built(env)
    assert await _types(pid) == ["step", "step", "step", "books", "done"]
    res = await env.client.get(f"/api/pathways/{pid}/stream")
    assert res.headers["content-type"].startswith("text/event-stream")
    assert res.text.count("event: step\n") == 3 and res.text.rstrip().endswith('data: {"type": "done"}')


async def test_stream_during_a_build_yields_live_steps(env, monkeypatch):
    release = asyncio.Event()
    real = generated.fill_step

    async def held(step, *args, **kwargs):
        if step["title"] == "Topic 3":
            await release.wait()
        return await real(step, *args, **kwargs)

    monkeypatch.setattr(generated, "fill_step", held)
    pid = await _create(env, "watercolour")
    events = service.event_stream(pid)
    first = [await _next(events), await _next(events)]
    assert [e["step"]["position"] for e in first] == [1, 2]
    assert (await _get(env, pid))["status"] == "building"
    release.set()
    rest = [e async for e in events]
    assert [e["step"]["position"] for e in rest if e["type"] == "step"] == [3, 4, 5, 6]
    assert rest[-1] == {"type": "done"}
    data = await _get(env, pid)
    assert (data["title"], data["kind"], data["status"]) == ("Watercolour", "generated", "ready")


async def test_uncached_books_arrive_after_the_pathway_is_ready(env):
    env.web.library_open.clear()
    pid = await _create(env)
    events = service.event_stream(pid)
    assert [(await _next(events))["type"] for _ in range(3)] == ["step", "step", "step"]
    data = await _get(env, pid)
    assert (data["status"], data["books"], data["books_pending"]) == ("ready", [], True)
    env.web.library_open.set()
    books_event, done = await _next(events), await _next(events)
    assert books_event["type"] == "books" and done["type"] == "done"
    assert books_event["books"][0]["work_key"] == "/works/OL1W" and "2" in books_event["step_books"]
    await _finish()
    data = await _get(env, pid)
    assert data["books_pending"] is False and data["books"][0]["work_key"] == "/works/OL1W"
    assert data["steps"][1]["book"]["chapter_note"]


async def test_cached_books_are_saved_with_the_steps(env):
    await _built(env)
    calls = env.web.library_calls
    env.web.library_open.clear()  # any lookup would now hang
    data = await _get(env, await _built(env))
    assert data["books"] and data["steps"][1]["book"] and data["books_pending"] is False
    assert env.web.library_calls == calls


async def test_a_failed_book_lookup_leaves_the_pathway_ready(env, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(service, "find_books", broken)
    pid = await _built(env)
    assert (await _get(env, pid))["status"] == "ready"
    assert await _types(pid) == ["step", "step", "step", "done"]


async def test_no_llm_and_an_unknown_skill_is_a_503(env):
    env.llm["on"] = False
    res = await env.client.post("/api/pathways/", json={"text": "knitting"})
    assert res.status_code == 503
    assert res.json()["detail"] == (
        '"knitting" has no course in the catalogue, so AI has to write it, and none is set up. '
        "Put a free Groq key in GROQ_API_KEY in the .env file, then run: docker compose up -d")
    assert (await _get(env, await _built(env, "python")))["status"] == "ready"


@pytest.mark.parametrize("body", [{"text": "a"}, {"text": "   "}, {"text": "python", "weeks": 105},
                                  {"text": "python", "hours_per_week": 61}])
async def test_bad_requests_are_rejected(env, body):
    assert (await env.client.post("/api/pathways/", json=body)).status_code == 422


async def test_a_failed_build_leaves_no_steps(env, monkeypatch):
    real = generated.fill_step

    async def explode(step, *args, **kwargs):
        if step["title"] == "Topic 3":
            raise RuntimeError("password=hunter2")
        return await real(step, *args, **kwargs)

    monkeypatch.setattr(generated, "fill_step", explode)
    pid = await _built(env, "watercolour")
    data = await _get(env, pid)
    assert data["status"] == "failed" and data["steps"] == []
    assert "hunter2" not in data["error"]
    assert await _types(pid) == ["failed"]


async def test_claim_sets_the_owner_once(env):
    pid = await _built(env)
    alice, bob = await _two_users(env)
    res = await env.client.post("/api/pathways/claim", json={"ids": [pid, "missing"]}, headers=alice)
    assert res.json() == {"claimed": [pid]}
    again = await env.client.post("/api/pathways/claim", json={"ids": [pid]}, headers=bob)
    assert again.json() == {"claimed": []}
    assert (await _get(env, pid, alice))["owned_by_me"] is True
    listed = (await env.client.get("/api/pathways/", headers=alice)).json()
    assert [(p["id"], p["step_count"], p["status"]) for p in listed] == [(pid, 3, "ready")]
    assert (await env.client.get("/api/pathways/", headers=bob)).json() == []


async def test_the_list_counts_what_this_learner_recalled(env):
    alice, _ = await _two_users(env)
    pid = await _built(env, headers=alice)
    steps = [s["id"] for s in (await _get(env, pid, alice))["steps"]]
    for step_id in (steps[0], steps[0], steps[1]):
        res = await env.client.post(f"/api/progress/pathways/{pid}/steps/{step_id}/recall",
                                    json={"text": "what I know", "mark": "got"}, headers=alice)
        assert res.status_code == 201, res.text

    missed = await env.client.post(f"/api/progress/pathways/{pid}/steps/{steps[2]}/recall",
                                   json={"text": "no idea", "mark": "missed"}, headers=alice)
    assert missed.status_code == 201, missed.text  # in the review box, but not in the count

    now = datetime.now(timezone.utc)
    async with env.factory() as db:
        ids = {u.username: u.id for u in (await db.execute(select(User))).scalars()}
        first, second = [await db.get(ReviewCard, (ids["alice"], uuid.UUID(s))) for s in steps[:2]]
        first.learned_at, first.due_at = now, None
        second.due_at = now - timedelta(minutes=1)
        db.add(RecallEntry(user_id=ids["bob"], pathway_id=pid, step_id=uuid.UUID(steps[2]), step_position=3,
                           step_title="x", text="not alice's", mark="got"))
        db.add(ReviewCard(user_id=ids["bob"], pathway_id=pid, step_id=uuid.UUID(steps[2]), box=1, due_at=now,
                          learned_at=None, last_mark="got"))
        await db.commit()

    async def listed():
        (row,) = (await env.client.get("/api/pathways/", headers=alice)).json()
        return row["skill"], row["recalled"], row["learned"], row["due"]

    assert await listed() == ("python", 2, 1, 1)
    await env.client.patch(f"/api/progress/pathways/{pid}", json={"review_enabled": False}, headers=alice)
    assert await listed() == ("python", 2, 1, 0)


async def test_track_makes_an_independent_copy(env):
    alice, bob = await _two_users(env)
    pid = await _built(env, headers=alice)
    assert (await env.client.post(f"/api/pathways/{pid}/track", headers=alice)).status_code == 409
    res = await env.client.post(f"/api/pathways/{pid}/track", headers=bob)
    assert res.status_code == 201, res.text
    copy = res.json()["id"]
    assert (await env.client.delete(f"/api/pathways/{pid}", headers=alice)).status_code == 204
    data = await _get(env, copy, bob)
    assert data["owned_by_me"] and data["source_pathway_id"] == pid
    assert len(data["steps"]) == 3 and data["books"]
    async with env.factory() as db:
        assert (await db.execute(select(func.count()).select_from(PathwayStep))).scalar() == 3


async def test_only_the_owner_may_delete(env):
    alice, bob = await _two_users(env)
    pid = await _built(env, headers=alice)
    assert (await env.client.delete(f"/api/pathways/{pid}", headers=bob)).status_code == 404
    assert (await env.client.delete(f"/api/pathways/{pid}")).status_code in (401, 403)
    assert (await env.client.delete(f"/api/pathways/{pid}", headers=alice)).status_code == 204
    assert (await env.client.get(f"/api/pathways/{pid}")).status_code == 404


async def test_unknown_pathway_is_404(env):
    assert (await env.client.get("/api/pathways/nope/stream")).status_code == 404


def test_httpx_does_not_log_request_urls():
    """Request URLs carry the YouTube API key."""
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING


async def test_what_the_learner_knows_is_saved_as_background(env):
    pid = await _built(env, "python, I know Excel")
    async with env.factory() as db:
        saved = await db.get(Pathway, pid)
    assert saved.kind == "anchored" and saved.skill == "python"
    assert saved.request["text"] == "python" and saved.request["background"] == "I know Excel"


async def test_the_outline_request_can_choose_a_course(env, monkeypatch):
    """No rule matches "scripting", so the request that would outline it is offered the courses."""
    asked = []

    async def reply(messages, **kwargs):
        asked.append(" ".join(m["content"] for m in messages))
        return {"course_id": "cs50p"}

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", reply)
    pid = await _built(env, "scripting, I know Excel")
    async with env.factory() as db:
        saved = await db.get(Pathway, pid)
    assert saved.kind == "anchored" and saved.status == "ready" and saved.course_id == "cs50p"
    assert saved.request["text"] == "scripting" and saved.request["background"] == "I know Excel"
    assert len(asked) == 1 and "cs50p: " in asked[0]
    assert (await _get(env, pid))["steps"]


async def test_an_ai_written_pathway_needs_three_requests(env, monkeypatch):
    """Counted at the provider, so nothing that reaches the model can slip past."""
    asked = []
    steps = [{"title": f"Topic {n}", "goal": "Paint", "hours": 3, "key_points": ["a", "b", "c"]}
             for n in range(1, 7)]
    replies = {"You plan self-study": with_topics({"title": "Watercolour", "steps": steps}),
               "You choose a video": {"videos": {str(n): 2 for n in range(1, 7)}},
               "You recommend real": {"books": []}}

    async def provider(messages, temperature, max_tokens):
        kind = next(k for k in replies if messages[0]["content"].startswith(k))
        asked.append(kind)
        return json.dumps(replies[kind]), "model", "groq"

    async def videos(skill, language, steps, client, db, key, **kwargs):
        found = [{"title": t, "url": f"https://www.youtube.com/watch?v={t}", "channel": "c"} for t in ("a", "b")]
        return Found([list(found) for _ in steps])

    monkeypatch.setitem(llm_tracker._PROVIDER_CALLS, "groq", provider)
    monkeypatch.setitem(llm_tracker._PROVIDER_CALLS, "ollama", provider)
    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", llm_tracker.tracked_llm_call_with_json_retry)
    monkeypatch.setattr(generated, "llm_propose_books", books.llm_propose_books)
    monkeypatch.setattr(generated, "step_videos", videos)
    monkeypatch.setattr(get_settings(), "youtube_api_key", "key")
    pid = await _built(env, "watercolour painting")
    assert asked == list(replies)
    saved = await _get(env, pid)
    assert saved["status"] == "ready"
    assert [[r["title"] for r in s["resources"] if r["kind"] == "video"] for s in saved["steps"]] == [["b"]] * 6


async def test_no_connection_is_held_while_the_outline_is_written(env, monkeypatch):
    """The outline call can wait on rate limits for a long time; the pool is small."""
    out, held = 0, []

    def took(*_):
        nonlocal out
        out += 1

    def gave_back(*_):
        nonlocal out
        out -= 1

    pool = env.factory.kw["bind"].sync_engine
    event.listen(pool, "checkout", took)
    event.listen(pool, "checkin", gave_back)
    outline = generated.tracked_llm_call_with_json_retry

    async def watch(messages, **kwargs):
        held.append(out)
        return await outline(messages, **kwargs)

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", watch)
    await _built(env, "watercolour")
    assert held == [0]


async def test_only_a_few_generated_pathways_build_at_once(env, monkeypatch):
    """Outlines are held until released, so nothing here depends on how fast the machine is."""
    asked = service.GENERATING_AT_ONCE + 3
    running, most, matched = 0, 0, 0
    release, all_queued = asyncio.Event(), asyncio.Event()
    outline, match = generated.tracked_llm_call_with_json_retry, service.match_request

    async def held(messages, **kwargs):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await release.wait()
        running -= 1
        return await outline(messages, **kwargs)

    async def counted(text, background, courses, choose):
        nonlocal matched
        result = await match(text, background, courses, choose)
        if choose is not None:  # the build's match; it goes on to wait its turn without pausing
            matched += 1
            if matched == asked:
                all_queued.set()
        return result

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", held)
    monkeypatch.setattr(service, "match_request", counted)
    for n in range(asked):
        await _create(env, f"watercolour {n}")
    await asyncio.wait_for(all_queued.wait(), 5)  # a hang fails here; the outcome doesn't turn on the time

    queued = set(service.tasks)
    anchored = await _create(env, "python")
    await asyncio.wait_for(asyncio.gather(*(service.tasks - queued)), 5)  # never queued
    assert (await env.client.get(f"/api/pathways/{anchored}")).json()["status"] == "ready"

    release.set()
    await _finish()
    assert most == service.GENERATING_AT_ONCE


async def test_a_failure_is_recorded_even_if_the_database_hiccups(env, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("boom")

    calls = 0

    def factory():
        nonlocal calls
        calls += 1
        if calls == 2:  # the first attempt to record the failure
            raise OSError("connection refused")
        return env.factory()

    monkeypatch.setattr(service, "_run", broken)
    monkeypatch.setattr(service, "session_factory", factory)
    monkeypatch.setattr(service, "FAIL_RETRY_S", 0)
    pid = await _built(env)
    saved = (await env.client.get(f"/api/pathways/{pid}")).json()
    assert saved["status"] == "failed" and saved["error"] == service.FAILED_MESSAGE


async def test_a_tracked_copy_does_not_carry_the_authors_background(env):
    alice, bob = await _two_users(env)
    pid = await _built(env, headers=alice)
    async with env.factory() as db:
        source = await db.get(Pathway, pid)
        source.request = {**source.request, "background": "I was laid off", "goal": "Get hired", "hours_per_week": 4}
        await db.commit()
    copy = (await env.client.post(f"/api/pathways/{pid}/track", headers=bob)).json()["id"]
    async with env.factory() as db:
        assert (await db.get(Pathway, copy)).request == {"text": (await db.get(Pathway, pid)).request["text"]}


async def test_the_list_counts_cards_due_by_the_end_of_the_learners_day(env):
    alice, _ = await _two_users(env)
    pid = await _built(env, headers=alice)
    step = (await _get(env, pid, alice))["steps"][0]["id"]
    await env.client.post(f"/api/progress/pathways/{pid}/steps/{step}/recall",
                          json={"text": "what I know", "mark": "got"}, headers=alice)
    now = datetime.now(timezone.utc)
    async with env.factory() as db:
        card = (await db.execute(select(ReviewCard))).scalar_one()
        card.due_at = now + timedelta(hours=2)
        await db.commit()

    async def due(**params):
        (row,) = (await env.client.get("/api/pathways/", params=params, headers=alice)).json()
        return row["due"]

    assert await due() == 0
    assert await due(by=(now + timedelta(hours=1)).isoformat()) == 0
    assert await due(by=(now + timedelta(hours=3)).isoformat()) == 1


async def test_a_used_up_day_is_what_the_building_page_says(env, monkeypatch):
    asked = []

    async def used_up(messages, **kwargs):
        asked.append(kwargs["call_type"])
        raise DailyLimitError()

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", used_up)
    pid = await _built(env, "watercolour painting")
    saved = await _get(env, pid)
    assert (saved["status"], saved["error"]) == ("failed", str(DailyLimitError()))
    assert asked == ["pathway_outline"]  # asking again would not help
    anchored = await _built(env, "python")
    assert (await _get(env, anchored))["status"] == "ready"


async def test_the_page_is_told_it_is_waiting_for_videos(env, monkeypatch):
    async def stopped(skill, language, steps, client, db, key, **kwargs):
        return Found([[] for _ in steps], RuntimeError("quota"))

    monkeypatch.setattr(generated, "step_videos", stopped)
    monkeypatch.setattr(get_settings(), "youtube_api_key", "key")
    waiting = await _built(env, "watercolour painting")
    assert (await _get(env, waiting))["videos_waiting"] is True
    assert (await _get(env, await _built(env, "python")))["videos_waiting"] is False


async def test_the_whole_course_on_video_is_the_pathways_own(env, monkeypatch):
    course = {"title": "All of watercolour", "url": "https://www.youtube.com/playlist?list=PL9", "channel": "c"}

    async def found(skill, language, steps, client, db, key, **kwargs):
        return Found([[] for _ in steps], None, course)

    monkeypatch.setattr(generated, "step_videos", found)
    monkeypatch.setattr(get_settings(), "youtube_api_key", "key")
    assert (await _get(env, await _built(env, "watercolour painting")))["video_course"] == course
    assert (await _get(env, await _built(env, "python")))["video_course"] is None


async def test_a_saved_book_is_read_with_each_author_once(env):
    pid = await _built(env, "python")
    async with env.factory() as db:
        await db.execute(update(PathwayBook).where(PathwayBook.pathway_id == pid)
                         .values(authors=["Peter Dayan", "Peter Dayan"]))
        await db.commit()
    assert {tuple(b["authors"]) for b in (await _get(env, pid))["books"]} == {("Peter Dayan",)}
