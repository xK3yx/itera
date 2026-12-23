"""The guide: what it is told, what it streams, and which of its suggestions may become links."""
import json
import logging
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import delete, func, select

from app.guide import context, suggest
from app.models.llm_call_log import LLMCallLog
from app.models.message import Message
from app.models.pathway import Pathway, PathwayBook, PathwayStep
from app.models.progress import RecallEntry
from app.models.session import Session
from app.models.user import User
from app.pathways import service as pathways
from app.routers import guide
from app.services import llm_tracker
from app.services.llm_client import DailyLimitError
from tests.conftest import register

pytestmark = pytest.mark.asyncio

PID = "abcdefghijklmnopqrstuv"
LIVE, DEAD = "https://live.example/loops", "https://dead.example/loops"


class Model:
    """Stands in for the providers' streams. `calls` holds the messages of each call."""

    def __init__(self):
        self.calls, self.chunks, self.available = [], ["Try ", "the loops ", "chapter."], True

    async def stream(self, messages, temperature, max_tokens):
        self.calls.append(messages)
        for chunk in self.chunks:
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk

    @property
    def prompt(self) -> str:
        return "\n".join(m["content"] for m in self.calls[-1])


class Web:
    """The internet: live pages, Open Library, and what was asked for."""

    def __init__(self):
        self.requests, self.library_down, self.redirect = [], False, {}

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(str(request.url))
        if request.url.host == "openlibrary.org":
            if self.library_down:
                raise httpx.ConnectError("down", request=request)
            if request.url.params["title"] != "Python Crash Course":
                return httpx.Response(200, json={"docs": []})
            return httpx.Response(200, json={"docs": [
                {"key": "/works/OL1W", "title": "Python Crash Course", "author_name": ["Eric Matthes"]}]})
        if str(request.url) in self.redirect:
            return httpx.Response(302, headers={"Location": self.redirect[str(request.url)]})
        return httpx.Response(200 if request.url.host == "live.example" else 404)


@pytest.fixture(autouse=True)
def model(monkeypatch):
    fake = Model()

    async def available():
        return fake.available

    monkeypatch.setattr(pathways, "llm_available", available)
    monkeypatch.setattr(llm_tracker, "_PROVIDER_STREAMS", {"groq": fake.stream, "ollama": fake.stream})
    return fake


@pytest.fixture(autouse=True)
def web(monkeypatch):
    fake = Web()
    hosts = {"live.example": "93.184.216.34", "dead.example": "93.184.216.34", "openlibrary.org": "207.241.224.2",
             "intranet.example": "10.0.0.5"}

    async def resolve(host):
        if host not in hosts:
            raise OSError("unknown host")
        return [hosts[host]]

    monkeypatch.setattr(suggest, "resolve", resolve)
    real = suggest.new_client
    monkeypatch.setattr(suggest, "new_client", lambda: real(transport=httpx.MockTransport(fake.handle)))
    return fake


@pytest.fixture(autouse=True)
def same_database(monkeypatch, db_session):
    @asynccontextmanager
    async def factory():
        yield db_session

    monkeypatch.setattr(guide, "session_factory", factory)


def page(step: str, kind: str) -> str:
    return f"https://live.example/{step.lower()}/{kind}"


async def seed(db, client):
    """alice's pathway: Functions recalled partly, Loops missed twice, Files not started."""
    alice = await register(client, "a@example.com", "alice")
    bob = await register(client, "b@example.com", "bob")
    user_id = (await db.execute(select(User.id).where(User.username == "alice"))).scalar_one()
    ids = [str(uuid.uuid4()) for _ in range(3)]
    db.add(Pathway(
        id=PID, owner_id=user_id, skill="python",
        request={"text": "python", "background": "career switcher", "hours_per_week": 5, "weeks": 26},
        kind="anchored", title="CS50P", status="ready",
        steps=[PathwayStep(id=ids[n], position=n + 1, title=title, goal=f"learn {title.lower()}", hours=2,
                           key_points=["a", "b", "c"],
                           resources=[{"kind": "lecture", "title": f"{title} lecture", "url": page(title, "lecture"),
                                       "source": "CS50"}],
                           problem_sets=[{"name": f"{title} set", "url": page(title, "set")}])
               for n, title in enumerate(["Functions", "Loops", "Files"])],
    ))
    await db.commit()
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for n, (step, title, mark, text) in enumerate((
        (0, "Functions", "partly", "my note about functions"),
        (1, "Loops", "missed", "my note about loops"),
        (1, "Loops", "missed", "another loops note"),
    )):
        db.add(RecallEntry(id=str(uuid.uuid4()), user_id=user_id, pathway_id=PID, step_id=ids[step],
                           step_position=step + 1, step_title=title, text=text, built=None, mark=mark,
                           feedback=None, created_at=start + timedelta(days=n)))
    await db.commit()
    return alice, bob


async def ask(client, headers, message="What should I read?", **body):
    return await client.post(f"/api/guide/pathways/{PID}", json={"message": message, **body}, headers=headers)


async def events(client, headers, *args, **body) -> list[dict]:
    res = await ask(client, headers, *args, **body)
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]


def streamed(got):
    return "".join(e["text"] for e in got if e["type"] == "token")


async def conversation(client, headers):
    res = await client.get(f"/api/guide/pathways/{PID}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


async def count(db, model):
    return await db.scalar(select(func.count()).select_from(model))


async def test_tokens_then_done_and_both_messages_are_saved(client, db_session, model):
    alice, _ = await seed(db_session, client)
    got = await events(client, alice)
    assert [e["type"] for e in got] == ["token", "token", "token", "done"]
    assert streamed(got) == "Try the loops chapter."
    assert got[-1]["links"] == [] and got[-1]["books"] == []

    model.chunks = ["And then files."]
    await events(client, alice, "And after that?")
    assert await count(db_session, Session) == 1
    saved = await conversation(client, alice)
    assert [(m["role"], m["content"]) for m in saved] == [
        ("user", "What should I read?"), ("assistant", "Try the loops chapter."),
        ("user", "And after that?"), ("assistant", "And then files.")]
    assert saved[1]["links"] == [] and saved[1]["books"] == [] and "links" not in saved[0]
    assert all(m["created_at"] for m in saved)
    # the second question carries the first exchange
    assert [m["role"] for m in model.calls[-1]] == ["system", "user", "assistant", "user"]
    assert await count(db_session, LLMCallLog) == 2
    assert {r for r in (await db_session.scalars(select(LLMCallLog.call_type)))} == {"guide"}


async def test_the_model_knows_the_learner_but_not_their_notes(client, db_session, model):
    alice, _ = await seed(db_session, client)
    await events(client, alice)
    for expected in ("career switcher", "5 hours a week", "Loops", "learn loops", "Missed: Loops twice",
                     "Partly: Functions", "Loops [current"):
        assert expected in model.prompt
    assert "note about" not in model.prompt and "loops note" not in model.prompt


async def test_the_model_is_given_the_pathways_own_material(client, db_session, model):
    """In full for the step they are on and the ones they missed, by title for the rest. Loops, only ever
    missed, is both."""
    alice, _ = await seed(db_session, client)
    await events(client, alice, "I keep missing Loops. What should I read?")
    for expected in ("Loops lecture", "Loops set", page("Loops", "lecture"), page("Loops", "set")):
        assert expected in model.prompt
    for step in ("Functions", "Files"):  # recalled, not started
        assert f"{step} lecture" in model.prompt and f"{step} set" in model.prompt
        assert page(step, "lecture") not in model.prompt and page(step, "set") not in model.prompt
    # each step's material sits under that step
    loops = model.prompt.split("2. Loops")[1].split("3. Files")[0]
    assert "Loops set" in loops and "Files set" not in loops and "Functions set" not in loops
    rules = model.calls[-1][0]["content"]
    assert "Suggest these first" in rules and "Name a problem set only if" in rules
    assert "never say what is inside" in rules  # it made up the exercises in CS50P's Problem Set 1


async def step_ids(db) -> list[str]:
    return [str(i) for i in await db.scalars(select(PathwayStep.id).order_by(PathwayStep.position))]


async def test_the_open_step_gets_its_links_and_is_what_this_step_means(client, db_session, model):
    """With nothing missed, the first step is the current one. It is not the one on screen."""
    alice, _ = await seed(db_session, client)
    await db_session.execute(delete(RecallEntry))
    await db_session.commit()
    await events(client, alice, "Explain this step", step_id=(await step_ids(db_session))[1])
    assert page("Loops", "lecture") in model.prompt and page("Loops", "set") in model.prompt
    for step in ("Functions", "Files"):
        assert page(step, "lecture") not in model.prompt and page(step, "set") not in model.prompt
    about = model.calls[-1][0]["content"]
    assert 'The learner has step 2, "Loops", open. "This step" means that one.' in about
    assert "Never offer a link listed under one step as another step's lesson" in about


async def test_the_pathways_practice_sites_come_with_their_links(client, db_session, model):
    alice, _ = await seed(db_session, client)
    first = (await db_session.scalars(select(PathwayStep).where(PathwayStep.position == 1))).one()
    first.resources = [*first.resources, {"kind": "practice", "title": "Exercism",
                                          "url": "https://live.example/exercism", "source": "Exercism"}]
    await db_session.commit()
    await events(client, alice, step_id=(await step_ids(db_session))[2])
    assert "Practice sites for this pathway: Exercism <https://live.example/exercism>" in model.prompt


async def test_the_open_step_must_be_on_this_pathway(client, db_session, model):
    alice, _ = await seed(db_session, client)
    res = await ask(client, alice, step_id=str(uuid.uuid4()))
    assert res.status_code == 404 and res.json()["detail"] == "That step isn't on this pathway."
    assert model.calls == [] and await count(db_session, Message) == 0


async def test_asking_again_after_a_dropped_reply_saves_the_question_once(client, db_session, model):
    alice, _ = await seed(db_session, client)
    model.chunks = [RuntimeError("cut")]
    await events(client, alice, "Why loops?")
    model.chunks = ["Because."]
    await events(client, alice, "Why loops?")
    assert [(m["role"], m["content"]) for m in await conversation(client, alice)] == [
        ("user", "Why loops?"), ("assistant", "Because.")]
    assert [m["role"] for m in model.calls[-1]] == ["system", "user"]  # nor is it sent to the model twice

    await events(client, alice, "Why loops?")  # asked again once answered: a new question
    assert [m["role"] for m in await conversation(client, alice)] == ["user", "assistant"] * 2


async def test_notes_are_included_when_ticked(client, db_session, model):
    alice, _ = await seed(db_session, client)
    await events(client, alice, include_notes=True)
    assert "my note about loops" in model.prompt and "another loops note" in model.prompt


async def test_only_checked_suggestions_are_verified(client, db_session, model):
    alice, _ = await seed(db_session, client)
    books = json.dumps([{"title": "Python Crash Course", "author": "Eric Matthes"},
                        {"title": "Loops of the Ancients", "author": "A. Nobody"}])
    reply = f"Read [this]({LIVE}) or {DEAD}.\n\n```books\n{books}\n```"
    model.chunks = [reply[i:i + 4] for i in range(0, len(reply), 4)]  # the fence arrives in pieces
    got = await events(client, alice)

    assert got[-1]["links"] == [{"url": LIVE, "verified": True}, {"url": DEAD, "verified": False}]
    assert got[-1]["books"] == [
        {"title": "Python Crash Course", "author": "Eric Matthes", "verified": True,
         "url": "https://openlibrary.org/works/OL1W"},
        {"title": "Loops of the Ancients", "author": "A. Nobody", "verified": False},
    ]
    assert "```" not in streamed(got) and "Ancients" not in streamed(got)
    saved = (await conversation(client, alice))[-1]
    assert saved["content"] == f"Read [this]({LIVE}) or {DEAD}."
    assert (saved["links"], saved["books"]) == (got[-1]["links"], got[-1]["books"])


async def test_open_library_down_leaves_books_unverified(client, db_session, model, web):
    alice, _ = await seed(db_session, client)
    web.library_down = True
    model.chunks = ['Read it.\n```books\n[{"title": "Python Crash Course", "author": "Eric Matthes"}]\n```']
    got = await events(client, alice)
    assert got[-1]["type"] == "done"
    assert got[-1]["books"] == [{"title": "Python Crash Course", "author": "Eric Matthes", "verified": False}]


OWN = "https://openlibrary.org/works/OL9W"


@pytest.mark.parametrize("title, author, verified", [
    ("Theoretical Neuroscience", "Peter Dayan and Laurence F. Abbott", True),
    ("Theoretical neuroscience: computational models", "L. F. Abbott", True),
    ("Neuroscience", "Peter Dayan", False),  # another book
    ("Theoretical Neuroscience", "Eric Kandel", False),
])
async def test_a_book_of_the_pathway_is_checked_there_first(client, db_session, model, web, title, author, verified):
    alice, _ = await seed(db_session, client)
    db_session.add(PathwayBook(pathway_id=PID, position=1, work_key="/works/OL9W",
                               title="Theoretical Neuroscience: Computational and Mathematical Modeling",
                               authors=["Peter Dayan", "Laurence F. Abbott"], url=OWN))
    await db_session.commit()
    web.library_down = True  # Open Library is only asked about a book the pathway doesn't have
    model.chunks = [f'Read it.\n```books\n{json.dumps([{"title": title, "author": author}])}\n```']
    got = await events(client, alice)
    assert got[-1]["books"] == [{"title": title, "author": author, "verified": verified,
                                 **({"url": OWN} if verified else {})}]


async def test_private_addresses_are_never_fetched(client, db_session, model, web):
    """The learner steers what the model writes, so its links must not make the server look inside."""
    alice, _ = await seed(db_session, client)
    urls = ["http://127.0.0.1:8000/admin", "http://169.254.169.254/latest", "http://intranet.example/x",
            "http://[::1]/y"]
    web.redirect = {"https://live.example/go": "http://10.0.0.5/secret"}
    model.chunks = [" ".join([*urls, "https://live.example/go"])]
    got = await events(client, alice)
    assert [link["verified"] for link in got[-1]["links"]] == [False] * 5
    assert web.requests == ["https://live.example/go"]


async def test_a_failing_model_keeps_the_question(client, db_session, model):
    alice, _ = await seed(db_session, client)
    model.chunks = ["Well, ", RuntimeError("secret provider detail")]
    got = await events(client, alice)
    assert [e["type"] for e in got] == ["token", "error"]
    assert "secret" not in got[-1]["message"]
    assert [m["role"] for m in await conversation(client, alice)] == ["user"]
    assert await count(db_session, LLMCallLog) == 1


async def test_no_model_means_no_guide(client, db_session, model):
    alice, _ = await seed(db_session, client)
    assert (await client.get("/api/guide/available")).json() == {"available": True}
    model.available = False
    assert (await client.get("/api/guide/available")).json() == {"available": False}
    res = await ask(client, alice)
    assert res.status_code == 503 and res.json()["detail"]
    assert await count(db_session, Message) == 0


async def test_who_may_ask_and_what(client, db_session, model):
    alice, bob = await seed(db_session, client)
    assert (await ask(client, {})).status_code == 401
    assert (await ask(client, bob)).status_code == 404
    assert (await client.get(f"/api/guide/pathways/{PID}", headers=bob)).status_code == 404
    assert (await ask(client, alice, "   ")).status_code == 422
    assert (await ask(client, alice, "x" * 2001)).status_code == 422
    assert model.calls == []
    assert await conversation(client, alice) == []


# ---------- Reading the model's reply ----------

async def test_extract():
    wiki = "https://en.wikipedia.org/wiki/Loop_(statement)"
    text, urls, books = suggest.extract(
        f"See {wiki}, or (https://live.example/a). Again: <{wiki}>.\n```books\n"
        '{"books": [{"title": "A", "author": "B"}, {"title": "no author"}, "junk"]}\n```')
    assert text == f"See {wiki}, or (https://live.example/a). Again: <{wiki}>."
    assert urls == [wiki, "https://live.example/a"]
    assert books == [{"title": "A", "author": "B"}]


@pytest.mark.parametrize("block", ['```books\n[{"title": "A", "auth', "```books\nnot json\n```"])
async def test_extract_drops_a_broken_books_block(block):
    assert suggest.extract(f"Hello.\n{block}") == ("Hello.", [], [])


async def test_extract_splits_a_link_whose_text_is_its_url():
    url = "https://live.example/a"
    assert suggest.extract(f"[{url}]({url})")[1] == [url]


async def test_extract_keeps_three_books():
    block = json.dumps([{"title": str(n), "author": "x"} for n in range(5)])
    assert len(suggest.extract(f"```books\n{block}\n```")[2]) == 3


# ---------- What the call log keeps ----------

SECRET = "my own words about loops"


def assert_metrics_only(log, success):
    kept = json.dumps([log.prompt_messages, log.raw_response, log.error_message, log.hallucination_flags])
    assert SECRET not in kept and "2030" not in kept
    assert (log.prompt_messages, log.raw_response) == ([], "")
    assert log.parsed_successfully is success
    assert log.model_used and log.provider and log.latency_ms is not None and log.tokens_total > 0
    assert bool(log.error_message) is not success


@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize("call_type", ["guide", "recall_feedback"])
async def test_the_log_keeps_no_learner_text(monkeypatch, db_session, call_type, fails):
    """A provider's error can quote the request, so it is not kept either."""
    messages = [{"role": "user", "content": SECRET}]
    reply = f"You said: {SECRET}. Come back in 2030."

    async def stream(messages, temperature, max_tokens):
        yield reply
        if fails:
            raise RuntimeError(f"bad request: {SECRET}")

    async def call(messages, temperature, max_tokens, **_):
        if fails:
            raise RuntimeError(f"bad request: {SECRET}")
        return reply, "some-model", "groq"

    if call_type == "guide":  # streamed
        monkeypatch.setattr(llm_tracker, "_PROVIDER_STREAMS", {"groq": stream, "ollama": stream})
        run = collect(llm_tracker.tracked_llm_stream(messages, call_type, db=db_session))
    else:
        monkeypatch.setattr(llm_tracker, "_PROVIDER_CALLS", {"groq": call, "ollama": call})
        run = llm_tracker.tracked_llm_call(messages, call_type, db=db_session)
    if fails:
        with pytest.raises(RuntimeError):
            await run
    else:
        await run
    await db_session.commit()
    assert_metrics_only((await db_session.scalars(select(LLMCallLog))).one(), not fails)


@pytest.mark.parametrize("call_type", ["guide", "recall_feedback"])
async def test_server_logs_quote_no_learner_text_when_a_call_fails(monkeypatch, caplog, call_type):
    """A provider's error and a broken reply can both repeat what the learner wrote."""
    async def stream(messages, temperature, max_tokens):
        raise RuntimeError(f"bad request: {SECRET}")
        yield

    async def refuse(messages, temperature, max_tokens, **_):
        raise RuntimeError(f"bad request: {SECRET}")

    async def garble(messages, temperature, max_tokens, **_):
        return f"not json, {SECRET}, see you in 2030", "some-model", "groq"

    order = property(lambda self: ["groq", "ollama"])  # so the fallback warning is exercised too
    from app.config import get_settings
    monkeypatch.setattr(type(get_settings()), "llm_provider_order", order)
    messages = [{"role": "user", "content": SECRET}]
    caplog.set_level("DEBUG")
    log = logging.getLogger("test")
    for provider in (refuse, garble):
        monkeypatch.setattr(llm_tracker, "_PROVIDER_CALLS", {"groq": provider, "ollama": provider})
        monkeypatch.setattr(llm_tracker, "_PROVIDER_STREAMS", {"groq": stream, "ollama": stream})
        try:
            if call_type == "guide":
                await collect(llm_tracker.tracked_llm_stream(messages, call_type))
            else:
                await llm_tracker.tracked_llm_call_with_json_retry(messages, call_type, max_retries=1)
        except Exception:
            log.exception("as the routers do")
    assert "failed" in caplog.text
    assert SECRET not in caplog.text and "2030" not in caplog.text


async def test_other_calls_keep_their_text(monkeypatch, db_session):
    async def call(messages, temperature, max_tokens, **_):
        return "an answer", "some-model", "groq"

    monkeypatch.setattr(llm_tracker, "_PROVIDER_CALLS", {"groq": call, "ollama": call})
    await llm_tracker.tracked_llm_call([{"role": "user", "content": "a skill"}], "step_outline", db=db_session)
    await db_session.commit()
    log = (await db_session.scalars(select(LLMCallLog))).one()
    assert (log.prompt_messages[0]["content"], log.raw_response) == ("a skill", "an answer")


# ---------- The tracked stream ----------

async def collect(stream):
    return [piece async for piece in stream]


def providers(monkeypatch, groq, ollama):
    from app.config import get_settings

    settings = get_settings().model_copy(update={"groq_api_key": "k", "llm_primary": "groq"})
    monkeypatch.setattr(llm_tracker, "get_settings", lambda: settings)

    def stream(chunks):
        async def run(messages, temperature, max_tokens):
            for chunk in chunks:
                if isinstance(chunk, Exception):
                    raise chunk
                yield chunk
        return run

    monkeypatch.setattr(llm_tracker, "_PROVIDER_STREAMS", {"groq": stream(groq), "ollama": stream(ollama)})


async def test_stream_falls_back_before_the_first_token(monkeypatch, db_session):
    providers(monkeypatch, [RuntimeError("429")], ["ok"])
    assert await collect(llm_tracker.tracked_llm_stream([], "other", db=db_session)) == ["ok"]
    await db_session.commit()
    log = (await db_session.scalars(select(LLMCallLog))).one()
    assert (log.provider, log.raw_response, log.parsed_successfully) == ("ollama", "ok", True)


async def test_stream_does_not_switch_models_mid_answer(monkeypatch, db_session):
    providers(monkeypatch, ["half ", RuntimeError("cut")], ["another answer"])
    got = []
    with pytest.raises(RuntimeError):
        async for piece in llm_tracker.tracked_llm_stream([], "other", db=db_session):
            got.append(piece)
    assert got == ["half "]
    await db_session.commit()
    log = (await db_session.scalars(select(LLMCallLog))).one()
    assert (log.provider, log.raw_response, log.parsed_successfully) == ("groq", "half ", False)


async def test_an_empty_answer_is_a_failure(monkeypatch):
    providers(monkeypatch, [], [])
    with pytest.raises(RuntimeError):
        await collect(llm_tracker.tracked_llm_stream([], "guide"))


@pytest.mark.parametrize("open_step", ["s1", None])
def test_a_hands_on_task_has_no_link_to_give_the_guide(open_step):
    step = SimpleNamespace(id="s1", position=1, title="Shaping", goal="Shape a loaf", key_points=[], resources=[],
                           problem_sets=[{"name": "Shape two loaves", "task": True}])
    pathway = SimpleNamespace(request={"text": "sourdough"}, title="Sourdough", steps=[step])
    states = {"s1": {"state": "current", "last_mark": None}}
    assert "Problem sets: Shape two loaves" in context.build(pathway, states, [], False, open_step)


def test_the_guide_is_asked_for_lists_and_code_blocks_not_tables():
    from app.routers.guide import SYSTEM
    prompt = SYSTEM.lower()
    assert "short paragraphs, lists and fenced code blocks" in prompt
    assert "never tables" in prompt and "at most 120 words" in prompt
    assert "plain text" in prompt and "o(n^2)" in prompt and "never latex" in prompt


async def test_a_used_up_day_is_said_in_the_guide(client, db_session, model):
    alice, _ = await seed(db_session, client)
    model.chunks = [DailyLimitError()]
    got = await events(client, alice)
    assert got == [{"type": "error", "message": str(DailyLimitError())}]
    assert [m["role"] for m in await conversation(client, alice)] == ["user"]


async def test_the_guides_reply_has_an_output_limit(monkeypatch, client, db_session, model):
    asked, stream = [], llm_tracker.tracked_llm_stream

    def watch(messages, **kwargs):
        asked.append(kwargs.get("max_tokens"))
        return stream(messages, **kwargs)

    monkeypatch.setattr(llm_tracker, "tracked_llm_stream", watch)
    alice, _ = await seed(db_session, client)
    await events(client, alice)
    assert asked == [450]
