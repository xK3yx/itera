"""A pathway that follows one catalogue course. No LLM."""
import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalogue import Course, CourseUnit
from app.pathways.books import cached_books, reading_cache_key
from app.pathways.drafts import PathwayDraft, StepDraft, budget_note
from app.pathways.formal_routes import committed_routes, formal_route_fields
from app.pathways.matcher import prerequisite_met
from app.pathways.practice import committed_platforms, practice_for
from app.pathways.verify import verify_many

FALLBACK_NOTE = "Unit page unavailable"


def place_books(steps: list[StepDraft], books: list[dict]) -> dict[int, dict]:
    """{step position: book} for readings whose chapter note names a unit; the first one wins."""
    placed: dict[int, dict] = {}
    for book in books:
        position = book.get("unit")
        if book.get("chapter_note") and position and 1 <= position <= len(steps):
            placed.setdefault(position, book)
    return placed


async def build_anchored(
    course: Course,
    units: list[CourseUnit],
    background: str | None,
    all_courses: dict[str, Course],
    client: httpx.AsyncClient,
    db: AsyncSession,
    *,
    skill: str | None = None,
    weeks: int | None = None,
    hours_per_week: float | None = None,
    platforms: list[dict] | None = None,
) -> PathwayDraft:
    units = sorted(units, key=lambda u: u.position)
    practice = practice_for(course.tags, committed_platforms() if platforms is None else platforms)
    needed = [all_courses[p] for p in course.prerequisites or []
              if p in all_courses and not prerequisite_met(all_courses[p], background)]
    following = all_courses.get(course.next_course_id) if course.next_course_id else None

    urls = [course.url, *(p["url"] for p in practice), *(c.url for c in needed)]
    if following:
        urls.append(following.url)
    for unit in units:
        urls += [unit.url, *(s["url"] for s in unit.problem_sets)]
    alive = await verify_many(urls, client, db)

    seen: set[str] = set()

    def fresh(url: str) -> bool:
        """Alive and not yet used anywhere in this pathway."""
        if not alive[url] or url in seen:
            return False
        seen.add(url)
        return True

    steps = []
    for unit in units:
        resources = []
        lecture = {"kind": "lecture", "title": unit.title, "url": unit.url, "source": course.institution}
        if fresh(unit.url):
            resources.append(lecture)
        elif not alive[unit.url] and alive[course.url]:
            seen.add(course.url)
            resources.append({**lecture, "url": course.url, "note": FALLBACK_NOTE})
        steps.append(StepDraft(
            title=unit.title, goal=unit.key_points[0], hours=unit.hours, key_points=list(unit.key_points),
            resources=resources, problem_sets=[s for s in unit.problem_sets if fresh(s["url"])],
        ))
    if steps:
        steps[0].resources += [p for p in practice if fresh(p["url"])]

    def link(other: Course) -> dict:
        return {"course_id": other.id, "title": other.title, "url": other.url}

    books = []
    if course.readings:
        books = await cached_books(reading_cache_key(course.id, course.readings), db)
    pending = books is None
    for position, book in place_books(steps, books or []).items():
        steps[position - 1].book = book

    return PathwayDraft(
        kind="anchored", title=course.title, course_id=course.id, steps=steps, books=books or [],
        before_you_start=[link(c) for c in needed if alive[c.url]],
        next_course=link(following) if following and alive[following.url] else None,
        budget_note=budget_note(sum(u.hours for u in units), weeks, hours_per_week),
        pending_books=pending,
        **formal_route_fields(skill or course.title, committed_routes()),
    )
