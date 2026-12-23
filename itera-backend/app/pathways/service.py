"""Create pathways, build them in the background, and report their progress."""
import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from weakref import WeakKeyDictionary

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import usage
from app.config import get_settings
from app.database import AsyncSessionLocal
from app.models.catalogue import Course
from app.models.pathway import Pathway, PathwayBook, PathwayStep, new_public_id
from app.pathways.anchored import build_anchored, place_books
from app.pathways.books import find_books, reading_cache_key, unique_authors
from app.pathways.drafts import PathwayDraft, StepDraft
from app.pathways.generated import OutlineError, build_generated
from app.pathways.matcher import match_request, normalise_skill, split_background
from app.pathways.stream import broadcaster
from app.schemas.pathways import PathwayRequest
from app.services.llm_client import DailyLimitError

logger = logging.getLogger(__name__)

session_factory = AsyncSessionLocal
tasks: set[asyncio.Task] = set()  # asyncio keeps only weak references to running tasks
HEARTBEAT_S = 15.0
# Generated builds call the LLM and YouTube; the rest wait their turn. Anchored builds never wait.
GENERATING_AT_ONCE = 3
FAIL_RETRY_S = 2.0
_generating: WeakKeyDictionary = WeakKeyDictionary()  # one semaphore per event loop
USER_AGENT = "Itera (learning pathway link checker)"
FAILED_MESSAGE = "Something went wrong while building this pathway. Try again."
INTERRUPTED_MESSAGE = "Itera restarted while building this pathway. Create it again."
BOOK_COLUMNS = ("work_key", "title", "authors", "year", "cover_id", "url")
STEP_FIELDS = ("position", "title", "goal", "hours", "key_points", "resources", "problem_sets", "book")


class NoGeneratorError(Exception):
    def __init__(self, skill: str):
        super().__init__(
            f'"{skill}" has no course in the catalogue, so AI has to write it, and none is set up. '
            "Put a free Groq key in GROQ_API_KEY in the .env file, then run: docker compose up -d"
        )


def new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers={"User-Agent": USER_AGENT})


async def llm_available() -> bool:
    """A Groq key, or an Ollama that has the model."""
    settings = get_settings()
    if settings.groq_api_key:
        return True
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{settings.ollama_base_url}/api/tags", timeout=1.0)
        pulled = {model["name"] for model in response.raise_for_status().json()["models"]}
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError):
        return False
    wanted = settings.ollama_model
    return (wanted if ":" in wanted else f"{wanted}:latest") in pulled


async def load_courses(db: AsyncSession) -> list[Course]:
    return list((await db.execute(select(Course).options(selectinload(Course.units)))).scalars())


async def create_pathway(db: AsyncSession, request: PathwayRequest, owner_id,
                         count_ai: Callable[[], Awaitable[dict | None]]) -> Pathway:
    """Save a "building" pathway and start the build. Raises NoGeneratorError before saving.

    `count_ai` counts a pathway the AI has to write, before anything is saved or asked."""
    match, text, _ = await match_request(request.text, request.background, await load_courses(db), None)
    if match.course_id is None and not await llm_available():
        raise NoGeneratorError(text)
    ticket = None if match.course_id else await count_ai()
    pathway = Pathway(
        id=new_public_id(), owner_id=owner_id, skill=normalise_skill(text) or text,
        request=request.model_dump(exclude_none=True), title=text, status="building",
        kind="anchored" if match.course_id else "generated", usage_hold=ticket,
    )
    try:
        db.add(pathway)
        await db.commit()  # the build reads it on another connection
    except Exception:
        await db.rollback()
        await usage.give_back(db, ticket)
        await db.commit()
        raise
    broadcaster.open(pathway.id)
    task = asyncio.create_task(_build(pathway.id))
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return pathway


# ---------- Building ----------

def step_payload(step) -> dict:
    return {"id": str(step.id), **{name: getattr(step, name) for name in STEP_FIELDS}}


def _shown_book(book: dict) -> dict:
    """Pathways and caches from before authors were listed once still hold the repeats."""
    return {**book, "authors": unique_authors(book["authors"] or [])}


def book_payload(book) -> dict:
    return _shown_book({name: getattr(book, name) for name in BOOK_COLUMNS})


def _step_row(pid: str, position: int, draft: StepDraft) -> PathwayStep:
    fields = asdict(draft)
    del fields["videos"], fields["task"]
    return PathwayStep(pathway_id=pid, position=position, **fields)


def _book_rows(pid: str, books: list[dict]) -> list[PathwayBook]:
    return [
        PathwayBook(pathway_id=pid, position=n, **{k: book.get(k) for k in BOOK_COLUMNS})
        for n, book in enumerate(books, 1)
    ]


def _books_event(books: list[dict], step_books: dict) -> dict:
    return {
        "type": "books",
        "books": [_shown_book({k: book.get(k) for k in BOOK_COLUMNS}) for book in books],
        "step_books": {str(position): book for position, book in step_books.items()},
    }


def _finish_fields(pathway: Pathway, draft: PathwayDraft) -> None:
    for name in ("kind", "title", "course_id", "before_you_start", "next_course", "budget_note",
                 "formal_route", "formal_route_collapsed", "videos_waiting",
                 "video_course"):
        setattr(pathway, name, getattr(draft, name))
    pathway.status = "ready"
    pathway.usage_hold = None  # built, so it stays counted


async def _build(pid: str) -> None:
    try:
        async with session_factory() as db, new_client() as client:
            await _run(db, client, pid)
    except Exception as e:  # noqa: BLE001 - whatever went wrong, the learner must be told
        logger.exception("[Pathway] build %s failed", pid)
        await _fail(pid, str(e) if isinstance(e, (OutlineError, DailyLimitError)) else FAILED_MESSAGE)
    finally:
        broadcaster.close(pid)


async def _run(db: AsyncSession, client: httpx.AsyncClient, pid: str) -> None:
    pathway = await db.get(Pathway, pid)
    request = pathway.request
    courses = await load_courses(db)
    await db.commit()  # hand the connection back: the LLM calls below can take minutes
    by_id = {c.id: c for c in courses}
    offered: list[Course] = []

    async def note_offered(skill: str, candidates: list[Course]) -> None:
        """No rule matched: the outline request is offered these, so matching costs no request of its own."""
        if not offered:
            offered.extend(candidates)

    asked = request["text"], request.get("background")
    match, text, background = await match_request(*asked, courses, note_offered)
    request = {**request, "text": text, **({"background": background} if background else {})}
    pathway.request, pathway.skill, pathway.title = request, normalise_skill(text) or text, text
    course_id = match.course_id

    if not course_id:
        async def on_step(position: int, step: StepDraft) -> None:
            row = _step_row(pid, position, step)
            db.add(row)
            await db.commit()
            rows.append(row)
            broadcaster.publish(pid, {"type": "step", "step": step_payload(row)})

        async def on_videos(steps: list[StepDraft]) -> None:
            # The page reads them when it refetches at "done"; its cards are already up.
            for row, step in zip(rows, steps):
                row.resources = list(step.resources)
            await db.commit()

        rows: list[PathwayStep] = []
        turns = _generating.setdefault(asyncio.get_running_loop(), asyncio.Semaphore(GENERATING_AT_ONCE))
        async with turns:
            draft = await build_generated(
                pathway.skill, request, courses, {c.id: c.units for c in courses}, client, db,
                get_settings().youtube_api_key or None, on_step, offered=offered, on_videos=on_videos,
            )
        course_id = draft.course_id
        if course_id:  # the outline named a course; what the learner knows goes with the background
            text, background = split_background(*asked)
            request = {**request, "text": text, **({"background": background} if background else {})}
            pathway.request, pathway.skill, pathway.title = request, normalise_skill(text) or text, text
        else:
            db.add_all(_book_rows(pid, draft.books))
            _finish_fields(pathway, draft)
            await db.commit()
            if draft.books:
                broadcaster.publish(pid, _books_event(draft.books, {}))

    if course_id:
        course = by_id[course_id]
        draft = await build_anchored(
            course, course.units, request.get("background"), by_id, client, db, skill=pathway.skill,
            weeks=request.get("weeks"), hours_per_week=request.get("hours_per_week"),
        )
        rows = [_step_row(pid, n, step) for n, step in enumerate(draft.steps, 1)]
        db.add_all(rows + _book_rows(pid, draft.books))
        _finish_fields(pathway, draft)
        await db.commit()
        for row in rows:
            broadcaster.publish(pid, {"type": "step", "step": step_payload(row)})
        if draft.pending_books:
            await _add_late_books(db, client, pid, course, rows)
        elif draft.books:
            step_books = {row.position: row.book for row in rows if row.book}
            broadcaster.publish(pid, _books_event(draft.books, step_books))
    broadcaster.publish(pid, {"type": "done"})


async def _add_late_books(db, client, pid: str, course: Course, rows: list[PathwayStep]) -> None:
    """The pathway is already ready; books are a bonus that must never fail it."""
    try:
        books = await find_books(course.title, course.readings, client, db, None,
                                 cache_key=reading_cache_key(course.id, course.readings))
        step_books = place_books(rows, books)
        for row in rows:
            if row.position in step_books:
                row.book = step_books[row.position]
        db.add_all(_book_rows(pid, books))
        await db.commit()
        if books:
            broadcaster.publish(pid, _books_event(books, step_books))
    except Exception:  # noqa: BLE001
        logger.exception("[Pathway] books for %s failed", pid)
        await db.rollback()


async def _give_back_holds(db: AsyncSession, ids: list[str]) -> None:
    """A build that failed doesn't count against the daily limit."""
    holds = await db.scalars(select(Pathway.usage_hold).where(Pathway.id.in_(ids)).with_for_update())
    for hold in holds:
        await usage.give_back(db, hold)


async def _fail(pid: str, message: str) -> None:
    """Never leave half a pathway behind, or one stuck "building"."""
    for attempt in (1, 2, 3):
        try:
            async with session_factory() as db:
                await db.execute(delete(PathwayStep).where(PathwayStep.pathway_id == pid))
                await db.execute(delete(PathwayBook).where(PathwayBook.pathway_id == pid))
                await _give_back_holds(db, [pid])
                await db.execute(update(Pathway).where(Pathway.id == pid)
                                 .values(status="failed", error=message, usage_hold=None))
                await db.commit()
            break
        except Exception:  # noqa: BLE001 - startup fails whatever is still "building"
            logger.exception("[Pathway] could not record that %s failed (attempt %d)", pid, attempt)
            await asyncio.sleep(FAIL_RETRY_S)
    broadcaster.publish(pid, {"type": "failed", "error": message})


async def fail_interrupted(db: AsyncSession) -> int:
    """At startup: builds that were running when the process stopped will never finish."""
    ids = list((await db.execute(select(Pathway.id).where(Pathway.status == "building"))).scalars())
    ids = [pid for pid in ids if not broadcaster.active(pid)]
    if ids:
        await db.execute(delete(PathwayStep).where(PathwayStep.pathway_id.in_(ids)))
        await _give_back_holds(db, ids)
        await db.execute(update(Pathway).where(Pathway.id.in_(ids))
                         .values(status="failed", error=INTERRUPTED_MESSAGE, usage_hold=None))
        await db.commit()
    return len(ids)


# ---------- Reading ----------

async def get_pathway(db: AsyncSession, pid: str) -> Pathway | None:
    query = (select(Pathway).where(Pathway.id == pid)
             .options(selectinload(Pathway.steps), selectinload(Pathway.books))
             .execution_options(populate_existing=True))
    return (await db.execute(query)).scalar_one_or_none()


async def event_stream(pid: str):
    """Saved steps, then live ones, until done or failed. Yields None as a heartbeat."""
    queue = broadcaster.subscribe(pid)  # before reading, so nothing falls in between
    sent_steps: set[int] = set()
    sent_books = False

    def unsent(event: dict) -> bool:
        nonlocal sent_books
        if event["type"] == "step":
            position = event["step"]["position"]
            if position in sent_steps:
                return False
            sent_steps.add(position)
        elif event["type"] == "books":
            if sent_books:
                return False
            sent_books = True
        return True

    async def saved():
        async with session_factory() as db:
            return await get_pathway(db, pid)

    try:
        pathway = await saved()
        for step in pathway.steps if pathway else []:
            event = {"type": "step", "step": step_payload(step)}
            if unsent(event):
                yield event
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), HEARTBEAT_S)
            except asyncio.TimeoutError:
                yield None
                continue
            if event is None:
                break
            if unsent(event):
                yield event
            if event["type"] in ("done", "failed"):
                return
        # Nothing is building (any more): answer from the database.
        pathway = await saved()
        if pathway is None:
            return
        if pathway.status != "ready":
            yield {"type": "failed", "error": pathway.error or INTERRUPTED_MESSAGE}
            return
        for step in pathway.steps:
            event = {"type": "step", "step": step_payload(step)}
            if unsent(event):
                yield event
        if pathway.books:
            event = _books_event([book_payload(b) for b in pathway.books],
                                 {s.position: s.book for s in pathway.steps if s.book})
            if unsent(event):
                yield event
        yield {"type": "done"}
    finally:
        broadcaster.unsubscribe(pid, queue)
