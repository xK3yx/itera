"""A pathway outlined by the LLM, with every link verified."""
import asyncio
import logging
import math
import os
import re
from typing import Awaitable, Callable

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator
from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.catalogue import Course, CourseUnit
from app.models.pathway import Pathway
from app.pathways.books import find_books, llm_propose_books
from app.pathways.drafts import BUDGET_SLACK, PathwayDraft, StepDraft, budget_note, budget_of
from app.pathways.formal_routes import committed_routes, formal_route_fields, match_formal_route
from app.pathways.matcher import close_match, normalise_skill
from app.pathways.practice import committed_platforms, practice_for
from app.pathways.verify import verify_many
from app.pathways.videos import names_the_step, step_videos
from app.pathways.wikipedia import readings
from app.services.llm_client import DailyLimitError
from app.services.llm_tracker import tracked_llm_call_with_json_retry
from app.services.resource_search import LANGUAGES, keywords, languages_in, topic_language
from app.spelling import same_spelling

logger = logging.getLogger(__name__)

MIN_STEPS, MAX_STEPS = 6, 12
MIN_TOPICS, MAX_TOPICS = 6, 12
ATTEMPTS = 2
FILL_AT_ONCE = 3
CHOOSE_TIMEOUT_S = 30.0  # no card waits for it; long enough to sit out a per-minute limit
TASK_MAX = 160
WHOLE_PLAYLIST = "the whole playlist"  # the note on one shown because a step had nothing else

# languages_in() needs "C programming"; these are the other ways a step title teaches C.
_BARE_C = re.compile(
    r"\b(?:[Ii]n|[Ff]or|[Ww]ith|[Uu]sing) C(?![\w+#'.-])|(?<![\w+#.-])C (?:pointers|memory|basics|syntax)\b"
)


# The model likes to label its own work "Self-Study Pathway"; the learner asked for the subject.
_SELF = re.compile(r"\bself[\s\-\u2011\u2013]?(?:study|paced|guided|directed|taught)\b", re.I)
_PATH = r"(?:learning\s+)?(?:pathway|path|plan|roadmap|guide)\b"
_EDGES = re.compile(rf"^\W*{_PATH}(?:\s*[:\-\u2013\u2014]|\s+(?:for|to|in)\b)?|[\s:\-\u2013\u2014]*\b{_PATH}\W*$", re.I)


def _plain_title(title: str, skill: str) -> str:
    if not _SELF.search(title):
        return title
    plain = _EDGES.sub("", _SELF.sub("", title).strip()).strip(" :-\u2013\u2014")
    return " ".join(plain.split()) or skill[:1].upper() + skill[1:]


class OutlineError(Exception):
    """No usable outline. The message is safe to show."""


class _Step(BaseModel):
    title: str = Field(min_length=1)
    goal: str = Field(min_length=1)
    hours: float = Field(gt=0, le=500)
    key_points: list[str] = Field(min_length=3)
    reading_titles: list[str] = []
    task: str = ""

    @field_validator("task", mode="before")
    @classmethod
    def _short_task(cls, value):
        """Optional: a bad one is left out, a long one cut at a word, neither fails the plan."""
        task = value.strip() if isinstance(value, str) else ""
        if len(task) <= TASK_MAX:
            return task
        return task[:TASK_MAX].rsplit(" ", 1)[0].rstrip(" ,;:.") + "\u2026"

    @field_validator("key_points")
    @classmethod
    def _at_most_six(cls, value):
        return value[:6]

    @field_validator("reading_titles", mode="before")
    @classmethod
    def _titles_only(cls, value):
        """Model-written addresses are thrown away: links come only from lookups."""
        titles = [v.strip() for v in value or [] if isinstance(v, str)] if isinstance(value, list) else []
        return [t for t in titles if t and "://" not in t and not t.lower().startswith("www.")][:2]


class _Outline(BaseModel):
    title: str = Field(min_length=1)
    core_topics: list[str] = []
    steps: list[_Step] = Field(min_length=MIN_STEPS, max_length=MAX_STEPS)
    coverage: list[dict] = []

    # A muddled topic list is asked for again, like a missing one: it never fails the plan.
    @field_validator("core_topics", mode="before")
    @classmethod
    def _topics(cls, value):
        names = [v.strip() for v in value if isinstance(v, str)] if isinstance(value, list) else []
        return [n for n in names if n][:MAX_TOPICS]

    @field_validator("coverage", mode="before")
    @classmethod
    def _entries(cls, value):
        return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _same_word(word: str, other: str) -> bool:
    """"sorting" and "sort", "recursion" and "recursive", "color" and "colour"."""
    stem, short = len(os.path.commonprefix([word, other])), min(len(word), len(other))
    return word == other or (short >= 4 and stem >= max(4, short - 3)) or fuzz.ratio(word, other) >= 85


def _mentions(text: str, topic: str, skill: str) -> bool:
    """Whether the text names the topic: half of the words that set it apart from the rest of the subject."""
    words = keywords(topic) - keywords(skill) or keywords(topic)
    if not words:  # "I/O"
        return topic.lower() in text.lower()
    there = keywords(text)
    return sum(any(_same_word(w, o) for o in there) for w in words) >= math.ceil(len(words) / 2)


def _uncovered(plan: dict, skill: str) -> list[str]:
    """Core topics that no step is given for, or whose step doesn't name them."""
    given: dict[str, list] = {}
    for entry in plan["coverage"]:
        given.setdefault(str(entry.get("topic", "")).strip().lower(), []).append(entry.get("step"))
    texts = [" ".join([s["title"], s["goal"], *s["key_points"]]) for s in plan["steps"]]
    return [
        topic for topic in plan["core_topics"]
        if not any(type(n) is int and 0 < n <= len(texts) and _mentions(texts[n - 1], topic, skill)
                   for n in given.get(topic.lower(), []))
    ]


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
    return [step["title"] for step in steps if _title_languages(step["title"]) - allowed]


def _title_languages(title: str) -> set[str]:
    return languages_in(title) | ({"c"} if _BARE_C.search(title) else set())


def _fits(title: str, languages: set[str]) -> bool:
    """False for a video or book whose title names only languages the learner didn't."""
    named = _title_languages(title)
    return not languages or not named or bool(named & languages)


_HANDS_ON = (
    f'Give each step one concrete "task", at most {TASK_MAX} characters, that they can do at home '
    "with what they have. Never set a task that is unsafe to do untrained (clinical, electrical and "
    "the like): give a paper or observation task instead. "
)
# For a skill whose formal route is gated, always or for some of the work, the model isn't left to judge what is safe: it never hears of hands-on work.
_ON_PAPER = (
    f'Give each step one concrete "task", at most {TASK_MAX} characters. Every task is reading, observation '
    "or paper work only. Never ask them to measure or treat a body or to touch wiring, not even a simulated one. "
)


def _messages(skill: str, request: dict, courses=()) -> list[dict]:
    lines = [f"Learning goal: {request.get('text') or skill}"]
    if request.get("goal"):
        lines.append(f"What they want it for: {request['goal']}")
    if request.get("background"):
        lines.append(f"Background (what they already know): {request['background']}")
        lines.append("Leave out what the background already covers; start where it ends.")
        lines.append("If the background says they lack something this subject needs, the first step teaches the "
                     "minimum of it in plain words, before anything builds on it.")
    budget = budget_of(request.get("weeks"), request.get("hours_per_week"))
    if budget:
        lines.append(f"Time available: {budget:g} hours in total. The step hours must add up to no more than that.")
    elif request.get("hours_per_week"):
        lines.append(f"Time available: {request['hours_per_week']} hours a week.")
    route = match_formal_route(skill, committed_routes())  # gated: True, "sometimes" or False
    # Only say what applies: with no language or background, these rules made the model return no steps.
    stack = "Teach only programming languages the learner named. " if _named_languages(request) else ""
    if request.get("background"):
        stack += ("Respect the equipment their background mentions: if a step needs something they didn't "
                  "mention, its goal says so and gives an option with what they have. ")
    offer = ""
    if courses:
        listing = "\n".join(f"- {c.id}: {c.title} (topics: {', '.join(c.tags or [])})" for c in courses)
        offer = (
            "\nBefore planning, check these university courses. If the main subject of one IS the learning goal "
            "itself, reply only {\"course_id\": \"<its id>\"} and no plan. A course that only includes the goal, "
            "teaches a tool or one part of it, or suits what they want it for, is not a match: when in doubt, "
            f"write the plan.\n{listing}"
        )
    return [
        {"role": "system", "content": (
            f"You plan self-study pathways. Return {MIN_STEPS} to {MAX_STEPS} ordered steps. {stack}"
            "Cover the core topics a standard introductory course on this subject teaches, within the time available, "
            "and combine smaller topics before leaving one out. "
            f'First list those {MIN_TOPICS} to {MAX_TOPICS} topics in "core_topics", in a few words each, as the '
            "course's syllabus would, before thinking about the time available: name each main thing it teaches, "
            "not only broad areas. Then write the steps; when time is short, put several topics in one step. Then "
            'in "coverage" give every topic in core_topics, none left out, the number of the step that teaches it; '
            "that step's title, goal or key points must name the topic in the same words. "
            "For each step give up to 2 short titles of encyclopedia articles about its topic. "
            "The title is a plain name for what they will learn, without words like \"Self-Study Pathway\". "
            f"{_ON_PAPER if route and route.gated else _HANDS_ON}"
            "Do not write any web addresses. Reply with JSON only: "
            '{"title": "...", "core_topics": ["topic"], "steps": [{"title": "...", "goal": "one line", "hours": 8, '
            '"key_points": ["3 to 6 short points"], "reading_titles": ["Article title"], '
            '"task": "one thing to do"}], "coverage": [{"topic": "topic", "step": 1}]}'
            f"{offer}"
        )},
        {"role": "user", "content": "\n".join(lines)},
    ]


async def outline(skill: str, request: dict, courses=()) -> dict:
    """{"title", "steps"}, or {"course_id"} for one of `courses` that teaches exactly this.

    One retry that states what was wrong, then OutlineError."""
    messages = _messages(skill, request, courses)
    offered = {c.id for c in courses}
    allowed = _named_languages(request)
    budget = budget_of(request.get("weeks"), request.get("hours_per_week"))
    best = None
    for attempt in range(ATTEMPTS):
        complaints = []
        try:
            reply = await tracked_llm_call_with_json_retry(
                messages, call_type="pathway_outline", temperature=0, max_tokens=4500, max_retries=0,
            )
            chosen = reply.get("course_id") if isinstance(reply, dict) else None
            if isinstance(chosen, str) and chosen in offered:
                return {"course_id": chosen}
            result = _Outline.model_validate(reply).model_dump()
            result["title"] = _plain_title(result["title"], skill)
        except ValidationError as e:
            complaints.append(f"it was not in the required shape ({e.errors()[0]['msg']}); "
                              f"give {MIN_STEPS} to {MAX_STEPS} steps with 3 to 6 key points each")
        except DailyLimitError:
            raise  # asking again would not help
        except Exception as e:  # noqa: BLE001 - bad JSON or a provider error
            logger.warning("[Outline] attempt %d failed: %s", attempt + 1, type(e).__name__)
            complaints.append("it was not valid JSON")
        else:
            topics_missing = _uncovered(result, skill)
            if len(result["core_topics"]) < MIN_TOPICS:
                complaints.append(f"core_topics must list {MIN_TOPICS} to {MAX_TOPICS} topics")
            if topics_missing:
                complaints.append("these core topics are not named by the step given for them: "
                                  f"{'; '.join(topics_missing)}. Name each in that step's title, goal or key points, "
                                  "combining topics where time is short")
            del result["core_topics"], result["coverage"]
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


def _has_words(text: str, phrase: str) -> bool:
    return f" {same_spelling(phrase)} " in f" {same_spelling(text)} "


def _catalogue_unit(step_title: str, skill: str, courses, units_by_course):
    title = normalise_skill(step_title)
    for course in sorted(courses, key=lambda c: (c.priority or 0, c.id)):
        if not any(_has_words(skill, normalise_skill(tag)) for tag in course.tags or []):
            continue
        for unit in units_by_course.get(course.id, []):
            if close_match(title, normalise_skill(unit.title)):
                return course, unit
    return None


_CHOOSE = (
    "You choose a video for each step of one study pathway. For each step you are given its number, title and goal, "
    "and candidate videos by title and channel. Pick the one that teaches that step's topic to this learner. Music, "
    "another subject, or a video that only shares a word with the step does not fit. If none of a step's videos "
    'fits, answer 0 for it. Reply with JSON only, with every step number: {"videos": {"1": number, "2": number}}'
)


async def _choose_videos(steps: list[StepDraft], languages: set[str], skill: str) -> None:
    """One request for the whole pathway: each step keeps the model's pick. For 0 it keeps nothing, unless
    its best-ranked video plainly names the step.

    A step the model doesn't answer properly keeps its ranked list, and so do all when the request fails."""
    lines = [f"The learner's programming language: {', '.join(sorted(languages))}"] if languages else []
    for number, step in enumerate(steps, 1):
        if step.videos:
            lines += [f"Step {number}: {step.title}", f"Goal: {step.goal}",
                      *(f"{n}. {v['title']} (channel: {v['source']})" for n, v in enumerate(step.videos, 1))]
    if not any(step.videos for step in steps):
        return
    try:
        reply = await asyncio.wait_for(tracked_llm_call_with_json_retry(
            [{"role": "system", "content": _CHOOSE}, {"role": "user", "content": "\n".join(lines)}],
            call_type="video_choice", temperature=0, max_tokens=600, max_retries=0,
        ), CHOOSE_TIMEOUT_S)
        picks = dict(reply["videos"])
    except Exception as e:  # noqa: BLE001 - the ranking still stands
        logger.warning("[Generated] video choice failed: %s", type(e).__name__)
        return
    for number, step in enumerate(steps, 1):
        pick = picks.get(str(number))
        if type(pick) is int and 0 <= pick <= len(step.videos):
            if pick:
                step.videos = step.videos[pick - 1:pick]
            else:
                step.videos = [v for v in step.videos[:1] if names_the_step(step.title, skill, v["title"])]


async def fill_step(
    step: dict,
    skill: str,
    courses: list[Course],
    units_by_course: dict[str, list[CourseUnit]],
    client: httpx.AsyncClient,
    db: AsyncSession,
    *,
    lock: asyncio.Lock | None = None,
    platforms: list[dict] | None = None,
) -> StepDraft:
    """Attach verified material to one outlined step."""
    lock = lock or asyncio.Lock()  # the reading lookups run at once and share the session
    skill_words = normalise_skill(skill)
    platforms = committed_platforms() if platforms is None else platforms

    resources, problem_sets = [], []
    unit_match = _catalogue_unit(step["title"], skill_words, courses, units_by_course)
    if unit_match:
        course, unit = unit_match
        resources.append({"kind": "lecture", "title": unit.title, "url": unit.url, "source": course.institution})
        problem_sets = list(unit.problem_sets or [])
    resources += await readings(step.get("reading_titles", []), step["title"], client, db, lock=lock)
    text = f"{skill_words} {normalise_skill(step['title'])}"
    tags = [tag for p in platforms for tag in p["tags"] if _has_words(text, normalise_skill(tag))]
    practice = practice_for(tags, platforms)

    urls = [r["url"] for r in [*resources, *problem_sets, *practice]]
    alive = await verify_many(urls, client, db, lock=lock)
    async with lock:
        await db.commit()

    resources = [r for r in resources if alive[r["url"]]]
    resources += [p for p in practice if alive[p["url"]]]
    return StepDraft(
        title=step["title"], goal=step["goal"], hours=step["hours"], key_points=list(step["key_points"]),
        resources=resources, problem_sets=[s for s in problem_sets if alive[s["url"]]],
        task=step.get("task", ""),
    )


def _add_task(draft: StepDraft) -> None:
    """The outline's hands-on task, for a step with no problem sets. It is ticked like one."""
    if draft.task and not draft.problem_sets:
        draft.problem_sets = [{"name": draft.task, "task": True}]


def video_resources(candidates: list[dict]) -> list[dict]:
    return [{"kind": "video", "title": v["title"], "url": v["url"], "source": v.get("channel") or "YouTube"}
            for v in candidates]


def _has_video(resources: list[dict]) -> bool:
    return any(r["kind"] == "video" for r in resources)


def _needs_video(resources: list[dict]) -> bool:
    """No video of its own: none at all, or only the whole playlist standing in."""
    return not any(r["kind"] == "video" and r.get("note") != WHOLE_PLAYLIST for r in resources)


def _search_language(skill: str, languages: set[str]) -> str | None:
    """The programming language to search with: the skill's own, else the learner's."""
    return topic_language(skill) or next((name for name in LANGUAGES if name in languages), None)


def _insert_watching(draft: StepDraft, resource: dict) -> None:
    """Before the practice sites, which come last."""
    at = next((n for n, r in enumerate(draft.resources) if r["kind"] == "practice"), len(draft.resources))
    draft.resources.insert(at, resource)


def _show_playlist(draft: StepDraft, playlist: dict | None) -> bool:
    """The whole playlist, on a step with nothing to watch or read. Any number of steps may show it."""
    if not playlist or any(r["kind"] in ("video", "lecture", "reading") for r in draft.resources):
        return False
    _insert_watching(draft, {**video_resources([playlist])[0], "note": WHOLE_PLAYLIST})
    return True


def _add_video(draft: StepDraft, used: set[str]) -> None:
    """The best one no earlier step shows; the best one again rather than none."""
    if not draft.videos:
        return
    video = next((v for v in draft.videos if v["url"] not in used), draft.videos[0])
    used.add(video["url"])
    _insert_watching(draft, video)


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
    offered: list[Course] = (),
    on_videos: Callable[[list[StepDraft]], Awaitable[None]] | None = None,
) -> PathwayDraft:
    """Outline, fill steps concurrently, and hand them to on_step in position order.

    The videos are searched for meanwhile, chosen for all steps together once the last is out, then handed
    to on_videos. When the
    outline names one of `offered` instead, the draft is only that course's id, for the caller to build.
    on_step and on_videos run while no other database work does, so they may use the same session.
    """
    plan = await outline(skill, request, offered)
    if "course_id" in plan:
        return PathwayDraft(kind="anchored", title="", course_id=plan["course_id"], steps=[])
    lock = lock or asyncio.Lock()
    limit = asyncio.Semaphore(FILL_AT_ONCE)
    languages = _named_languages(request)
    outlined = [StepDraft(s["title"], s["goal"], s["hours"], list(s["key_points"])) for s in plan["steps"]]
    search = None
    if yt_key:
        search = asyncio.create_task(step_videos(skill, _search_language(skill, languages), outlined, client, db, yt_key,
                                                 allowed=lambda title: _fits(title, languages), lock=lock))

    async def fill(step):
        async with limit:
            return await fill_step(step, skill, courses, units_by_course, client, db,
                                   lock=lock, platforms=platforms)

    tasks = [asyncio.create_task(fill(step)) for step in plan["steps"]]
    steps, seen = [], set()
    try:
        for position, task in enumerate(tasks, 1):
            draft = await task
            draft.resources = [r for r in draft.resources if r["url"] not in seen and not seen.add(r["url"])]
            draft.problem_sets = [s for s in draft.problem_sets if s["url"] not in seen and not seen.add(s["url"])]
            _add_task(draft)
            steps.append(draft)
            async with lock:
                await on_step(position, draft)
        found = await search if search else None
    finally:
        pending = [*tasks, *([search] if search else [])]
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)

    if found:
        for draft, candidates in zip(steps, found.candidates):
            draft.videos = video_resources(candidates)
    await _choose_videos(steps, languages, skill)
    watched: set[str] = set()
    for draft in steps:
        _add_video(draft, watched)
    # Asked before the playlists go in: a search cut short still owes those steps a video of their own.
    waiting = bool(found and found.stopped) and not all(_has_video(s.resources) for s in steps)
    filled = [_show_playlist(draft, found.playlist) for draft in steps] if found else []
    course = found.playlist if found else None
    if on_videos and (watched or any(filled)):
        async with lock:
            await on_videos(steps)

    books = await find_books(skill, [], client, db, llm_propose_books)
    # Filtered here, not where books are looked up: that list is cached for every learner of the skill.
    books = [b for b in books if _fits(b.get("title", ""), languages)]
    return PathwayDraft(
        kind="generated", title=plan["title"], course_id=None, steps=steps, books=books,
        videos_waiting=waiting, video_course=course or ({} if waiting else None),
        budget_note=budget_note(sum(s.hours for s in steps), request.get("weeks"), request.get("hours_per_week")),
        **formal_route_fields(skill, committed_routes()),
    )


async def add_missing_videos(db: AsyncSession, client: httpx.AsyncClient, pid: str, yt_key: str,
                             ) -> tuple[int, Exception | None]:
    """Give a waiting pathway's steps the videos they lack, and change nothing else.

    Returns (how many steps got one, what stopped the search, if anything did)."""
    query = (select(Pathway).where(Pathway.id == pid).options(selectinload(Pathway.steps))
             .execution_options(populate_existing=True))
    pathway = (await db.execute(query)).scalar_one()
    skill, languages = pathway.skill, _named_languages(pathway.request)
    drafts = {s.id: StepDraft(s.title, s.goal, s.hours, list(s.key_points), resources=list(s.resources))
              for s in pathway.steps}
    missing = [d for d in drafts.values() if _needs_video(d.resources)]
    await db.commit()  # hand the connection back for the lookups

    stopped, playlist = None, None
    lacking = {n for n, d in enumerate(drafts.values()) if _needs_video(d.resources)}
    if missing:
        found = await step_videos(skill, _search_language(skill, languages), list(drafts.values()), client, db,
                                  yt_key, allowed=lambda title: _fits(title, languages), wanted=lacking)
        stopped, playlist = found.stopped, found.playlist
        for draft, candidates in zip(drafts.values(), found.candidates):
            draft.videos = video_resources(candidates)
        await _choose_videos(missing, languages, skill)

    pathway = (await db.execute(query)).scalar_one()  # as it is now: the lookups took a while
    used = {r["url"] for s in pathway.steps for r in s.resources if r["kind"] == "video"}
    added = 0
    for step in pathway.steps:
        if step.id not in drafts or not _needs_video(step.resources):
            continue
        draft = drafts[step.id]
        draft.resources = list(step.resources)
        if _has_video(draft.resources):  # the whole playlist: only a video of the step's own replaces it
            if not draft.videos:
                continue
            draft.resources = [r for r in draft.resources if r.get("note") != WHOLE_PLAYLIST]
        _add_video(draft, used)
        _show_playlist(draft, playlist)
        if draft.resources != step.resources:
            step.resources = draft.resources
            added += 1
    if pathway.video_course == {} and playlist:  # None: built before pathways showed one
        pathway.video_course = playlist
    if stopped is None:
        pathway.videos_waiting = False
    await db.commit()
    return added, stopped
