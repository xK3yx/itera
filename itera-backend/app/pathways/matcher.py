"""Decide whether a request is covered by a catalogue course."""
import logging
import re
from dataclasses import dataclass
from typing import Awaitable, Callable, Literal

from rapidfuzz import fuzz

from app.models.catalogue import Course
from app.services.llm_tracker import tracked_llm_call_with_json_retry

logger = logging.getLogger(__name__)

FUZZY_THRESHOLD = 90
PREREQUISITE_THRESHOLD = 85
COVERAGE = 2 / 3

_LEAD_INS = re.compile(
    r"^(?:(?:please|i(?:'d| would)? (?:want|like|need|wish) to|i am trying to|help me(?: to)?|teach me(?: how)?(?: to)?|"
    r"learn(?: about| how to)?|how to|how do i|become good at|get better at|study|understand)\s+)+"
)
# Words that say nothing about the subject, ignored when comparing what two phrases are about.
_FILLER = {
    "a", "an", "and", "the", "to", "of", "for", "in", "on", "with", "using", "my", "programming",
    "language", "basics", "basic", "introduction", "intro", "course", "fundamentals", "beginners", "learn",
}
_NEGATIONS = {"no", "not", "never", "without"}


@dataclass
class MatchResult:
    course_id: str | None
    method: Literal["exact", "alias", "fuzzy", "llm", "none"]


def normalise_skill(text: str) -> str:
    """Lowercase, without lead-ins like 'I want to learn' and without punctuation (c++ and c# survive)."""
    text = " ".join((text or "").lower().replace("’", "'").split())
    text = _LEAD_INS.sub("", text)
    text = re.sub(r"[^\w\s+#.'-]", " ", text)
    return " ".join(word.strip(".'-") for word in text.split()).strip()


def content_words(phrase: str) -> list[str]:
    words = phrase.split()
    return [w for w in words if w not in _FILLER] or words


def _covered(words: list[str], by: list[str]) -> float:
    return sum(any(fuzz.ratio(w, other) >= 80 for other in by) for w in words) / len(words)


def close_match(skill: str, name: str) -> bool:
    """Fuzzy equality of two normalised phrases.

    token_set_ratio alone scores 100 whenever one phrase is contained in the other, so most
    words of each must also appear in the other.
    """
    if not skill or not name or fuzz.token_set_ratio(skill, name) < FUZZY_THRESHOLD:
        return False
    a, b = content_words(skill), content_words(name)
    return _covered(a, b) >= COVERAGE and _covered(b, a) >= COVERAGE


def _mentions(background: list[str], term: str) -> bool:
    words = term.split()
    for start in range(len(background) - len(words) + 1):
        window = " ".join(background[start:start + len(words)])
        same = window == term or (len(term) >= 5 and fuzz.ratio(window, term) >= PREREQUISITE_THRESHOLD)
        if same and not _NEGATIONS & set(background[max(0, start - 3):start]):
            return True
    return False


def prerequisite_met(course: Course, background: str | None) -> bool:
    """Whether the learner's background names this course or its subject."""
    words = normalise_skill(background or "").split()
    terms = [course.id, course.title, *(course.aliases or []), *(course.tags or [])]
    return any(_mentions(words, normalise_skill(term)) for term in terms)


def _fits(course: Course, background: str | None, by_id: dict[str, Course]) -> bool:
    if course.level == "beginner":
        return True
    return all(
        prerequisite_met(by_id[pid], background) for pid in course.prerequisites or [] if pid in by_id
    )


def _score(skill: str, course: Course) -> float:
    names = [course.title, *(course.tags or []), *(course.aliases or [])]
    return max(fuzz.token_set_ratio(skill, normalise_skill(name)) for name in names)


async def match_course(
    skill: str,
    background: str | None,
    courses: list[Course],
    llm_choose: Callable[[str, list[Course]], Awaitable[str | None]] | None,
) -> MatchResult:
    skill = normalise_skill(skill)
    by_id = {c.id: c for c in courses}

    def names(values):
        return [normalise_skill(v) for v in values or []]

    def fitting(candidates):
        return [c for c in candidates if _fits(c, background, by_id)] or candidates

    stages = (
        ("exact", lambda c: skill in names(c.tags)),
        ("alias", lambda c: skill in names(c.aliases)),
        ("fuzzy", lambda c: any(close_match(skill, n) for n in names([c.title, *(c.tags or []), *(c.aliases or [])]))),
    )
    for method, matches in stages:
        found = [c for c in courses if matches(c)]
        if found:
            best = min(fitting(found), key=lambda c: (c.priority, c.id))
            return MatchResult(best.id, method)

    if llm_choose is not None and courses:
        top = sorted(fitting(courses), key=lambda c: (-_score(skill, c), c.priority, c.id))[:10]
        choice = await llm_choose(skill, top)
        if choice in {c.id for c in top}:
            return MatchResult(choice, "llm")
    return MatchResult(None, "none")


async def llm_choose_course(skill: str, candidates: list[Course]) -> str | None:
    """One LLM call: the candidate that teaches exactly this, or None."""
    listing = "\n".join(f"- {c.id}: {c.title} (topics: {', '.join(c.tags or [])})" for c in candidates)
    messages = [
        {"role": "system", "content": (
            "You match a learner's request to a university course. Choose a course only if its main "
            "subject IS what the learner wants to learn. A course that teaches only a tool or one "
            "part of the goal (for example a Python course for 'security engineer using Python') is "
            "not a match. When in doubt, answer null. Reply with JSON only: "
            '{"course_id": "<id from the list>"} or {"course_id": null}.'
        )},
        {"role": "user", "content": f"Request: {skill}\n\nCourses:\n{listing}"},
    ]
    try:
        reply = await tracked_llm_call_with_json_retry(
            messages, call_type="match_course", temperature=0, max_tokens=100, max_retries=1,
        )
    except Exception as e:  # noqa: BLE001 - no choice means "generate instead"
        logger.warning("[Matcher] LLM choice failed: %s", e)
        return None
    choice = reply.get("course_id") if isinstance(reply, dict) else None
    return choice if choice in {c.id for c in candidates} else None
