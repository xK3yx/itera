import asyncio
from pathlib import Path

import httpx
import pytest

from app.models.catalogue import Course, CourseUnit
from app.pathways import books, generated, wikipedia
from app.pathways.drafts import StepDraft
from app.pathways.videos import Found
from app.pathways.generated import OutlineError, build_generated, fill_step, outline
from tests.conftest import with_topics
from tests.test_videos import COURSE, YouTube

pytestmark = pytest.mark.asyncio

PLATFORMS = [{"id": "ex", "name": "Exercism", "url": "https://exercism.org/tracks/python", "tags": ["python"]}]


def _step(title, hours=5, titles=()):
    return {"title": title, "goal": f"Understand {title}", "hours": hours,
            "key_points": ["one", "two", "three"], "reading_titles": list(titles)}


def _outline(titles=None, hours=5, title="A plan"):
    titles = titles or [f"Topic {n}" for n in range(1, 7)]
    return with_topics({"title": title, "steps": [_step(t, hours) for t in titles]})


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


@pytest.fixture(autouse=True)
def no_real_model(monkeypatch):
    """Nothing here may reach a provider; a video is then chosen by ranking."""
    async def unavailable(*args, **kwargs):
        raise RuntimeError("no model in tests")

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", unavailable)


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


async def test_what_the_learner_lacks_is_taught_first(llm):
    fake = llm(_outline())
    await outline("computational neuroscience", {"text": "computational neuroscience",
                                                 "background": "Python and basic calculus, no biology"})
    prompt = " ".join(fake.text().split()).lower()
    assert "lack something this subject needs" in prompt
    assert "the first step teaches the minimum of it in plain words, before anything builds on it" in prompt
    assert "leave out what the background already covers" in prompt
    fake = llm(_outline())
    await outline("watercolour", {"text": "watercolour"})
    assert "lack something" not in fake.text()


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
    fake = llm(*[_outline([f"Topic {n}" for n in range(8)], h / 8) for h in hours])
    draft, _ = await _build(db_session, BUDGET)
    assert len(fake.calls) == calls and draft.budget_note == note
    assert "130" in fake.text(0)
    if calls == 2:
        assert "158" in fake.text(1) and "130" in fake.text(1)


def _wiki(results, asked=None, dead=()):
    """A client whose Wikipedia search answers from {query: top title}; other URLs are link checks."""
    def handler(request):
        if request.url.host == "en.wikipedia.org" and request.url.path == "/w/api.php":
            if asked is not None:
                asked.append(request)
            query = request.url.params["gsrsearch"]
            top = results(query) if callable(results) else results.get(query)
            if not top:
                return httpx.Response(200, json={"batchcomplete": True})
            page = dict(top) if isinstance(top, dict) else {"title": top}
            if "categories" in page:
                page["categories"] = [{"title": f"Category:{c}"} for c in page["categories"]]
            return httpx.Response(200, json={"query": {"pages": [page]}})
        return httpx.Response(404 if str(request.url) in dead else 200)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def _fill(db, step, client, skill="watercolour painting"):
    async with client:
        return await fill_step(step, skill, [], {}, client, db, platforms=PLATFORMS)


WATERCOLOUR = "https://en.wikipedia.org/wiki/Watercolor_painting"


async def test_a_step_without_videos_gets_a_wikipedia_reading(db_session):
    asked = []
    step = _step("Washes and gradients", titles=["Watercolour painting"])
    draft = await _fill(db_session, step, _wiki({"Watercolour painting": "Watercolor painting"}, asked))
    assert draft.resources == [
        {"kind": "reading", "title": "Watercolor painting", "url": WATERCOLOUR, "source": "Wikipedia"}]
    assert "Itera" in asked[0].headers["user-agent"]
    assert asked[0].extensions["timeout"]["read"] == 5.0


async def test_a_result_matching_the_step_title_is_accepted(db_session):
    step = _step("Colour Theory", titles=["Chromatics for artists"])
    draft = await _fill(db_session, step, _wiki({"Chromatics for artists": "Color theory"}))
    assert [r["title"] for r in draft.resources] == ["Color theory"]


async def test_a_disambiguation_suffix_does_not_block_a_match(db_session):
    step = _step("Basics", titles=["Glazing"])
    draft = await _fill(db_session, step, _wiki({"Glazing": "Glaze (painting technique)"}))
    assert draft.resources == []  # "glazing" and "glaze" are not close enough
    draft = await _fill(db_session, _step("Basics", titles=["Wash"]), _wiki({"Wash": "Wash (visual arts)"}))
    assert [r["url"] for r in draft.resources] == ["https://en.wikipedia.org/wiki/Wash_%28visual_arts%29"]


async def test_a_search_result_about_something_else_is_rejected(db_session):
    step = _step("Washes and gradients", titles=["Wet-on-wet technique"])
    draft = await _fill(db_session, step, _wiki({"Wet-on-wet technique": "Waterloo Bridge"}))
    assert draft.resources == []


async def test_a_title_that_only_repeats_a_word_is_rejected(db_session):
    step = _step("Washes and gradients", titles=["Wet on wet"])  # the live run got the band "Wet Wet Wet"
    draft = await _fill(db_session, step, _wiki({"Wet on wet": "Wet Wet Wet"}))
    assert draft.resources == []


async def test_wikipedia_is_asked_one_thing_at_a_time(db_session, llm):
    reply = _outline()
    for step in reply["steps"]:
        step["reading_titles"] = [step["title"], f"More {step['title']}"]
    llm(reply)
    running, most = 0, 0

    async def handler(request):
        nonlocal running, most
        if request.url.path != "/w/api.php":
            return httpx.Response(200)
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.2)
        running -= 1
        return httpx.Response(200, json={"query": {"search": []}})

    async def on_step(position, step):
        pass

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await build_generated("art", {"text": "art"}, [], {}, client, db_session, None, on_step, platforms=[])
    assert most == 1  # Wikipedia answers 429 to parallel anonymous requests


async def test_a_hanging_wikipedia_holds_a_step_only_for_the_timeout(db_session, monkeypatch):
    async def handler(request):
        await asyncio.sleep(5)
        return httpx.Response(200)

    monkeypatch.setattr(wikipedia, "TIMEOUT_S", 0.05)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    draft = await asyncio.wait_for(_fill(db_session, _step("Washes", titles=["A", "B"]), client), 2)
    assert draft.resources == []


async def test_a_shorter_article_name_inside_the_suggestion_is_accepted(db_session):
    step = _step("Liability basics", titles=["Tort law"])
    draft = await _fill(db_session, step, _wiki({"Tort law": {"title": "Tort", "description": "Civil wrong"}}))
    assert [r["title"] for r in draft.resources] == ["Tort"]


@pytest.mark.parametrize("title, suggested", [
    ("Wet Wet Wet", "Wet on wet"),          # a repeated word is not inside the suggestion
    ("Value (ethics)", "Value in art"),     # the suffix says it is another subject
])
async def test_a_subset_must_really_be_inside_the_suggestion(db_session, title, suggested):
    draft = await _fill(db_session, _step("Basics", titles=[suggested]), _wiki({suggested: title}))
    assert draft.resources == []


@pytest.mark.parametrize("page", [
    {"title": "Wet Wet Wet", "description": "Scottish pop rock band"},
    {"title": "Negative space", "description": "2004 studio album by Someone"},
    {"title": "Negative space", "description": "2003 single by Someone"},
    {"title": "Negative space", "description": "1999 film directed by Someone"},
    {"title": "Negative space", "description": "American television series"},
    {"title": "Negative space", "description": "Topics referred to by the same term"},
    {"title": "Negative space", "pageprops": {"disambiguation": ""}},
    {"title": "Negative space", "description": "English painter", "categories": ["1775 births", "1851 deaths"]},
    {"title": "Negative space", "description": "English painter", "categories": ["Living people"]},
])
async def test_works_bands_people_and_disambiguations_are_rejected(db_session, page):
    step = _step("Negative space", titles=[page["title"]])
    draft = await _fill(db_session, step, _wiki({page["title"]: page}))
    assert draft.resources == []


@pytest.mark.parametrize("description", [
    "Technique used in film", "Part of the process of film", "Group of musicians playing for a march",
    "Art movement (1860 to 1890)", "Range of radio frequencies",
])
async def test_an_article_that_only_mentions_such_a_word_is_kept(db_session, description):
    page = {"title": "Negative space", "description": description, "categories": ["Composition in visual art"]}
    draft = await _fill(db_session, _step("Basics", titles=["Negative space"]), _wiki({"Negative space": page}))
    assert [r["title"] for r in draft.resources] == ["Negative space"]


@pytest.mark.parametrize("failure", ["timeout", 429, "junk"])
async def test_a_wikipedia_failure_still_builds_the_step(db_session, failure):
    searches = []

    def handler(request):
        if request.url.path != "/w/api.php":
            return httpx.Response(200)
        searches.append(1)
        if failure == "timeout":
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(429) if failure == 429 else httpx.Response(200, text="<html>")

    for _ in range(2):
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        draft = await _fill(db_session, _step("Python washes", titles=["Washes"]), client)
        assert draft.title == "Python washes"
        assert [r["url"] for r in draft.resources] == [PLATFORMS[0]["url"]]
    assert len(searches) == 2  # a failure is not remembered


async def test_searches_are_cached(db_session):
    asked = []
    for _ in range(2):
        draft = await _fill(db_session, _step("Washes", titles=["Watercolour painting", "Nothing here"]),
                            _wiki({"Watercolour painting": "Watercolor painting"}, asked))
        assert [r["url"] for r in draft.resources] == [WATERCOLOUR]
    assert len(asked) == 2  # one per title, including the one that found nothing


async def test_a_dead_article_is_dropped(db_session):
    step = _step("Washes", titles=["Watercolour painting"])
    draft = await _fill(db_session, step,
                        _wiki({"Watercolour painting": "Watercolor painting"}, dead=(WATERCOLOUR,)))
    assert draft.resources == []


async def test_no_step_stores_a_model_written_url(db_session, llm):
    reply = _outline()
    for step in reply["steps"]:
        step["reading_titles"] = ["https://made.up.example/a", "www.made-up.example", step["title"]]
        step["reading_links"] = [{"title": "Invented", "url": "https://made.up.example/b"}]
    llm(reply)
    asked = []
    async with _wiki(lambda query: query, asked) as client:
        async def on_step(position, step):
            pass

        draft = await build_generated("watercolour", {"text": "watercolour"}, [], {}, client, db_session, None,
                                      on_step, platforms=PLATFORMS)
    urls = [r["url"] for s in draft.steps for r in s.resources]
    assert urls == [f"https://en.wikipedia.org/wiki/Topic_{n}" for n in range(1, 7)]
    assert not any("made" in request.url.params["gsrsearch"] for request in asked)


async def test_the_prompt_asks_for_titles_not_links(llm):
    fake = llm(_outline())
    await outline("watercolour", {"text": "watercolour"})
    prompt = fake.text()
    assert "reading_titles" in prompt and "reading_links" not in prompt and "https://" not in prompt


async def test_a_youtube_error_still_builds_every_step(db_session, llm):
    llm(_outline())
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(403 if "googleapis" in r.url.host else 200)))

    async def on_step(position, step):
        pass

    async with client:
        draft = await build_generated("watercolour", {"text": "watercolour"}, [], {}, client, db_session, "key",
                                      on_step, platforms=[])
    assert len(draft.steps) == 6 and _shown(draft) == [[]] * 6


async def test_a_build_makes_at_most_three_searches_and_fetches_no_youtube_page(db_session, llm):
    titles = ["Hash Tables", "Sorting", "Linked Lists", "Binary Search Trees", "Introduction", "Merge Sort"]
    llm(_outline(titles))
    youtube, pages = YouTube(COURSE), []

    def handler(request):
        if request.url.host == "www.googleapis.com":
            return youtube.handle(request)
        pages.append(request.url.host)
        return httpx.Response(200, json={})

    async def on_step(position, step):
        pass

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        draft = await build_generated("data structures and algorithms", {"text": "data structures and algorithms"},
                                      [], {}, client, db_session, "key", on_step, platforms=[])
    assert len(youtube.queries("playlist")) == 1 and youtube.count("search") <= 3
    assert "www.youtube.com" not in pages
    assert _shown(draft)[0] == ["Hash Tables explained"]


async def test_a_matching_catalogue_unit_supplies_its_material(db_session):
    course = Course(id="cs50p", title="CS50P", institution="Harvard", tags=["python"])
    unit = CourseUnit(position=1, title="File I/O", url="https://c.example/io",
                      problem_sets=[{"name": "Lines", "url": "https://c.example/lines"}])
    async with _client() as client:
        draft = await fill_step(_step("File I/O"), "python scripting", [course], {"cs50p": [unit]}, client,
                                db_session, platforms=[])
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
    reply = _outline()
    for step in reply["steps"][:2]:
        step["reading_titles"] = ["Tutorial", "Tutorial"]
    llm(reply)
    async with _wiki({"Tutorial": "Tutorial"}) as client:
        async def on_step(position, step):
            pass

        reply["steps"][0]["title"] = reply["steps"][1]["title"] = "Tutorial"
        draft = await build_generated("python", {"text": "python"}, [], {}, client, db_session, None, on_step,
                                      platforms=PLATFORMS)
    urls = [r["url"] for s in draft.steps for r in s.resources]
    assert urls == ["https://en.wikipedia.org/wiki/Tutorial", PLATFORMS[0]["url"]]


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


@pytest.mark.parametrize("contact, expected", [
    (None, "https://github.com/xK3yx/itera"),
    ("ops@school.example", "ops@school.example"),
])
async def test_wikipedia_is_told_who_is_asking(db_session, monkeypatch, contact, expected):
    """Wikimedia allows 10 requests a minute without a contact and 200 with one."""
    if contact:
        monkeypatch.setattr(wikipedia.get_settings(), "wikipedia_contact", contact)
    asked = []
    await _fill(db_session, _step("Washes", titles=["Wash"]), _wiki({"Wash": "Wash"}, asked))
    agent = asked[0].headers["user-agent"]
    assert agent.startswith("Itera/") and f"({expected})" in agent


async def test_the_contact_can_be_set_in_env(tmp_path, monkeypatch):
    from app.config import load_settings

    monkeypatch.delenv("WIKIPEDIA_CONTACT", raising=False)
    env = tmp_path / ".env"
    env.write_text("WIKIPEDIA_CONTACT=me@example.org\n")
    assert load_settings(env, tmp_path).wikipedia_contact == "me@example.org"
    env.write_text("WIKIPEDIA_CONTACT=\n")
    assert load_settings(env, tmp_path).wikipedia_contact == "https://github.com/xK3yx/itera"
    assert "WIKIPEDIA_CONTACT" in (Path(__file__).parents[2] / ".env.example").read_text(encoding="utf-8")


def _videos(*ids):
    """Every step gets these candidates, those the learner can use."""
    async def find(skill, language, steps, client, db, key, *, allowed, lock):
        found = [{"title": i, "url": f"https://www.youtube.com/watch?v={i}", "channel": i} for i in ids if allowed(i)]
        return Found([list(found) for _ in steps])

    return find


def _shown(draft):
    return [[r["title"] for r in s.resources if r["kind"] == "video"] for s in draft.steps]


@pytest.mark.parametrize("found, expected", [
    (("a", "b", "c"), [["a"], ["b"], ["c"], ["a"], ["a"], ["a"]]),
    (("b",), [["b"]] * 6),
    ((), [[]] * 6),
])
async def test_each_step_gets_the_best_video_not_yet_used(db_session, llm, monkeypatch, found, expected):
    llm(_outline())
    monkeypatch.setattr(generated, "step_videos", _videos(*found))
    draft, _ = await _build(db_session, {"text": "watercolour"}, yt_key="key")
    assert _shown(draft) == expected


async def test_no_card_waits_for_the_search(db_session, llm, monkeypatch):
    llm(_outline())
    released, handed = asyncio.Event(), []

    async def slow(skill, language, steps, client, db, key, *, allowed, lock):
        await released.wait()
        return Found([[] for _ in steps])

    async def on_step(position, step):
        handed.append(position)
        if position == 6:
            released.set()

    monkeypatch.setattr(generated, "step_videos", slow)
    _, _ = await asyncio.wait_for(_build(db_session, {"text": "watercolour"}, yt_key="key", on_step=on_step), 2)
    assert handed == [1, 2, 3, 4, 5, 6]


@pytest.mark.parametrize("request_data, language", [
    ({"text": "data structures", "background": "I know basic Python"}, "python"),
    ({"text": "data structures"}, None),
])
async def test_the_search_is_for_the_skill_and_the_learners_language(db_session, llm, monkeypatch, request_data,
                                                                     language):
    llm(_outline())
    asked = []

    async def find(skill, lang, steps, client, db, key, **kwargs):
        asked.append((skill, lang, len(steps)))
        return Found([[] for _ in steps])

    monkeypatch.setattr(generated, "step_videos", find)
    await _build(db_session, request_data, yt_key="key")
    assert asked == [("data structures", language, 6)]


async def test_the_plan_respects_the_learners_equipment(llm):
    fake = llm(_outline())
    await outline("portrait photography", {"text": "portrait photography", "background": "I only have a phone"})
    prompt = fake.text().lower()
    assert "equipment" in prompt and "with what they have" in prompt


@pytest.mark.parametrize("written, shown", [
    ("Self-Study Pathway: Portrait Photography", "Portrait Photography"),
    ("Self\u2011Study Pathway for Nursing", "Nursing"),
    ("Watercolour Painting Self-Study Pathway", "Watercolour Painting"),
    ("Bookkeeping \u2013 Self Study Plan", "Bookkeeping"),
    ("Self-Study Pathway", "Nursing"),
    ("Self\u2011Guided Watercolour Painting Pathway", "Watercolour Painting"),
    ("Self-Paced Guide to Bookkeeping", "Bookkeeping"),
    ("Pathway to Junior Data Analyst", "Pathway to Junior Data Analyst"),
])
async def test_the_title_is_plain(llm, written, shown):
    fake = llm(_outline(title=written))
    assert (await outline("nursing", {"text": "nursing"}))["title"] == shown
    assert "plain" in fake.text()


TASK = "Photograph one person by a window and again facing it, then compare the two"


def _tasked(task=TASK, titles=None):
    reply = _outline(titles)
    for step in reply["steps"]:
        step["task"] = task
    return reply


def _tasks(draft):
    return [[s["name"] for s in step.problem_sets if s.get("task")] for step in draft.steps]


async def test_a_step_with_nothing_to_practise_gets_the_hands_on_task(db_session, llm):
    llm(_tasked())
    draft, _ = await _build(db_session, {"text": "portrait photography"})
    assert [s.problem_sets for s in draft.steps] == [[{"name": TASK, "task": True}]] * 6


async def test_only_problem_sets_replace_the_task(db_session, llm):
    llm(_tasked(titles=["File I/O", "Topic 2", "Topic 3", "Topic 4", "Topic 5", "Topic 6"]))
    course = Course(id="cs50p", title="CS50P", institution="Harvard", tags=["python"])
    unit = CourseUnit(position=1, title="File I/O", url="https://c.example/io",
                      problem_sets=[{"name": "Lines", "url": "https://c.example/lines"}])
    draft, _ = await _build(db_session, {"text": "python"}, courses=[course], units={"cs50p": [unit]})
    assert [bool(t) for t in _tasks(draft)] == [False, True, True, True, True, True]
    assert draft.steps[0].problem_sets == unit.problem_sets


async def test_a_general_practice_site_does_not_hide_the_task(db_session, llm):
    llm(_tasked())
    draft, _ = await _build(db_session, {"text": "python"})
    assert any(r["kind"] == "practice" for r in draft.steps[0].resources)
    assert all(_tasks(draft))


@pytest.mark.parametrize("written, stored", [
    ("", None), (None, None), (["a list"], None), ("  Sketch a pear.  ", "Sketch a pear."),
])
async def test_the_task_is_optional_and_tidied(llm, written, stored):
    llm(_tasked(written))
    result = await outline("drawing", {"text": "drawing"})
    assert result["steps"][0]["task"] == (stored or "")


async def test_a_long_task_is_cut_at_a_word(llm):
    llm(_tasked("sketch " * 40))
    task = (await outline("drawing", {"text": "drawing"}))["steps"][0]["task"]
    assert len(task) <= 160 and task.endswith("sketch\u2026")


async def test_the_prompt_asks_for_a_safe_task_with_what_they_have(llm):
    fake = llm(_outline())
    await outline("cooking", {"text": "cooking"})
    prompt = fake.text()
    assert '"task"' in prompt and "160" in prompt and "at home" in prompt
    assert "unsafe" in prompt and "observation" in prompt


@pytest.mark.parametrize("skill", ["nursing", "become a doctor", "electrician", "physiotherapy", "house wiring", "mechanical engineering"])
async def test_a_skill_with_a_gated_formal_route_only_gets_paper_tasks(llm, skill):
    fake = llm(_outline())
    await outline(skill, {"text": skill})
    prompt = fake.text().lower()
    assert "reading, observation or paper" in prompt
    assert "measure or treat a body" in prompt and "wiring" in prompt and "simulated" in prompt
    assert "do at home with what they have" not in prompt  # the hands-on wording is not sent at all


# Routes that are never gated (accounting, carpentry, computer science) count as other skills.
@pytest.mark.parametrize("skill", ["watercolour", "accounting", "carpentry", "computer science"])
async def test_other_skills_keep_hands_on_tasks(llm, skill):
    fake = llm(_outline())
    await outline(skill, {"text": skill})
    prompt = fake.text().lower()
    assert "do at home with what they have" in prompt and "simulated" not in prompt


MIXED = ["Big O in Java", "DSA using C++ full course", "Big O in Python", "Big O for everyone", "Trees in C and Python"]


@pytest.mark.parametrize("request_data", [
    {"text": "algorithms", "background": "I can write Python"},
    {"text": "algorithms", "goal": "pass a Python interview"},
    {"text": "algorithms in Python"},
])
async def test_videos_and_books_in_only_another_language_are_dropped(db_session, llm, monkeypatch, request_data):
    llm(_outline())
    monkeypatch.setattr(generated, "step_videos", _videos(*MIXED))

    async def find(skill, readings, client, db, propose, **kwargs):
        return [{"work_key": t, "title": t} for t in MIXED]

    monkeypatch.setattr(generated, "find_books", find)
    draft, _ = await _build(db_session, request_data, yt_key="key")
    kept = ["Big O in Python", "Big O for everyone", "Trees in C and Python"]
    assert [b["title"] for b in draft.books] == kept
    assert sorted(v["title"] for v in draft.steps[0].videos) == sorted(kept)


async def test_with_no_language_named_nothing_is_dropped(db_session, llm, monkeypatch):
    llm(_outline())
    monkeypatch.setattr(generated, "step_videos", _videos(*MIXED))
    draft, _ = await _build(db_session, {"text": "algorithms", "background": "I can cook"}, yt_key="key")
    assert len(draft.steps[0].videos) == len(MIXED)


def _chooser(monkeypatch, reply, outline_reply=None):
    """Answers the outline, then the one video choice."""
    asked = []

    async def call(messages, **kwargs):
        if kwargs["call_type"] == "pathway_outline":
            return outline_reply or _outline()
        asked.append((" ".join(m["content"] for m in messages), kwargs))
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def no_books(*args, **kwargs):
        return []

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", call)
    monkeypatch.setattr(generated, "find_books", no_books)
    return asked


async def test_one_request_chooses_every_video_after_the_cards(db_session, monkeypatch):
    asked = _chooser(monkeypatch, {"videos": {"1": 2, "2": 0, "3": 7, "4": "1", "5": True}})
    monkeypatch.setattr(generated, "step_videos", _videos("a", "b", "c"))
    at_hand_over, handed_videos = [], []

    async def on_step(position, step):
        at_hand_over.append((len(asked), [r for r in step.resources if r["kind"] == "video"]))

    async def on_videos(steps):
        handed_videos.append(len(steps))

    async with _client() as client:
        draft = await build_generated("watercolour", {"text": "watercolour", "goal": "Paint"}, [], {}, client,
                                      db_session, "key", on_step, platforms=PLATFORMS, on_videos=on_videos)
    assert at_hand_over == [(0, [])] * 6  # no card waited for the choice
    assert len(asked) == 1 and handed_videos == [6]
    # 1 is chosen; 2 has none; 3 to 6 are unusable or missing, so ranking gives the next unused one.
    assert _shown(draft) == [["b"], [], ["a"], ["c"], ["a"], ["a"]]
    prompt, kwargs = asked[0]
    for told in ("Step 1: Topic 1", "Goal: Understand Topic 6", "1. a (channel: a)", "3. c (channel: c)"):
        assert told in prompt
    assert kwargs["call_type"] == "video_choice" and kwargs["temperature"] == 0 and kwargs["max_retries"] == 0


async def test_the_choice_is_told_the_learners_language(db_session, monkeypatch):
    asked = _chooser(monkeypatch, {"videos": {}})
    monkeypatch.setattr(generated, "step_videos", _videos("a"))
    await _build(db_session, {"text": "data structures", "background": "I know Python"}, yt_key="key")
    assert "programming language: python" in asked[0][0]


@pytest.mark.parametrize("reply", [RuntimeError("rate limited"), ["a"], {}, {"videos": [1]}, "slow"])
async def test_a_failed_choice_uses_the_ranking_for_every_step(db_session, monkeypatch, reply):
    _chooser(monkeypatch, reply)
    if reply == "slow":
        async def slow(messages, **kwargs):
            if kwargs["call_type"] == "pathway_outline":
                return _outline()
            await asyncio.sleep(5)

        monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", slow)
        monkeypatch.setattr(generated, "CHOOSE_TIMEOUT_S", 0.05)
    monkeypatch.setattr(generated, "step_videos", _videos("a", "b"))
    draft, _ = await asyncio.wait_for(_build(db_session, {"text": "watercolour"}, yt_key="key"), 3)
    assert _shown(draft) == [["a"], ["b"], ["a"], ["a"], ["a"], ["a"]]


async def test_no_candidates_ask_nothing(db_session, monkeypatch):
    asked = _chooser(monkeypatch, {"videos": {}})
    monkeypatch.setattr(generated, "step_videos", _videos())
    await _build(db_session, {"text": "glazing"}, yt_key="key")
    assert asked == []


async def test_the_outline_may_name_a_course_that_teaches_exactly_this(llm):
    course = Course(id="cs50p", title="CS50 Python", tags=["python"])
    fake = llm({"course_id": "cs50p"})
    assert await outline("scripting", {"text": "scripting"}, [course]) == {"course_id": "cs50p"}
    assert "cs50p: CS50 Python (topics: python)" in fake.text()
    assert len(fake.calls) == 1 and fake.calls[0][1]["temperature"] == 0


@pytest.mark.parametrize("chosen", ["nope", "cs50p"])
async def test_a_course_that_was_not_offered_is_not_taken(llm, chosen):
    fake = llm({"course_id": chosen}, _outline())
    assert len((await outline("scripting", {"text": "scripting"}))["steps"]) == 6
    assert len(fake.calls) == 2


async def test_the_prompt_asks_for_the_core_topics_of_an_introductory_course(llm):
    fake = llm(_outline())
    await outline("data structures", {"text": "data structures"})
    prompt = fake.text().lower()
    assert "core topics a standard introductory course on this subject teaches, within the time available" in prompt
    assert "combine smaller topics before leaving one out" in prompt


# ---------- Complete plans: the core topics and the step that covers each ----------

SUBJECTS = ["Arrays", "Linked lists", "Hash tables", "Trees", "Sorting", "Searching"]


def _plan(topics=SUBJECTS, coverage=None, **changes):
    steps = [_step(title) for title in SUBJECTS]
    for at, fields in changes.items():
        steps[int(at[1:]) - 1] |= fields
    coverage = [(t, n) for n, t in enumerate(topics, 1)] if coverage is None else coverage
    return {"title": "DSA", "core_topics": list(topics), "steps": steps,
            "coverage": [{"topic": t, "step": n} for t, n in coverage]}


async def _asked(llm, *replies):
    fake = llm(*replies)
    result = await outline("data structures and algorithms", {"text": "data structures and algorithms"})
    return fake, result


async def test_the_prompt_asks_for_the_topics_before_the_steps(llm):
    fake, _ = await _asked(llm, _plan())
    prompt = fake.text()
    assert "6 to 12" in prompt
    shape = prompt.split("Reply with JSON only:")[1]
    assert shape.index('"core_topics"') < shape.index('"steps"') < shape.index('"coverage"')


async def test_a_complete_answer_costs_one_request(llm):
    fake, result = await _asked(llm, _plan())
    assert len(fake.calls) == 1 and set(result) == {"title", "steps"}


@pytest.mark.parametrize("field, value", [
    ("title", "Hashing with tables"), ("goal", "Store values in a hash table"),
    ("key_points", ["a", "b", "Hash tables and collisions"]),
])
async def test_a_topic_may_be_named_in_the_title_goal_or_key_points(llm, field, value):
    fake, _ = await _asked(llm, _plan(s3={"title": "Lookups", "goal": "g", field: value}))
    assert len(fake.calls) == 1


async def test_topics_combined_into_one_step_are_covered(llm):
    topics = [*SUBJECTS, "Stacks and queues", "Recursion"]
    coverage = [(t, n) for n, t in enumerate(SUBJECTS, 1)] + [("Stacks and queues", 2), ("Recursion", 4)]
    fake, _ = await _asked(llm, _plan(topics, coverage, s2={"key_points": ["Stacks", "Queues", "c"]},
                                      s4={"goal": "Walk trees recursively"}))
    assert len(fake.calls) == 1


@pytest.mark.parametrize("coverage", [
    [(t, n) for n, t in enumerate(SUBJECTS[:5], 1)],  # no step given
    [(t, n) for n, t in enumerate(SUBJECTS[:5], 1)] + [("Searching", 9)],  # no such step
    [(t, n) for n, t in enumerate(SUBJECTS[:5], 1)] + [("Searching", 1)],  # that step doesn't mention it
])
async def test_an_uncovered_topic_is_named_in_the_one_retry(llm, coverage):
    fake, result = await _asked(llm, _plan(coverage=coverage), _plan())
    assert len(fake.calls) == 2
    retry = fake.calls[1][0][-1]["content"]
    assert "Searching" in retry and "Hash tables" not in retry
    assert result["steps"][5]["title"] == "Searching"


async def test_the_skills_own_words_do_not_count_as_covering(llm):
    topics = [*SUBJECTS[:5], "Graph algorithms"]
    fake, _ = await _asked(llm, _plan(topics, s6={"goal": "Compare algorithms"}), _plan())
    assert len(fake.calls) == 2 and "Graph algorithms" in fake.calls[1][0][-1]["content"]


@pytest.mark.parametrize("topics", [[], SUBJECTS[:5]])
async def test_too_few_topics_are_asked_for_again(llm, topics):
    fake, _ = await _asked(llm, _plan(topics), _plan())
    assert len(fake.calls) == 2 and "core_topics" in fake.calls[1][0][-1]["content"]


async def test_a_plan_still_missing_a_topic_is_used_anyway(llm):
    short = _plan(coverage=[("Arrays", 1)])
    fake, result = await _asked(llm, short, short)
    assert len(fake.calls) == 2 and len(result["steps"]) == 6


@pytest.mark.parametrize("junk", [{"coverage": "all"}, {"coverage": [{"topic": "Arrays"}, 7]}, {"core_topics": 3}])
async def test_a_muddled_topic_list_never_fails_the_plan(llm, junk):
    fake, result = await _asked(llm, _plan() | junk)
    assert len(fake.calls) == 2 and len(result["steps"]) == 6


async def test_the_topic_list_is_the_courses_own_and_every_topic_gets_a_step(llm):
    # The real model dropped hash tables from its list to fit the time, and listed topics it gave no step.
    fake, _ = await _asked(llm, _plan())
    prompt = fake.text()
    assert "as the course's syllabus would, before thinking about the time available" in prompt
    assert "several topics in one step" in prompt and "none left out" in prompt


def _candidate(title, url="https://www.youtube.com/watch?v=x&list=PL1"):
    return {"kind": "video", "title": title, "url": url, "source": "c"}


async def _after_a_zero(monkeypatch, title, candidates, skill="excel"):
    """The titles a step is left with when the model answers 0 for it."""
    async def none_fits(messages, **kwargs):
        return {"videos": {"1": 0}}

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", none_fits)
    draft = StepDraft(title, "g", 1, ["a", "b", "c"])
    draft.videos = list(candidates)
    await generated._choose_videos([draft], set(), skill)
    return [v["title"] for v in draft.videos]


async def test_a_zero_keeps_a_best_video_that_shares_two_words_of_the_step(monkeypatch):
    kept = await _after_a_zero(monkeypatch, "Formulas and functions",
                               [_candidate("6-7 Formulas and functions"), _candidate("Charts")])
    assert kept == ["6-7 Formulas and functions"]


@pytest.mark.parametrize("skill, title, candidates", [
    ("excel", "Formulas and functions", [_candidate("Functions in depth")]),  # one word
    ("excel formulas", "Excel formulas and functions", [_candidate("Excel formulas and functions")]),  # the skill's
    ("excel", "Software tools", [_candidate("Software tools")]),  # generic words
    ("excel", "Formulas and functions",
     [_candidate("Charts"), _candidate("Formulas and functions")]),  # only the best-ranked counts
])
async def test_a_zero_otherwise_leaves_the_step_without(monkeypatch, skill, title, candidates):
    assert await _after_a_zero(monkeypatch, title, candidates, skill) == []
