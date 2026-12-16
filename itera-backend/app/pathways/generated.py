"""A pathway outlined by the LLM, with every link verified."""
import asyncio
import ipaddress
import logging
import re
from contextlib import nullcontext
from typing import Awaitable, Callable
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalogue import Course, CourseUnit
from app.models.resource_cache import ResourceCache
from app.pathways.books import find_books, llm_propose_books
from app.pathways.drafts import BUDGET_SLACK, PathwayDraft, StepDraft, budget_note, budget_of
from app.pathways.formal_routes import committed_routes, formal_route_fields
from app.pathways.matcher import close_match, normalise_skill
from app.pathways.practice import committed_platforms, practice_for
from app.pathways.upsert import upsert
from app.pathways.verify import verify_many
from app.services.llm_tracker import tracked_llm_call_with_json_retry
from app.services.resource_search import (RULES_VERSION, find_youtube, languages_in, short_query,
                                          topic_language)

logger = logging.getLogger(__name__)

MIN_STEPS, MAX_STEPS = 6, 12
ATTEMPTS = 2
FILL_AT_ONCE = 3
VIDEO_TIMEOUT_S = 5.0  # a video is optional; the first step must appear within 10 s

# languages_in() needs "C programming"; these are the other ways a step title teaches C.
_BARE_C = re.compile(
    r"\b(?:[Ii]n|[Ff]or|[Ww]ith|[Uu]sing) C(?![\w+#'.-])|(?<![\w+#.-])C (?:pointers|memory|basics|syntax)\b"
)


class OutlineError(Exception):
    """No usable outline. The message is safe to show."""


class _Link(BaseModel):
    title: str
    url: str


class _Step(BaseModel):
    title: str = Field(min_length=1)
    goal: str = Field(min_length=1)
    hours: float = Field(gt=0, le=500)
    key_points: list[str] = Field(min_length=3)
    reading_links: list[_Link] = []

    @field_validator("key_points")
    @classmethod
    def _at_most_six(cls, value):
        return value[:6]

    @field_validator("reading_links", mode="before")
    @classmethod
    def _usable_links(cls, value):
        return [v for v in value or [] if isinstance(v, dict) and v.get("title") and v.get("url")][:2]


class _Outline(BaseModel):
    title: str = Field(min_length=1)
    steps: list[_Step] = Field(min_length=MIN_STEPS, max_length=MAX_STEPS)


def _named_languages(request: dict) -> set[str]:
    """Languages the learner named anywhere. Generous, since this only permits."""
    text = " ".join(str(request.get(k) or "") for k in ("text", "goal", "background"))
    found = languages_in(text)
    if re.search(r"\bC\b(?![+#-])", text):
        found.add("c")
    return found


def _drifting(steps: list[dict], allowed: set[str]) -> list[str]:
    """Step titles that teach a language outside the learner's stack. No stack named, no drift."""
    if not allowed:
        return []
    out = []
    for step in steps:
        named = languages_in(step["title"])
        if _BARE_C.search(step["title"]):
            named.add("c")
        if named - allowed:
            out.append(step["title"])
    return out


def _messages(skill: str, request: dict) -> list[dict]:
    lines = [f"Learning goal: {request.get('text') or skill}"]
    if request.get("goal"):
        lines.append(f"What they want it for: {request['goal']}")
    if request.get("background"):
        lines.append(f"Background (what they already know): {request['background']}")
        lines.append("Leave out what the background already covers; start where it ends.")
    budget = budget_of(request.get("weeks"), request.get("hours_per_week"))
    if budget:
        lines.append(f"Time available: {budget:g} hours in total. The step hours must add up to no more than that.")
    elif request.get("hours_per_week"):
        lines.append(f"Time available: {request['hours_per_week']} hours a week.")
    # Only say what applies: with no language or background, these rules made the model return no steps.
    stack = "Teach only programming languages the learner named. " if _named_languages(request) else ""
    return [
        {"role": "system", "content": (
            f"You plan self-study pathways. Return {MIN_STEPS} to {MAX_STEPS} ordered steps. {stack}"
            "For each step give up to 2 reading links to official documentation, open "
            "textbooks or open courseware that you are sure exist. Reply with JSON only: "
            '{"title": "...", "steps": [{"title": "...", "goal": "one line", "hours": 8, '
            '"key_points": ["3 to 6 short points"], "reading_links": [{"title": "...", "url": "https://..."}]}]}'
        )},
        {"role": "user", "content": "\n".join(lines)},
    ]


async def outline(skill: str, request: dict) -> dict:
    """{"title", "steps"}. One retry that states what was wrong, then OutlineError."""
    messages = _messages(skill, request)
    allowed = _named_languages(request)
    budget = budget_of(request.get("weeks"), request.get("hours_per_week"))
    best = None
    for attempt in range(ATTEMPTS):
        complaints = []
        try:
            reply = await tracked_llm_call_with_json_retry(
                messages, call_type="pathway_outline", max_tokens=4000, max_retries=0,
            )
            result = _Outline.model_validate(reply).model_dump()
        except ValidationError as e:
            complaints.append(f"it was not in the required shape ({e.errors()[0]['msg']}); "
                              f"give {MIN_STEPS} to {MAX_STEPS} steps with 3 to 6 key points each")
        except Exception as e:  # noqa: BLE001 - bad JSON or a provider error
            logger.warning("[Outline] attempt %d failed: %s", attempt + 1, type(e).__name__)
            complaints.append("it was not valid JSON")
        else:
            best = result
            drift = _drifting(result["steps"], allowed)
            if drift:
                complaints.append(f"these steps teach a language the learner did not name: {'; '.join(drift)}")
            total = sum(s["hours"] for s in result["steps"])
            if budget and total > budget * BUDGET_SLACK:
                complaints.append(f"the steps total {total:g} hours but only {budget:g} are available")
            if not complaints:
                return result
        if attempt + 1 < ATTEMPTS:
            messages = [*messages, {"role": "user", "content": (
                f"Your previous plan was rejected: {'. '.join(complaints)}. Send the whole plan again, corrected."
            )}]

    if best is None:
        raise OutlineError("The AI didn't return a usable plan. Try again in a minute.")
    drift = set(_drifting(best["steps"], allowed))
    best["steps"] = [s for s in best["steps"] if s["title"] not in drift]
    if len(best["steps"]) < MIN_STEPS:
        raise OutlineError("The AI kept planning in a different programming language. Try rewording your goal.")
    return best


def _is_public_https(url: str) -> bool:
    """The server fetches these, so an LLM must not be able to point it inside the network."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").rstrip(".")
        if parts.scheme != "https" or "." not in host or host.endswith((".local", ".internal", ".localhost")):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return True
    except ValueError:
        return False


def _has_words(text: str, phrase: str) -> bool:
    return f" {phrase} " in f" {text} "


def _catalogue_unit(step_title: str, skill: str, courses, units_by_course):
    title = normalise_skill(step_title)
    for course in sorted(courses, key=lambda c: (c.priority or 0, c.id)):
        if not any(_has_words(skill, normalise_skill(tag)) for tag in course.tags or []):
            continue
        for unit in units_by_course.get(course.id, []):
            if close_match(title, normalise_skill(unit.title)):
                return course, unit
    return None


async def _video(title: str, skill: str, client, db, yt_key: str, lock) -> list[dict]:
    """YouTube results for a step, cached so a topic only costs quota once."""
    language = topic_language(title, skill)
    query = short_query(f"{title} {skill}", language, max_words=6)
    key = f"{RULES_VERSION}:pathway:{query}"
    async with lock:
        cached = (await db.execute(
            select(ResourceCache.resources).where(ResourceCache.search_query == key)
        )).scalar_one_or_none()
    if cached is not None:
        return cached
    try:
        found = await asyncio.wait_for(find_youtube(client, yt_key, query, language), VIDEO_TIMEOUT_S)
    except Exception as e:  # noqa: BLE001 - quota or network; the message can hold the API key
        logger.warning("[Generated] YouTube lookup failed for '%s': %s", query, type(e).__name__)
        return []
    async with lock:
        await upsert(db, ResourceCache, [{"search_query": key, "resources": found}], "search_query")
        await db.commit()
    return found


async def fill_step(
    step: dict,
    skill: str,
    courses: list[Course],
    units_by_course: dict[str, list[CourseUnit]],
    client: httpx.AsyncClient,
    db: AsyncSession,
    yt_key: str | None,
    *,
    lock: asyncio.Lock | None = None,
    platforms: list[dict] | None = None,
) -> StepDraft:
    """Attach verified material to one outlined step."""
    lock = lock or nullcontext()
    skill_words = normalise_skill(skill)
    platforms = committed_platforms() if platforms is None else platforms

    resources, problem_sets = [], []
    unit_match = _catalogue_unit(step["title"], skill_words, courses, units_by_course)
    if unit_match:
        course, unit = unit_match
        resources.append({"kind": "lecture", "title": unit.title, "url": unit.url, "source": course.institution})
        problem_sets = list(unit.problem_sets or [])
    resources += [
        {"kind": "reading", "title": link["title"], "url": link["url"], "source": urlsplit(link["url"]).hostname}
        for link in step.get("reading_links", []) if _is_public_https(link["url"])
    ]
    videos = await _video(step["title"], skill, client, db, yt_key, lock) if yt_key else []
    text = f"{skill_words} {normalise_skill(step['title'])}"
    tags = [tag for p in platforms for tag in p["tags"] if _has_words(text, normalise_skill(tag))]
    practice = practice_for(tags, platforms)

    urls = [r["url"] for r in [*resources, *videos, *problem_sets, *practice]]
    alive = await verify_many(urls, client, db, lock=lock)
    async with lock:
        await db.commit()

    resources = [r for r in resources if alive[r["url"]]]
    video = next((v for v in videos if alive[v["url"]]), None)
    if video:
        resources.append({"kind": "video", "title": video["title"], "url": video["url"],
                          "source": video.get("channel") or "YouTube"})
    resources += [p for p in practice if alive[p["url"]]]
    return StepDraft(
        title=step["title"], goal=step["goal"], hours=step["hours"], key_points=list(step["key_points"]),
        resources=resources, problem_sets=[s for s in problem_sets if alive[s["url"]]],
    )


async def build_generated(
    skill: str,
    request: dict,
    courses: list[Course],
    units_by_course: dict[str, list[CourseUnit]],
    client: httpx.AsyncClient,
    db: AsyncSession,
    yt_key: str | None,
    on_step: Callable[[int, StepDraft], Awaitable[None]],
    *,
    platforms: list[dict] | None = None,
    lock: asyncio.Lock | None = None,
) -> PathwayDraft:
    """Outline, fill steps concurrently, and hand them to on_step in position order.

    on_step runs while no other database work does, so it may use the same session.
    """
    plan = await outline(skill, request)
    lock = lock or asyncio.Lock()
    limit = asyncio.Semaphore(FILL_AT_ONCE)

    async def fill(step):
        async with limit:
            return await fill_step(step, skill, courses, units_by_course, client, db, yt_key,
                                   lock=lock, platforms=platforms)

    tasks = [asyncio.create_task(fill(step)) for step in plan["steps"]]
    steps, seen = [], set()
    try:
        for position, task in enumerate(tasks, 1):
            draft = await task
            draft.resources = [r for r in draft.resources if r["url"] not in seen and not seen.add(r["url"])]
            draft.problem_sets = [s for s in draft.problem_sets if s["url"] not in seen and not seen.add(s["url"])]
            steps.append(draft)
            async with lock:
                await on_step(position, draft)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    books = await find_books(skill, [], client, db, llm_propose_books)
    return PathwayDraft(
        kind="generated", title=plan["title"], course_id=None, steps=steps, books=books,
        budget_note=budget_note(sum(s.hours for s in steps), request.get("weeks"), request.get("hours_per_week")),
        **formal_route_fields(skill, committed_routes()),
    )
