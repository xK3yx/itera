import pytest

from app.catalogue.schema import load_catalogue
from app.catalogue.sync import CATALOGUE_PATH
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


@pytest.mark.parametrize("text, request_text, moved", [
    ("machine learning, I know Python", "machine learning", "I know Python"),
    ("I've done CS50x, teach me web development", "teach me web development", "I've done CS50x"),
    ("I’ve done CS50x. Web development", "Web development", "I’ve done CS50x"),
    ("I already know Python and want to learn machine learning", "want to learn machine learning",
     "I already know Python"),
    ("web development but I have used HTML", "web development", "I have used HTML"),
    ("Python, I have never programmed", "Python, I have never programmed", None),
    ("data analysis, I have a statistics degree", "data analysis, I have a statistics degree", None),
    ("I have an exam on calculus next week, help me", "I have an exam on calculus next week, help me", None),
    ("calculus, I already did algebra", "calculus", "I already did algebra"),
    ("web development, I've learned HTML", "web development", "I've learned HTML"),
    ("web development, I have used HTML", "web development", "I have used HTML"),
    ("web development, I've used HTML", "web development", "I've used HTML"),
    ("data analysis, I have done some statistics", "data analysis", "I have done some statistics"),
    ("data analysis, I have experience with Excel", "data analysis", "I have experience with Excel"),
    ("calculus, I already have the textbook", "calculus, I already have the textbook", None),
    ("I know Python, SQL and Excel. I want to become a data analyst", "I want to become a data analyst",
     "I know Python, SQL and Excel"),
    ("Node.js, I know JavaScript", "Node.js", "I know JavaScript"),
    ("I have to pass a calculus exam", "I have to pass a calculus exam", None),
    ("I want to know how engines work", "I want to know how engines work", None),
    ("I know Python", "I know Python", None),  # nothing would be left to match
])
def test_what_the_learner_already_knows_is_background(text, request_text, moved):
    assert matcher.split_background(text, None) == (request_text, moved)


def test_moved_clauses_add_to_the_given_background():
    assert matcher.split_background("calculus, I know algebra", "I am 30") == ("calculus", "I am 30; I know algebra")
    assert matcher.split_background("calculus", "I am 30") == ("calculus", "I am 30")


@pytest.mark.asyncio
async def test_knowing_python_anchors_machine_learning_to_cs50ai():
    """The committed catalogue: the clause used to stop the tag from matching."""
    courses = [Course(id=c.id, title=c.title, level=c.level, priority=c.priority, tags=c.tags,
                      aliases=c.aliases, prerequisites=c.prerequisites)
               for c in load_catalogue(CATALOGUE_PATH).courses]
    text, background = matcher.split_background("machine learning, I know Python", None)
    result = await match_course(text, background, courses, None)
    assert result.course_id == "cs50ai" and "Python" in background
    assert prerequisite_met(next(c for c in courses if c.id == "cs50p"), background)


def _committed():
    return [Course(id=c.id, title=c.title, level=c.level, priority=c.priority, tags=c.tags,
                   aliases=c.aliases, prerequisites=c.prerequisites)
            for c in load_catalogue(CATALOGUE_PATH).courses]


@pytest.mark.asyncio
async def test_an_exam_on_calculus_anchors_to_calculus():
    """Nothing is moved; no rule matches the sentence, so the model is asked about all of it."""
    async def choose(skill, candidates):
        return next((c.id for c in candidates if c.id == "mit-18.01sc" and "calculus" in skill), None)

    result, text, background = await matcher.match_request(
        "I have an exam on calculus next week, help me", None, _committed(), choose)
    assert (result.course_id, text, background) == (
        "mit-18.01sc", "I have an exam on calculus next week, help me", None)


@pytest.mark.asyncio
async def test_the_full_text_is_matched_when_the_rest_matches_nothing():
    asked = []

    async def choose(skill, candidates):
        asked.append(skill)
        return "cs50p" if "python" in skill else None

    result, text, background = await matcher.match_request(
        "something fun, I know a bit of python", "I am 30", _committed(), choose)
    assert asked == ["something fun", "something fun i know a bit of python"]
    assert result.course_id == "cs50p" and text == "something fun, I know a bit of python"
    assert background == "I am 30; I know a bit of python"


@pytest.mark.asyncio
async def test_a_match_on_the_rest_is_used_without_the_full_text():
    result, text, background = await matcher.match_request("machine learning, I know Python", None, _committed(), None)
    assert (result.course_id, text, background) == ("cs50ai", "machine learning", "I know Python")


@pytest.mark.parametrize("background", [
    "I don't know Python", "I dont know python", "I know nothing about Python", "zero Python experience",
    "I haven't learned any Python yet", "I can't code in python", "I cannot write python",
])
def test_saying_you_do_not_know_it_is_not_knowing_it(background):
    assert not prerequisite_met(CS50P, background)


@pytest.mark.parametrize("text, request_text, moved", [
    ("I have done HTML, CSS and want web development", "want web development", "I have done HTML; CSS"),
    ("I know Python, Django and SQL, I want to learn cybersecurity", "I want to learn cybersecurity",
     "I know Python; Django and SQL"),
    ("I know algebra, I have an exam on calculus next week, help me",
     "I have an exam on calculus next week, help me", "I know algebra"),
    ("I know Python, a course on how engines work, I want that", "a course on how engines work, I want that",
     "I know Python"),
])
def test_a_list_after_i_know_moves_with_it(text, request_text, moved):
    assert matcher.split_background(text, None) == (request_text, moved)


@pytest.mark.asyncio
@pytest.mark.parametrize("skill, course_id", [("Bookkeeping", None), ("I want to learn bookkeeping", None),
                                              ("Accounting", "mit-15.501")])
async def test_bookkeeping_is_not_a_degree_accounting_course(skill, course_id):
    """A shop owner asking for bookkeeping got 57 hours of financial-accounting lecture notes."""
    assert (await match_course(skill, None, _committed(), None)).course_id == course_id


@pytest.mark.asyncio
@pytest.mark.parametrize("skill", ["Bookkeeping", "bookkeeping for my shop", "book-keeping", "become a bookkeeper"])
async def test_the_model_is_not_offered_that_course_for_bookkeeping(skill):
    """The real model picked it for every one of these once the alias was gone."""
    async def keen(_, candidates):
        return "mit-15.501" if "mit-15.501" in {c.id for c in candidates} else None

    assert (await match_course(skill, None, _committed(), keen)).course_id is None


@pytest.mark.asyncio
async def test_the_model_is_still_offered_it_for_other_accounting_requests():
    async def keen(_, candidates):
        return "mit-15.501" if "mit-15.501" in {c.id for c in candidates} else None

    result = await match_course("reading a balance sheet and financial accounts", None, _committed(), keen)
    assert (result.course_id, result.method) == ("mit-15.501", "llm")
