import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import jobs
from app.catalogue.sync import sync_catalogue
from app.main import app, lifespan, settings
from app.models.book_cache import BookCache
from app.models.link_check import LinkCheck
from app.models.pathway import Pathway, PathwayStep
from app.models.progress import StepCheck
from app.models.user import User
from app.pathways import service
from app.pathways.verify import verify_url

pytestmark = pytest.mark.asyncio

FIXTURE = Path(__file__).parent / "fixtures" / "catalogue_small.yaml"
COURSE_URL = "https://cs50.harvard.edu/python/"
NOW = datetime.now(timezone.utc)


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _pathway(pid, age_days=0, owner=None, status="ready", **extra):
    return Pathway(id=pid, owner_id=owner, skill="python", request={"text": "python"}, kind="anchored",
                   title="t", status=status, created_at=NOW - timedelta(days=age_days), **extra)


async def _ids(db):
    return set((await db.execute(select(Pathway.id))).scalars())


async def test_old_anonymous_pathways_expire(db_session):
    user = User(email="a@b.c", username="a", hashed_password="x", tech_stack=[])
    db_session.add(user)
    await db_session.flush()
    old = _pathway("old", age_days=91, steps=[PathwayStep(position=1, title="t", goal="g", hours=1)])
    db_session.add_all([old, _pathway("young", age_days=89), _pathway("owned", age_days=400, owner=user.id)])
    await db_session.commit()

    assert await jobs.expire_anonymous(db_session, NOW) == 1
    assert await _ids(db_session) == {"young", "owned"}
    assert (await db_session.execute(select(func.count()).select_from(PathwayStep))).scalar() == 0


def _resource(kind, url):
    return {"kind": kind, "title": kind, "url": url, "source": "s"}


async def _sweepable(db):
    await sync_catalogue(db, FIXTURE)
    db.add(_pathway("p1", course_id="cs50p", steps=[PathwayStep(
        position=1, title="t", goal="g", hours=1,
        resources=[_resource("lecture", "https://x.example/lecture"), _resource("video", "https://x.example/video"),
                   _resource("reading", "https://x.example/fine")],
        problem_sets=[{"name": "set", "url": "https://x.example/set"}],
    )], before_you_start=[{"course_id": "c", "title": "c", "url": "https://x.example/before"}],
        next_course={"course_id": "n", "title": "n", "url": "https://x.example/next"}))
    await db.commit()


async def _step(db):
    db.expire_all()
    return (await db.execute(select(PathwayStep))).scalar_one()


DEAD = ("lecture", "video", "set", "before", "next")


async def test_a_dead_whole_course_is_dropped(db_session):
    await _sweepable(db_session)
    pathway = await db_session.get(Pathway, "p1")
    pathway.video_course = {"title": "t", "url": "https://x.example/course", "channel": "c"}
    await db_session.commit()
    async with _client(lambda r: httpx.Response(404 if r.url.path == "/course" else 200)) as client:
        await jobs.sweep_links(db_session, client)
    assert (await db_session.get(Pathway, "p1", populate_existing=True)).video_course is None


async def test_dead_links_are_replaced_or_dropped(db_session):
    await _sweepable(db_session)
    async with _client(lambda r: httpx.Response(404 if r.url.path.strip("/") in DEAD else 200)) as client:
        assert await jobs.sweep_links(db_session, client) > 0

    step = await _step(db_session)
    assert [(r["kind"], r["url"], r.get("note")) for r in step.resources] == [
        ("lecture", COURSE_URL, "Unit page unavailable"),
        ("reading", "https://x.example/fine", None),
    ]
    assert step.problem_sets == []
    pathway = await db_session.get(Pathway, "p1", populate_existing=True)
    assert pathway.before_you_start == [] and pathway.next_course is None


async def test_ticks_stay_on_their_problem_sets_when_dead_ones_are_dropped(db_session):
    """Ticks are stored by number, so dropping a set must renumber them."""
    user = User(email="a@b.c", username="a", hashed_password="x", tech_stack=[])
    db_session.add(user)
    await db_session.commit()
    sets = [{"name": n, "url": f"https://x.example/{n}"} for n in ("gone", "b", "also-gone", "d")]
    db_session.add(_pathway("p1", owner=user.id, steps=[
        PathwayStep(position=1, title="t", goal="g", hours=1, problem_sets=sets)]))
    await db_session.commit()
    user_id = user.id
    step = await _step(db_session)
    db_session.add(StepCheck(user_id=user_id, step_id=step.id, pathway_id="p1", done=[1, 2, 3]))
    await db_session.commit()

    async with _client(lambda r: httpx.Response(404 if "gone" in r.url.path else 200)) as client:
        await jobs.sweep_links(db_session, client)

    step = await _step(db_session)
    done = (await db_session.execute(select(StepCheck.done))).scalar_one()
    assert [step.problem_sets[n]["name"] for n in done] == ["b", "d"]


async def test_fresh_checks_are_not_repeated(db_session):
    await _sweepable(db_session)
    async with _client(lambda r: httpx.Response(200)) as client:
        first = await jobs.sweep_links(db_session, client)
        assert first > 0
        assert await jobs.sweep_links(db_session, client) == 0


@pytest.mark.parametrize("failure", ["offline", 429, 503, 403])
async def test_an_unclear_failure_strips_nothing(db_session, failure):
    await _sweepable(db_session)

    def handler(request):
        if failure == "offline":
            raise httpx.ConnectError("no network", request=request)
        return httpx.Response(failure)

    async with _client(handler) as client:
        await jobs.sweep_links(db_session, client)
    step = await _step(db_session)
    assert len(step.resources) == 3 and step.problem_sets


@pytest.mark.parametrize("status, rechecked", [(None, True), (429, True), (503, True), (404, False)])
async def test_a_passing_failure_is_only_cached_for_an_hour(db_session, status, rechecked):
    url = "https://x.example/page"
    db_session.add(LinkCheck(url=url, ok=False, status=status, checked_at=NOW - timedelta(hours=2)))
    await db_session.commit()
    async with _client(lambda r: httpx.Response(200)) as client:
        assert await verify_url(url, client, db_session) is rechecked


async def test_books_are_warmed_for_every_course_with_readings(db_session):
    await sync_catalogue(db_session, FIXTURE)
    calls = []

    def handler(request):
        calls.append(request.url.params["title"])
        return httpx.Response(200, json={"docs": []})

    async with _client(handler) as client:
        assert await jobs.warm_books(db_session, client) == 1
        await jobs.warm_books(db_session, client)
    assert calls == ["Automate the Boring Stuff with Python"]
    assert (await db_session.execute(select(func.count()).select_from(BookCache))).scalar() == 1


async def test_one_failing_job_does_not_stop_the_others(db_session, monkeypatch):
    ran = []

    async def boom(*args):
        raise RuntimeError("x")

    async def fine(*args):
        ran.append(args)
        return 0

    monkeypatch.setattr(service, "session_factory", lambda: AsyncSession(db_session.bind))
    monkeypatch.setattr(jobs, "sweep_links", boom)
    monkeypatch.setattr(jobs, "warm_books", fine)
    monkeypatch.setattr(jobs, "expire_anonymous", fine)
    await jobs.run_once()
    assert len(ran) == 2


async def test_interrupted_builds_are_failed_at_startup(db_session):
    db_session.add_all([_pathway("half", status="building"), _pathway("done")])
    await db_session.commit()
    assert await service.fail_interrupted(db_session) == 1
    db_session.expire_all()
    assert (await db_session.get(Pathway, "half")).status == "failed"
    assert (await db_session.get(Pathway, "done")).status == "ready"


@pytest.mark.parametrize("enabled", [True, False])
async def test_the_app_starts_jobs_only_when_enabled(monkeypatch, enabled):
    started = asyncio.Event()

    async def fake_loop():
        started.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(jobs, "daily_loop", fake_loop)
    monkeypatch.setattr(settings, "run_jobs", enabled)
    async with lifespan(app):
        await asyncio.sleep(0)
        assert started.is_set() is enabled


async def test_a_hands_on_task_survives_the_link_sweep(db_session):
    task = {"name": "Photograph a friend by a window", "task": True}
    db_session.add(_pathway("p2", steps=[PathwayStep(
        position=1, title="t", goal="g", hours=1, problem_sets=[task],
        resources=[_resource("video", "https://x.example/video")])]))
    await db_session.commit()
    async with _client(lambda r: httpx.Response(404 if r.url.path == "/video" else 200)) as client:
        await jobs.sweep_links(db_session, client)

    step = await _step(db_session)
    assert step.resources == [] and step.problem_sets == [task]


async def test_the_sweep_keeps_what_it_checked_when_it_is_cut_off(db_session):
    """A host that sleeps restarts the process mid-sweep: the next one must not begin from zero."""
    links = [_resource("video", f"https://x.example/{n:03}") for n in range(120)]
    db_session.add(_pathway("p1", steps=[PathwayStep(position=1, title="t", goal="g", hours=1, resources=links)]))
    await db_session.commit()
    asked = []

    def handler(request):
        if len(asked) == 110:
            raise RuntimeError("the server went to sleep")
        asked.append(str(request.url))
        return httpx.Response(200)

    async with _client(handler) as client:
        with pytest.raises(RuntimeError):
            await jobs.sweep_links(db_session, client)
    await db_session.rollback()  # whatever was not committed is gone, as after a restart
    saved = (await db_session.execute(select(func.count()).select_from(LinkCheck))).scalar()
    assert saved == 100

    again = []
    async with _client(lambda r: again.append(str(r.url)) or httpx.Response(200)) as client:
        checked = await jobs.sweep_links(db_session, client)
    assert checked == len(again)
    assert set(again).isdisjoint(asked[:50])
