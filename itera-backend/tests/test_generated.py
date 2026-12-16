import asyncio

import httpx
import pytest

from app.models.catalogue import Course, CourseUnit
from app.pathways import books, generated
from app.pathways.generated import OutlineError, build_generated, fill_step, outline

pytestmark = pytest.mark.asyncio

PLATFORMS = [{"id": "ex", "name": "Exercism", "url": "https://exercism.org/tracks/python", "tags": ["python"]}]


def _step(title, hours=5, links=()):
    return {"title": title, "goal": f"Understand {title}", "hours": hours,
            "key_points": ["one", "two", "three"], "reading_links": [{"title": "Doc", "url": u} for u in links]}


def _outline(titles=None, hours=5, title="A plan"):
    titles = titles or [f"Topic {n}" for n in range(1, 7)]
    return {"title": title, "steps": [_step(t, hours) for t in titles]}


class FakeLLM:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    async def __call__(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        reply = self.replies[min(len(self.calls), len(self.replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def text(self, call=0):
        return " ".join(m["content"] for m in self.calls[call][0])


@pytest.fixture
def llm(monkeypatch):
    def install(*replies):
        fake = FakeLLM(*replies)
        monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", fake)
        return fake

    async def no_books(skill):
        return []

    monkeypatch.setattr(generated, "llm_propose_books", no_books)
    return install


def _client(dead=()):
    return httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(404 if str(r.url) in dead else 200)))


async def _build(db, request, courses=(), units=None, dead=(), yt_key=None, on_step=None):
    order = []

    async def record(position, step):
        order.append(position)

    async with _client(dead) as client:
        draft = await build_generated(request["text"], request, list(courses), units or {}, client, db, yt_key,
                                      on_step or record, platforms=PLATFORMS)
    return draft, order


async def test_a_valid_outline_keeps_its_order(db_session, llm):
    fake = llm(_outline(title="Watercolour"))
    draft, order = await _build(db_session, {"text": "watercolour painting"})
    assert (draft.kind, draft.title, draft.course_id) == ("generated", "Watercolour", None)
    assert [s.title for s in draft.steps] == [f"Topic {n}" for n in range(1, 7)]
    assert order == [1, 2, 3, 4, 5, 6]
    assert len(fake.calls) == 1 and fake.calls[0][1]["call_type"] == "pathway_outline"


@pytest.mark.parametrize("bad", [
    {"title": "x", "steps": [_step("a"), _step("b")]},
    ValueError("LLM failed to produce valid JSON"),
    {"title": "x", "steps": [_step(str(n)) | {"key_points": ["one"]} for n in range(6)]},
])
async def test_a_bad_outline_is_retried_once_then_fails(llm, bad):
    fake = llm(bad)
    with pytest.raises(OutlineError):
        await outline("watercolour", {"text": "watercolour"})
    assert len(fake.calls) == 2


async def test_the_prompt_carries_background_and_goal(llm):
    fake = llm(_outline())
    request = {"text": "cybersecurity engineer using Python",
               "background": "I work as a backend developer (Django, SQL)", "goal": "move into appsec"}
    await outline(request["text"], request)
    prompt = fake.text()
    assert "I work as a backend developer (Django, SQL)" in prompt and "move into appsec" in prompt
    assert "leave out what the background already covers" in prompt.lower()


DRIFT = [f"Topic {n}" for n in range(1, 7)]


@pytest.mark.parametrize("bad_title", ["Input Validation in C", "Secure Coding Practices for C", "Rust ownership"])
async def test_a_step_in_another_language_is_retried_then_dropped(llm, bad_title):
    fake = llm(_outline(DRIFT + [bad_title]))
    result = await outline("python security", {"text": "python security"})
    assert [s["title"] for s in result["steps"]] == DRIFT
    assert len(fake.calls) == 2 and bad_title in fake.text(1)


async def test_too_few_steps_after_dropping_fails(llm):
    llm(_outline(DRIFT[:5] + ["Input Validation in C"]))
    with pytest.raises(OutlineError):
        await outline("python security", {"text": "python security"})


@pytest.mark.parametrize("request_data, title", [
    ({"text": "C++ game engines"}, "Memory management in C++"),
    ({"text": "embedded work", "background": "I know C"}, "Pointers in C"),
    ({"text": "data analyst"}, "SQL for analysts"),  # no language named: nothing to drift from
])
async def test_the_named_language_is_kept(llm, request_data, title):
    fake = llm(_outline(DRIFT + [title]))
    result = await outline(request_data["text"], request_data)
    assert result["steps"][-1]["title"] == title and len(fake.calls) == 1


BUDGET = {"text": "data analyst", "weeks": 26, "hours_per_week": 5}


@pytest.mark.parametrize("hours, calls, note", [
    ([158, 158], 2, "This plan needs about 32 weeks at your pace, 6 more than you asked for."),
    ([158, 120], 2, None),
    ([140], 1, None),  # within 10 % of 130
])
async def test_the_time_budget(db_session, llm, hours, calls, note):
    fake = llm(*[{"title": "t", "steps": [_step(f"Topic {n}", h / 8) for n in range(8)]} for h in hours])
    draft, _ = await _build(db_session, BUDGET)
    assert len(fake.calls) == calls and draft.budget_note == note
    assert "130" in fake.text(0)
    if calls == 2:
        assert "158" in fake.text(1) and "130" in fake.text(1)


async def test_dead_and_unsafe_reading_links_are_dropped(db_session):
    links = ["https://docs.example.org/ok", "https://docs.example.org/dead", "http://docs.example.org/plain",
             "https://127.0.0.1/admin", "https://db:5432/x", "https://10.0.0.5/x"]
    requested = []

    def handler(request):
        requested.append(str(request.url))
        return httpx.Response(404 if "dead" in str(request.url) else 200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        draft = await fill_step(_step("Washes", links=links), "watercolour", [], {}, client, db_session, None,
                                platforms=PLATFORMS)
    assert [(r["kind"], r["url"]) for r in draft.resources] == [("reading", "https://docs.example.org/ok")]
    assert sorted(requested) == ["https://docs.example.org/dead", "https://docs.example.org/ok"]


async def test_a_youtube_error_still_builds_the_step(db_session, monkeypatch):
    async def quota(*args):
        raise RuntimeError("YouTube search returned 403")

    monkeypatch.setattr(generated, "find_youtube", quota)
    async with _client() as client:
        draft = await fill_step(_step("Washes"), "watercolour", [], {}, client, db_session, "key",
                                platforms=PLATFORMS)
    assert draft.title == "Washes" and draft.resources == []


async def test_one_video_is_added_and_cached(db_session, monkeypatch):
    searches = []

    async def find(client, key, query, language):
        searches.append(query)
        return [{"title": "Washes course", "url": "https://www.youtube.com/watch?v=abc", "channel": "Art"},
                {"title": "Second", "url": "https://www.youtube.com/watch?v=def", "channel": "Art"}]

    monkeypatch.setattr(generated, "find_youtube", find)
    async with _client() as client:
        for _ in range(2):
            draft = await fill_step(_step("Washes"), "watercolour", [], {}, client, db_session, "key",
                                    platforms=PLATFORMS)
    assert [r["kind"] for r in draft.resources] == ["video"]
    assert len(searches) == 1 and "watercolour" in searches[0]


async def test_a_matching_catalogue_unit_supplies_its_material(db_session):
    course = Course(id="cs50p", title="CS50P", institution="Harvard", tags=["python"])
    unit = CourseUnit(position=1, title="File I/O", url="https://c.example/io",
                      problem_sets=[{"name": "Lines", "url": "https://c.example/lines"}])
    async with _client() as client:
        draft = await fill_step(_step("File I/O"), "python scripting", [course], {"cs50p": [unit]}, client,
                                db_session, None, platforms=[])
    assert draft.resources == [{"kind": "lecture", "title": "File I/O", "url": "https://c.example/io",
                                "source": "Harvard"}]
    assert draft.problem_sets == unit.problem_sets


async def test_steps_are_handed_over_in_order(db_session, llm, monkeypatch):
    llm(_outline())
    real = generated.fill_step

    async def slow_first(step, *args, **kwargs):
        if step["title"] == "Topic 1":
            await asyncio.sleep(0.05)
        return await real(step, *args, **kwargs)

    monkeypatch.setattr(generated, "fill_step", slow_first)
    _, order = await _build(db_session, {"text": "watercolour"})
    assert order == [1, 2, 3, 4, 5, 6]


async def test_a_url_appears_once_and_practice_on_one_step(db_session, llm):
    shared = "https://docs.example.org/tutorial"
    reply = _outline()
    for step in reply["steps"][:2]:
        step["reading_links"] = [{"title": "Tutorial", "url": shared}]
    llm(reply)
    draft, _ = await _build(db_session, {"text": "python"})
    urls = [r["url"] for s in draft.steps for r in s.resources]
    assert urls == [shared, PLATFORMS[0]["url"]]


async def test_books_are_proposed_for_the_skill(db_session, llm, monkeypatch):
    llm(_outline())
    seen = []

    async def find(skill, readings, client, db, propose, **kwargs):
        seen.append((skill, readings, propose))
        return [{"work_key": "/works/OL1W"}]

    monkeypatch.setattr(generated, "find_books", find)
    draft, _ = await _build(db_session, {"text": "watercolour"})
    assert draft.books == [{"work_key": "/works/OL1W"}]
    assert seen[0][0] == "watercolour" and seen[0][2] is generated.llm_propose_books


async def test_rules_that_do_not_apply_are_left_out_of_the_prompt(llm):
    # With nothing to leave out and no language named, these rules made the real model return no steps.
    fake = llm(_outline())
    await outline("watercolour", {"text": "watercolour painting"})
    prompt = fake.text().lower()
    assert "background" not in prompt and "programming language" not in prompt


async def test_the_language_rule_is_there_when_one_is_named(llm):
    fake = llm(_outline())
    await outline("python", {"text": "python"})
    assert "only programming languages the learner named" in fake.text().lower()


async def test_a_slow_video_lookup_does_not_hold_the_step(db_session, monkeypatch):
    async def slow(*args):
        await asyncio.sleep(5)

    monkeypatch.setattr(generated, "find_youtube", slow)
    monkeypatch.setattr(generated, "VIDEO_TIMEOUT_S", 0.05)
    async with _client() as client:
        draft = await asyncio.wait_for(
            fill_step(_step("Washes"), "watercolour", [], {}, client, db_session, "key", platforms=PLATFORMS), 2)
    assert draft.resources == []
