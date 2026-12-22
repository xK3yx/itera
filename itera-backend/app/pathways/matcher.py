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
_NEGATIONS = {
    "no", "not", "never", "without", "nothing", "zero", "don't", "dont", "haven't", "havent",
    "can't", "cant", "cannot",
}

# "I know X" says what the learner brings, not what they want. A bare "I have ..." can be either
# ("I have an exam on calculus"), so only clauses that state knowledge count.
_KNOWS = re.compile(
    r"^(?:(?:and|but|so|because|though|although)\s+)?"
    r"(?:i\s+know|i\s+already\s+(?:know|did)|i(?:'ve|\s+have)\s+(?:done|learned|used)|i\s+have\s+experience\s+with)\b",
    re.IGNORECASE,
)
LIST_ITEM_WORDS = 4
# What a course's name suggests and its lectures don't teach. The model picks by name, so it is never
# offered the course for these.
_NOT_TAUGHT = {"mit-15.501": re.compile(r"\bbook[ -]?keep")}
_WANTS = re.compile(r"\b(?:want|learn|teach|become|need|would like|help me|study)\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[!?;\n]+|\.(?=\s|$)")
_CLAUSE_END = re.compile(
    r",|\s+(?:but|because|so|though|although)\s+(?=i\b)|\s+and\s+(?=(?:i\b|now\b|want\b|need\b|would like\b))",
    re.IGNORECASE,
)


def split_background(text: str, background: str | None) -> tuple[str, str | None]:
    """(request, background), with "I know X" clauses moved out of the request.

    A sentence that only says what the learner knows moves whole, lists and all. If nothing would
    be left to match, the request stays as written.
    """
    keep, moved = [], []
    for sentence in filter(None, (s.strip() for s in _SENTENCE_END.split(text))):
        curly_free = sentence.replace("’", "'")
        if _KNOWS.match(curly_free) and not _WANTS.search(curly_free):
            moved.append(sentence)
            continue
        clauses = [c.strip() for c in _CLAUSE_END.split(sentence) if c.strip()]
        known, listing = [], False
        for clause in clauses:
            plain = clause.replace("’", "'")
            # "I know Python, Django and SQL": short fragments after a knowledge clause belong to it.
            listing = bool(_KNOWS.match(plain)) or (
                listing and len(plain.split()) <= LIST_ITEM_WORDS
                and not _WANTS.search(plain) and not re.match(r"i\b", plain, re.IGNORECASE)
            )
            if listing:
                known.append(clause)
        moved += known
        if known:
            clauses = [c for c in clauses if c not in known]
            sentence = ", ".join(clauses)
        if sentence:
            keep.append(sentence)
    if not moved or not keep:
        return text, background
    return ". ".join(keep), "; ".join(filter(None, [background, *moved]))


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

    offered = [c for c in courses if not (c.id in _NOT_TAUGHT and _NOT_TAUGHT[c.id].search(skill))]
    if llm_choose is not None and offered:
        top = sorted(fitting(offered), key=lambda c: (-_score(skill, c), c.priority, c.id))[:10]
        choice = await llm_choose(skill, top)
        if choice in {c.id for c in top}:
            return MatchResult(choice, "llm")
    return MatchResult(None, "none")


async def match_request(
    text: str,
    background: str | None,
    courses: list[Course],
    llm_choose: Callable[[str, list[Course]], Awaitable[str | None]] | None,
) -> tuple[MatchResult, str, str | None]:
    """(match, request text, background) for a request as the learner wrote it.

    Knowledge clauses are set aside first. If the rest matches no course, the whole text is matched
    and kept, so a wrong split can never lose the subject.
    """
    rest, known = split_background(text, background)
    match = await match_course(rest, known, courses, llm_choose)
    if match.course_id or rest == text:
        return match, rest, known
    return await match_course(text, known, courses, llm_choose), text, known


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
