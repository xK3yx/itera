import pytest

from app.models.catalogue import Course
from app.pathways import matcher
from app.pathways.matcher import llm_choose_course, match_course, normalise_skill, prerequisite_met


def _course(cid, title, level="beginner", priority=1, tags=(), aliases=(), prerequisites=()):
    return Course(id=cid, title=title, level=level, priority=priority, tags=list(tags),
                  aliases=list(aliases), prerequisites=list(prerequisites))


CS50P = _course("cs50p", "CS50's Introduction to Programming with Python", priority=1,
                tags=["python", "programming"], aliases=["py", "python programming"])
CS50X = _course("cs50x", "CS50x Introduction to Computer Science", priority=2,
                tags=["computer science", "programming", "python"], aliases=["cs50"])
AI = _course("cs50ai", "CS50 Artificial Intelligence", level="intermediate", priority=0,
             tags=["artificial intelligence", "python"], prerequisites=["cs50p"])
MUSIC = _course("musi112", "Listening to Music", tags=["music theory", "music"])
COURSES = [CS50P, CS50X, AI, MUSIC]


@pytest.mark.parametrize("text, expected", [
    ("Learn Python", "python"),
    ("I want to learn Python!", "python"),
    ("  How to   become good at chess.", "chess"),
    ("C++ game engines", "c++ game engines"),
    ("Learning C#", "learning c#"),
])
def test_normalise_skill(text, expected):
    assert normalise_skill(text) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("skill, method, course_id", [
    ("Learn Python", "exact", "cs50p"),
    ("py", "alias", "cs50p"),
    ("pyhton programming", "fuzzy", "cs50p"),
    ("python", "exact", "cs50p"),
    ("music theory for guitar", "fuzzy", "musi112"),
])
async def test_matching_stages(skill, method, course_id):
    result = await match_course(skill, None, COURSES, None)
    assert (result.course_id, result.method) == (course_id, method)


@pytest.mark.asyncio
@pytest.mark.parametrize("skill", [
    "cybersecurity engineer using Python",  # Python is the tool, not the goal
    "game programming",
    "python for data analysis",
    "theory",
    "knitting",
])
async def test_a_contained_word_is_not_a_match(skill):
    result = await match_course(skill, None, COURSES, None)
    assert (result.course_id, result.method) == (None, "none")


@pytest.mark.asyncio
async def test_intermediate_course_needs_its_prerequisite():
    without = await match_course("python", None, COURSES, None)
    with_it = await match_course("python", "I did a python programming course", COURSES, None)
    assert without.course_id == "cs50p"  # AI has the lower priority but does not fit
    assert with_it.course_id == "cs50ai"


@pytest.mark.asyncio
async def test_unfit_courses_are_used_when_nothing_fits():
    result = await match_course("artificial intelligence", None, COURSES, None)
    assert result.course_id == "cs50ai"


@pytest.mark.parametrize("background, met", [
    ("I finished cs50p last year", True),
    ("I know Python well", True),
    ("career switcher, no programming yet", False),
    ("I have never written python", False),
    ("I read a lot", False),
    (None, False),
])
def test_prerequisite_met(background, met):
    assert prerequisite_met(CS50P, background) is met


@pytest.mark.asyncio
async def test_llm_stage_gets_top_candidates_and_can_say_none():
    seen = []

    async def choose(skill, candidates):
        seen.append((skill, [c.id for c in candidates]))
        return None

    result = await match_course("knitting", None, COURSES, choose)
    assert (result.course_id, result.method) == (None, "none")
    assert seen[0][0] == "knitting"
    assert "cs50ai" not in seen[0][1] and len(seen[0][1]) <= 10


@pytest.mark.asyncio
async def test_llm_choice_is_used():
    async def choose(skill, candidates):
        return "cs50x"

    result = await match_course("how computers work", None, COURSES, choose)
    assert (result.course_id, result.method) == ("cs50x", "llm")


@pytest.mark.asyncio
async def test_llm_unknown_id_is_none():
    async def choose(skill, candidates):
        return "made-up-course"

    result = await match_course("knitting", None, COURSES, choose)
    assert (result.course_id, result.method) == (None, "none")


@pytest.mark.asyncio
@pytest.mark.parametrize("reply, expected", [
    ({"course_id": "cs50p"}, "cs50p"),
    ({"course_id": "nope"}, None),
    ({"course_id": None}, None),
    (["cs50p"], None),
])
async def test_llm_choose_course_validates_the_answer(monkeypatch, reply, expected):
    calls = {}

    async def fake(messages, **kwargs):
        calls.update(kwargs, messages=messages)
        return reply

    monkeypatch.setattr(matcher, "tracked_llm_call_with_json_retry", fake)
    assert await llm_choose_course("python", [CS50P, CS50X]) == expected
    assert calls["call_type"] == "match_course" and calls["temperature"] == 0
    assert "cs50x" in calls["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_llm_choose_course_failure_is_none(monkeypatch):
    async def boom(messages, **kwargs):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(matcher, "tracked_llm_call_with_json_retry", boom)
    assert await llm_choose_course("python", [CS50P]) is None
