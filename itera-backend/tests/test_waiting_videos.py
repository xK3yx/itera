"""A pathway whose videos were cut short waits for them, and a job fills them in later."""
import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select

from app import jobs
from app.config import get_settings
from app.models.pathway import Pathway, PathwayStep
from app.models.progress import RecallEntry, ReviewCard, StepCheck
from app.models.user import User
from app.pathways import generated
from tests.conftest import with_topics
from tests.test_videos import COURSE, QUOTA, YouTube, listing, watch

pytestmark = pytest.mark.asyncio

SKILL = "data structures and algorithms"
NOW = datetime.now(timezone.utc)
READING = {"kind": "reading", "title": "r", "url": "https://r.example", "source": "Wikipedia"}
PRACTICE = {"kind": "practice", "title": "p", "url": "https://p.example", "source": "Exercism"}


@pytest.fixture(autouse=True)
def keyed(monkeypatch):
    monkeypatch.setattr(get_settings(), "youtube_api_key", "key")
    asked = []

    async def choose(messages, **kwargs):
        asked.append(" ".join(m["content"] for m in messages))
        return {"videos": {}}  # no answer for any step: the ranking stands

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", choose)
    return asked


def client(youtube):
    return httpx.AsyncClient(transport=httpx.MockTransport(youtube.handle))


def _step(position, title, resources):
    return PathwayStep(position=position, title=title, goal="g", hours=1, key_points=["a", "b", "c"],
                       resources=resources, problem_sets=[{"name": "do it", "task": True}])


async def _waiting(db, pid, age_days=0, skill=SKILL, waiting=True, steps=None, **extra):
    db.add(Pathway(
        id=pid, skill=skill, request={"text": skill}, kind="generated", title="t", status="ready",
        videos_waiting=waiting, created_at=NOW - timedelta(days=age_days), **extra,
        steps=steps if steps is not None else [_step(1, "Hash Tables", [READING, PRACTICE])]))
    await db.commit()


async def _resources(db, pid):
    db.expire_all()
    rows = await db.scalars(select(PathwayStep).where(PathwayStep.pathway_id == pid).order_by(PathwayStep.position))
    return [[r["url"] for r in s.resources] for s in rows]


async def _is_waiting(db, pid):
    return (await db.get(Pathway, pid, populate_existing=True)).videos_waiting


async def test_videos_are_added_only_where_there_are_none(db_session, keyed):
    user = User(email="a@b.c", username="a", hashed_password="x", tech_stack=[])
    db_session.add(user)
    await db_session.flush()
    kept = {"kind": "video", "title": "Mine", "url": "https://www.youtube.com/watch?v=mine", "source": "c"}
    await _waiting(db_session, "p1", owner_id=user.id, steps=[
        _step(1, "Hash Tables", [READING, PRACTICE]), _step(2, "Linked Lists", [READING, kept]),
        _step(3, "Sorting", [])])
    step = (await db_session.scalars(select(PathwayStep).where(PathwayStep.position == 1))).one()
    ids = dict(user_id=user.id, step_id=step.id, pathway_id="p1")
    db_session.add_all([
        StepCheck(**ids, done=[0]),
        RecallEntry(**ids, step_position=1, step_title="Hash Tables", text="hashing", mark="got"),
        ReviewCard(**ids, box=2, due_at=NOW, last_mark="got")])
    await db_session.commit()

    async with client(YouTube(COURSE)) as http:
        assert await jobs.fill_videos(db_session, http) == 2

    assert await _resources(db_session, "p1") == [
        [READING["url"], watch("v2"), PRACTICE["url"]],  # before the practice site, as at build time
        [READING["url"], kept["url"]],
        [watch("v3")]]
    assert not await _is_waiting(db_session, "p1")
    assert "Linked Lists" not in keyed[0] and "Hash Tables explained" in keyed[0] and len(keyed) == 1
    assert (await db_session.scalars(select(StepCheck.done))).one() == [0]
    assert (await db_session.scalars(select(RecallEntry.text))).one() == "hashing"
    assert (await db_session.scalars(select(ReviewCard.box))).one() == 2
    step = (await db_session.scalars(select(PathwayStep).where(PathwayStep.position == 1))).one()
    assert step.problem_sets == [{"name": "do it", "task": True}]


async def test_the_first_quota_error_stops_the_run(db_session):
    await _waiting(db_session, "old", age_days=2)
    await _waiting(db_session, "new", age_days=1, skill="juggling")
    youtube = YouTube(COURSE, fail={("search", 1): QUOTA})
    async with client(youtube) as http:
        await jobs.fill_videos(db_session, http)
    assert youtube.count("search") == 1
    assert await _is_waiting(db_session, "old") and await _is_waiting(db_session, "new")


async def test_oldest_first_and_at_most_ten(db_session):
    for n in range(12):
        await _waiting(db_session, f"p{n:02}", age_days=n)
    async with client(YouTube(COURSE)) as http:
        await jobs.fill_videos(db_session, http)
    assert [await _is_waiting(db_session, f"p{n:02}") for n in range(12)] == [True, True] + [False] * 10


async def test_another_error_leaves_it_waiting_and_goes_on(db_session):
    await _waiting(db_session, "old", age_days=2, skill="juggling")
    await _waiting(db_session, "new", age_days=1)
    youtube = YouTube(COURSE, fail={("search", 1): httpx.Response(500)})
    async with client(youtube) as http:
        await jobs.fill_videos(db_session, http)
    assert await _is_waiting(db_session, "old") and not await _is_waiting(db_session, "new")


async def test_a_search_that_finds_nothing_fitting_ends_the_wait(db_session):
    await _waiting(db_session, "p1", skill="juggling")
    async with client(YouTube({})) as http:
        assert await jobs.fill_videos(db_session, http) == 0
    assert await _resources(db_session, "p1") == [[READING["url"], PRACTICE["url"]]]
    assert not await _is_waiting(db_session, "p1")


async def test_only_waiting_pathways_are_touched(db_session):
    await _waiting(db_session, "p1", waiting=False)
    youtube = YouTube(COURSE)
    async with client(youtube) as http:
        assert await jobs.fill_videos(db_session, http) == 0
    assert youtube.calls == []


async def test_without_a_key_nothing_is_tried(db_session, monkeypatch):
    monkeypatch.setattr(get_settings(), "youtube_api_key", "")
    await _waiting(db_session, "p1")
    youtube = YouTube(COURSE)
    async with client(youtube) as http:
        assert await jobs.fill_videos(db_session, http) == 0
    assert youtube.calls == [] and await _is_waiting(db_session, "p1")


async def test_the_job_runs_at_startup_and_every_three_hours(monkeypatch):
    ran, slept = [], []

    async def daily():
        ran.append("daily")

    async def videos():
        ran.append("videos")

    async def nothing(*args):
        return 0

    async def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 9:
            raise asyncio.CancelledError

    monkeypatch.setattr(jobs, "run_once", daily)
    monkeypatch.setattr(jobs, "fill_waiting", videos)
    monkeypatch.setattr(jobs.service, "fail_interrupted", nothing)
    monkeypatch.setattr(jobs.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        await jobs.daily_loop()
    assert set(slept) == {3 * 3600}
    assert ran == ["daily", "videos"] + ["videos"] * 7 + ["daily", "videos"]


# ---------- Marking at build time ----------

PLAN = {"title": "t", "steps": [{"title": t, "goal": "g", "hours": 1, "key_points": ["a", "b", "c"]}
                                for t in ["Hash Tables", "Linked Lists", "Juggling", "Stilts", "Unicycles", "Plates"]]}


async def _build(db, monkeypatch, youtube):
    async def reply(messages, **kwargs):
        return with_topics(PLAN) if kwargs["call_type"] == "pathway_outline" else {"videos": {}}

    async def no_books(*args):
        return []

    async def on_step(position, step):
        pass

    def handler(request):
        return youtube.handle(request) if request.url.host == "www.googleapis.com" else httpx.Response(200, json={})

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", reply)
    monkeypatch.setattr(generated, "llm_propose_books", no_books)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        return await generated.build_generated(SKILL, {"text": SKILL}, [], {}, http, db, "key", on_step, platforms=[])


@pytest.mark.parametrize("youtube, waiting", [
    (YouTube(COURSE, fail={("search", 1): QUOTA}), True),
    (YouTube(COURSE, fail={("search", 1): httpx.Response(500)}), True),
    (YouTube({}), False),  # it worked, and nothing fitted
])
async def test_a_build_cut_short_waits(db_session, monkeypatch, youtube, waiting):
    youtube.calls.clear()
    draft = await _build(db_session, monkeypatch, youtube)
    assert draft.videos_waiting is waiting


async def test_a_build_with_a_video_on_every_step_does_not_wait(db_session, monkeypatch):
    course = {"PL1": ("Data Structures and Algorithms full course",
                      [(f"v{n}", f"{s['title']} explained") for n, s in enumerate(PLAN["steps"])])}
    draft = await _build(db_session, monkeypatch, YouTube(course, fail={("search", 2): QUOTA}))
    assert all(any("watch" in r["url"] for r in s.resources) for s in draft.steps)
    assert draft.videos_waiting is False


async def test_the_job_keeps_a_strong_video_the_model_turned_down(db_session, monkeypatch):
    async def none_fits(messages, **kwargs):
        return {"videos": {"1": 0, "2": 0}}

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", none_fits)
    course = {"PL1": ("Data Structures and Algorithms full course",
                      [("f", "6-7 Formulas and functions"), ("c", "Charts")])}
    await _waiting(db_session, "p1", steps=[_step(1, "Formulas and functions", []), _step(2, "Pie charts", [])])
    async with client(YouTube(course)) as http:
        assert await jobs.fill_videos(db_session, http) == 2
    assert await _resources(db_session, "p1") == [[watch("f")], [listing()]]  # nothing else to show on the second


# ---------- A step with nothing shows the whole playlist ----------

WHOLE = "the whole playlist"


def _whole(resources):
    return [r for r in resources if r.get("note") == WHOLE]


async def _build_with(db, monkeypatch, youtube, *, reading_for=(), request=None):
    """A build where the model turns down every video; `reading_for` names the steps with a reading."""
    async def readings(titles, step_title, client, db, lock=None):
        return [{**READING, "url": f"https://r.example/{step_title}"}] if step_title in reading_for else []

    async def alive(urls, client, db, lock=None):
        return {url: True for url in urls}

    async def reply(messages, **kwargs):
        if kwargs["call_type"] == "pathway_outline":
            return with_topics(PLAN)
        return {"videos": {str(n): 0 for n in range(1, 7)}}

    async def no_books(*args):
        return []

    saved = []

    async def on_step(position, step):
        pass

    async def on_videos(steps):
        saved.append([list(s.resources) for s in steps])

    monkeypatch.setattr(generated, "readings", readings)
    monkeypatch.setattr(generated, "verify_many", alive)
    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", reply)
    monkeypatch.setattr(generated, "llm_propose_books", no_books)
    async with httpx.AsyncClient(transport=httpx.MockTransport(youtube.handle)) as http:
        draft = await generated.build_generated(
            SKILL, request or {"text": SKILL}, [], {}, http, db, "key", on_step, platforms=[], on_videos=on_videos)
    return draft, saved


async def test_every_step_with_nothing_shows_the_playlist(db_session, monkeypatch):
    draft, saved = await _build_with(db_session, monkeypatch, YouTube(COURSE), reading_for={"Stilts"})
    by_title = {s.title: s.resources for s in draft.steps}
    assert by_title.pop("Stilts") == [{**READING, "url": "https://r.example/Stilts"}]
    assert by_title["Juggling"] == [{"kind": "video", "title": COURSE["PL1"][0], "url": listing(),
                                     "source": "ch-PL1", "note": WHOLE}]
    assert [r["url"] for r in by_title["Plates"]] == [listing()]
    assert saved and saved[0][2] == by_title["Juggling"]


async def test_no_playlist_that_passes_the_checks_leaves_the_step_empty(db_session, monkeypatch):
    java = {"PL1": ("Data Structures and Algorithms in Java", [("v", "Cooking")])}
    draft, _ = await _build_with(db_session, monkeypatch, YouTube(java),
                                 request={"text": SKILL, "background": "I know Python"})
    assert all(not s.resources for s in draft.steps)


async def test_a_build_cut_short_still_waits_with_the_playlist_shown(db_session, monkeypatch):
    course = {"PL1": ("Data Structures and Algorithms full course", [("v", "Cooking")])}
    draft, _ = await _build_with(db_session, monkeypatch, YouTube(course, fail={("search", 2): QUOTA}))
    assert all(_whole(s.resources) for s in draft.steps)
    assert draft.videos_waiting


async def test_the_job_shows_the_playlist_on_a_step_with_nothing(db_session, monkeypatch):
    async def none_fits(messages, **kwargs):
        return {"videos": {"1": 0, "2": 0, "3": 0}}

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", none_fits)
    await _waiting(db_session, "p1", steps=[
        _step(1, "Juggling", []), _step(2, "Stilts", [READING]), _step(3, "Plates", [PRACTICE])])
    youtube = YouTube({"PL1": ("Data Structures and Algorithms full course", [("v", "Cooking")])})
    async with client(youtube) as http:
        await jobs.fill_videos(db_session, http)
    first, second, third = await _resources(db_session, "p1")
    assert first == [listing()] and third == [listing(), PRACTICE["url"]]
    assert second == [READING["url"]]
    assert not await _is_waiting(db_session, "p1")


@pytest.mark.parametrize("video, shown", [("Hash Tables explained", watch("v")), ("Cooking", listing())])
async def test_the_job_swaps_the_playlist_only_for_a_video_of_the_step(db_session, video, shown):
    whole = {"kind": "video", "title": "All of it", "url": listing(), "source": "c", "note": WHOLE}
    await _waiting(db_session, "p1", steps=[_step(1, "Hash Tables", [whole])])
    youtube = YouTube({"PL1": ("Data Structures and Algorithms full course", [("v", video)])})
    async with client(youtube) as http:
        await jobs.fill_videos(db_session, http)
    assert await _resources(db_session, "p1") == [[shown]]


# ---------- The whole course on video ----------

COURSE_VIDEO = {"title": COURSE["PL1"][0], "url": listing(), "channel": "ch-PL1"}


async def test_a_build_keeps_the_best_playlist_for_the_whole_pathway(db_session, monkeypatch):
    draft = await _build(db_session, monkeypatch, YouTube(COURSE))
    assert draft.video_course == COURSE_VIDEO


async def test_a_build_cut_short_before_any_playlist_still_wants_one(db_session, monkeypatch):
    draft = await _build(db_session, monkeypatch, YouTube(COURSE, fail={("search", 1): QUOTA}))
    assert draft.videos_waiting and draft.video_course == {}


@pytest.mark.parametrize("before, after", [({}, COURSE_VIDEO), (None, None)], ids=["wanted", "built before"])
async def test_the_job_adds_the_course_only_to_a_pathway_that_wants_one(db_session, before, after):
    await _waiting(db_session, "p1", video_course=before)
    async with client(YouTube(COURSE)) as http:
        await jobs.fill_videos(db_session, http)
    assert (await db_session.get(Pathway, "p1", populate_existing=True)).video_course == after


async def test_the_job_searches_only_for_steps_without_a_video(db_session):
    kept = {"kind": "video", "title": "Mine", "url": "https://www.youtube.com/watch?v=mine", "source": "c"}
    await _waiting(db_session, "p1", skill="juggling", steps=[
        _step(1, "Stilts", [kept]), _step(2, "Plates", [])])
    youtube = YouTube({})
    async with client(youtube) as http:
        await jobs.fill_videos(db_session, http)
    assert [q.split()[0] for q in youtube.queries("video")] == ["Plates"]
