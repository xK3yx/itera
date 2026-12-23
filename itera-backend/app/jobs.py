"""Housekeeping inside the API process: daily, warm caches, re-check links and expire old pathways;
every few hours, add the videos pathways are waiting for."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models.catalogue import Course
from app.models.link_check import LinkCheck
from app.models.pathway import Pathway, PathwayBook, PathwayStep
from app.models.progress import StepCheck
from app.models.usage import SignInAttempt, UsageCount
from app.pathways import service
from app.pathways.anchored import FALLBACK_NOTE
from app.pathways.generated import add_missing_videos
from app.pathways.books import CACHE_FOR, find_books, reading_cache_key
from app.pathways.practice import committed_platforms
from app.pathways.verify import as_utc, is_transient, verify_many
from app.services.resource_search import QuotaError

logger = logging.getLogger(__name__)

DAY = timedelta(days=1)
# Refresh a day early, so nothing expires between two daily runs and slows a build down.
LINKS_REFRESH_AFTER = timedelta(days=6)
BOOKS_REFRESH_AFTER = CACHE_FOR - DAY
ANONYMOUS_LIFETIME = timedelta(days=90)
CHUNK = 500
# A host that sleeps restarts the process: what a sweep has checked is saved as it goes.
SAVE_LINKS_EVERY = 50
VIDEOS_EVERY = timedelta(hours=3)
VIDEOS_PER_RUN = 10


def _definitely_dead(ok: bool, status: int | None) -> bool:
    """Gone, not just unreachable or refusing us: 404, 410, or a soft-404 page."""
    return not ok and status is not None and (status in (404, 410) or 200 <= status < 300)


def _links_of(pathway: Pathway) -> list[str]:
    urls = [item["url"] for item in pathway.before_you_start or []]
    if pathway.next_course:
        urls.append(pathway.next_course["url"])
    if pathway.video_course:
        urls.append(pathway.video_course["url"])
    for step in pathway.steps:
        urls += [r["url"] for r in step.resources or []]
        urls += [s["url"] for s in step.problem_sets or [] if "url" in s]  # a hands-on task has no link
    return urls


async def _checks(db: AsyncSession, urls: list[str]) -> dict[str, tuple]:
    found = {}
    for start in range(0, len(urls), CHUNK):
        rows = await db.execute(
            select(LinkCheck.url, LinkCheck.ok, LinkCheck.status, LinkCheck.checked_at)
            .where(LinkCheck.url.in_(urls[start:start + CHUNK]))
        )
        found.update({url: (ok, status, checked_at) for url, ok, status, checked_at in rows})
    return found


def _repair(pathway: Pathway, dead: set[str], course: Course | None) -> dict:
    """The builder's rule: a dead lecture falls back to the course page, anything else goes.

    Returns {step id: {old problem-set number: new one}} for the steps that lost a problem set."""
    renumbered = {}
    for step in pathway.steps:
        resources = []
        for resource in step.resources or []:
            if resource["url"] not in dead:
                resources.append(resource)
            elif resource["kind"] == "lecture" and course and course.url not in dead:
                resources.append({**resource, "url": course.url, "note": FALLBACK_NOTE})
        if resources != step.resources:
            step.resources = resources
        kept = [(n, s) for n, s in enumerate(step.problem_sets or []) if s.get("url") not in dead]
        if len(kept) != len(step.problem_sets or []):
            step.problem_sets = [s for _, s in kept]
            renumbered[step.id] = {old: new for new, (old, _) in enumerate(kept)}
    before = [item for item in pathway.before_you_start or [] if item["url"] not in dead]
    if before != pathway.before_you_start:
        pathway.before_you_start = before
    if pathway.next_course and pathway.next_course["url"] in dead:
        pathway.next_course = None
    if pathway.video_course and pathway.video_course["url"] in dead:
        pathway.video_course = None
    return renumbered


async def _move_ticks(db: AsyncSession, renumbered: dict) -> None:
    """Ticks are stored by number, so they move with their problem sets."""
    if not renumbered:
        return
    rows = await db.scalars(select(StepCheck).where(StepCheck.step_id.in_(list(renumbered))).with_for_update())
    for row in rows:
        new = renumbered[row.step_id]
        row.done = [new[n] for n in row.done if n in new]


async def sweep_links(db: AsyncSession, client: httpx.AsyncClient) -> int:
    """Re-check stale links and repair ready pathways. Returns how many were checked."""
    courses = {c.id: c for c in await service.load_courses(db)}
    pathways = list((await db.execute(
        select(Pathway).where(Pathway.status == "ready").options(selectinload(Pathway.steps))
    )).scalars())

    urls = [p["url"] for p in committed_platforms()]
    for course in courses.values():
        urls.append(course.url)
        for unit in course.units:
            urls += [unit.url, *(s["url"] for s in unit.problem_sets or [])]
    for pathway in pathways:
        urls += _links_of(pathway)
    urls = list(dict.fromkeys(urls))

    now = datetime.now(timezone.utc)
    known = await _checks(db, urls)
    stale = [
        url for url in urls
        if url not in known
        or now - as_utc(known[url][2]) >= LINKS_REFRESH_AFTER
        or (not known[url][0] and is_transient(known[url][1]))
    ]
    if stale:
        for start in range(0, len(stale), SAVE_LINKS_EVERY):
            await verify_many(stale[start:start + SAVE_LINKS_EVERY], client, db, max_age=timedelta(0))
            await db.commit()
        known = await _checks(db, urls)

    dead = {url for url, (ok, status, _) in known.items() if _definitely_dead(ok, status)}
    if dead:
        renumbered = {}
        for pathway in pathways:
            renumbered.update(_repair(pathway, dead, courses.get(pathway.course_id)))
        await _move_ticks(db, renumbered)
        await db.commit()
    return len(stale)


async def expire_anonymous(db: AsyncSession, now: datetime) -> int:
    """Delete pathways nobody claimed within 90 days."""
    ids = list((await db.execute(select(Pathway.id).where(
        Pathway.owner_id.is_(None), Pathway.created_at < now - ANONYMOUS_LIFETIME
    ))).scalars())
    for model, column in ((PathwayStep, PathwayStep.pathway_id), (PathwayBook, PathwayBook.pathway_id),
                          (Pathway, Pathway.id)):
        if ids:
            await db.execute(delete(model).where(column.in_(ids)))
    await db.commit()
    return len(ids)


async def prune_usage(db: AsyncSession, now: datetime) -> int:
    """Counts and failed sign-ins are kept for two days."""
    done = await db.execute(delete(UsageCount).where(UsageCount.day < now.date() - DAY))
    tried = await db.execute(delete(SignInAttempt).where(SignInAttempt.window_start < now - 2 * DAY))
    await db.commit()
    return done.rowcount + tried.rowcount


async def warm_books(db: AsyncSession, client: httpx.AsyncClient) -> int:
    """Look up every catalogue reading ahead of time, one course at a time to be kind to Open Library."""
    courses = [c for c in await service.load_courses(db) if c.readings]
    for course in courses:
        await find_books(course.title, course.readings, client, db, None,
                         cache_key=reading_cache_key(course.id, course.readings), max_age=BOOKS_REFRESH_AFTER)
        await db.commit()
    return len(courses)


async def fill_videos(db: AsyncSession, client: httpx.AsyncClient) -> int:
    """Waiting pathways, oldest first, until one finds the day's quota spent. Returns the steps given a video."""
    key = get_settings().youtube_api_key
    if not key:
        return 0
    ids = list((await db.scalars(
        select(Pathway.id).where(Pathway.videos_waiting, Pathway.status == "ready")
        .order_by(Pathway.created_at, Pathway.id).limit(VIDEOS_PER_RUN))))
    added = 0
    for pid in ids:
        try:
            count, stopped = await add_missing_videos(db, client, pid, key)
        except Exception:  # noqa: BLE001 - deleted meanwhile, say: the others still get theirs
            logger.exception("[Jobs] videos for %s failed", pid)
            await db.rollback()
            continue
        added += count
        if isinstance(stopped, QuotaError):
            break
    return added


async def _run_job(name: str, job) -> None:
    try:
        async with service.session_factory() as db, service.new_client() as client:
            logger.info("[Jobs] %s: %s", name, await job(db, client))
    except Exception:  # noqa: BLE001 - try again tomorrow
        logger.exception("[Jobs] %s failed", name)


async def run_once() -> None:
    # Books and links first and together: anchored builds wait on both.
    await asyncio.gather(
        _run_job("books warmed", lambda db, client: warm_books(db, client)),
        _run_job("links checked", lambda db, client: sweep_links(db, client)),
    )
    await _run_job("pathways expired", lambda db, _: expire_anonymous(db, datetime.now(timezone.utc)))
    await _run_job("usage counts deleted", lambda db, _: prune_usage(db, datetime.now(timezone.utc)))


async def fill_waiting() -> None:
    await _run_job("videos added", fill_videos)


async def daily_loop() -> None:
    try:
        async with service.session_factory() as db:
            await service.fail_interrupted(db)
    except Exception:  # noqa: BLE001
        logger.exception("[Jobs] could not tidy interrupted builds")
    rounds = 0
    while True:  # one after the other, so two jobs never write the same steps
        if rounds % (DAY // VIDEOS_EVERY) == 0:
            await run_once()
        await fill_waiting()
        rounds += 1
        await asyncio.sleep(VIDEOS_EVERY.total_seconds())
