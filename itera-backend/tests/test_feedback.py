"""Optional AI feedback, grounded in the step's key points."""
import json
import uuid

import pytest

from app.pathways import service as pathway_service
from app.progress import feedback
from app.services import llm_tracker
from app.services.llm_client import DailyLimitError
from tests.test_recall_api import progress, recall, seed

pytestmark = pytest.mark.asyncio

NO_LLM = "AI feedback needs a Groq key or a local Ollama. Your self-check is saved."


class Llm:
    """Stands in for the provider, so the real JSON parsing and retry run."""

    def __init__(self):
        self.replies, self.calls, self.available = [], [], True

    def say(self, *replies):
        self.replies = [r if isinstance(r, (str, Exception)) else json.dumps(r) for r in replies]


@pytest.fixture
def llm(monkeypatch):
    fake = Llm()

    async def providers(messages, temperature, max_tokens, call_type):
        fake.calls.append({"messages": messages, "temperature": temperature, "max_tokens": max_tokens})
        reply = fake.replies[min(len(fake.calls), len(fake.replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply, "fake-model", "fake"

    async def available():
        return fake.available

    monkeypatch.setattr(llm_tracker, "_call_providers", providers)
    monkeypatch.setattr(pathway_service, "llm_available", available)
    return fake


async def entry(client, db):
    """alice's recall of step 1, which has key points a, b, c, and one more here: d."""
    alice, bob, ids = await seed(db, client)
    step = await db.get(pathway_service.PathwayStep, ids[0])
    step.key_points = ["a", "b", "c", "d"]
    await db.commit()
    res = await recall(client, ids[0], alice, text="Functions name work", built="a greeter")
    return alice, bob, ids, res.json()["entry"]["id"]


async def ask(client, entry_id, headers):
    return await client.post(f"/api/progress/entries/{entry_id}/feedback", headers=headers)


async def test_feedback_is_graded_and_returned(client, db_session, llm):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say({"covered": [0, 2], "missed": [1, 3], "advice": "  Say what b means.  "})
    res = await ask(client, entry_id, alice)
    assert res.status_code == 200, res.text
    assert res.json() == {"feedback": {"covered": [0, 2], "missed": [1, 3], "advice": "Say what b means."}}

    call = llm.calls[0]
    assert call["temperature"] == 0
    assert call["max_tokens"] >= 1500
    prompt = " ".join(m["content"] for m in call["messages"])
    for part in ("0. a", "3. d", "Functions name work", "a greeter"):
        assert part in prompt


@pytest.mark.parametrize("covered, shown", [
    ([0, 1, 2, 3], "You explained a clearly."),
    ([0, 1], "Revisit c."),
], ids=["every point", "some points"])
async def test_the_advice_is_praise_only_when_every_point_is_covered(client, db_session, llm, covered, shown):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say({"covered": covered, "missed": [], "praise": " You explained a clearly. ", "advice": "Revisit c."})
    assert (await ask(client, entry_id, alice)).json()["feedback"]["advice"] == shown
    prompt = llm.calls[0]["messages"][0]["content"]
    assert '"praise"' in prompt and "explained well" in prompt


async def test_a_second_request_returns_the_saved_feedback(client, db_session, llm):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say({"covered": [0], "missed": [1, 2, 3], "advice": "More."})
    first = (await ask(client, entry_id, alice)).json()
    llm.available = False  # saved feedback needs no model
    assert (await ask(client, entry_id, alice)).json() == first
    assert len(llm.calls) == 1


async def test_odd_indexes_are_cleaned_and_advice_is_trimmed(client, db_session, llm):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say({"covered": [0, 0, 7, -1, "1", True], "missed": [], "advice": "x" * 500})
    feedback = (await ask(client, entry_id, alice)).json()["feedback"]
    assert (feedback["covered"], feedback["missed"]) == ([0], [1, 2, 3])
    assert len(feedback["advice"]) == 300


async def test_a_point_in_both_lists_counts_as_missed(client, db_session, llm):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say({"covered": [0, 1], "missed": [1], "advice": "ok"})
    feedback = (await ask(client, entry_id, alice)).json()["feedback"]
    assert (feedback["covered"], feedback["missed"]) == ([0], [1, 2, 3])


async def test_bad_json_is_retried_once(client, db_session, llm):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say("sure, here you go", {"covered": [0], "missed": [], "advice": "ok"})
    assert (await ask(client, entry_id, alice)).status_code == 200
    assert len(llm.calls) == 2


@pytest.mark.parametrize("reply, calls", [
    ("plain words, no JSON", 2),
    ({"verdict": "great"}, 1),  # JSON, but not a grade: never store "you missed everything"
    (RuntimeError("429 rate limited"), 1),
], ids=["not JSON twice", "wrong shape", "provider down"])
async def test_a_failed_grade_is_a_readable_502_and_the_entry_stays(client, db_session, llm, reply, calls):
    alice, _, ids, entry_id = await entry(client, db_session)
    llm.say(reply)
    res = await ask(client, entry_id, alice)
    assert res.status_code == 502
    assert res.json()["detail"] == "AI feedback didn't work this time. Your self-check is saved; try again."
    assert len(llm.calls) == calls
    assert (await progress(client, alice))["steps"][ids[0]]["entries"] == 1
    llm.say({"covered": [0], "missed": [], "advice": "ok"})
    llm.calls.clear()
    assert (await ask(client, entry_id, alice)).status_code == 200  # nothing half-saved


async def test_without_a_model(client, db_session, llm):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.available = False
    res = await ask(client, entry_id, alice)
    assert (res.status_code, res.json()["detail"]) == (503, NO_LLM)
    assert llm.calls == []


async def test_only_the_entry_owner(client, db_session, llm):
    alice, bob, _, entry_id = await entry(client, db_session)
    assert (await ask(client, entry_id, {})).status_code == 401
    assert (await ask(client, entry_id, bob)).status_code == 404
    assert (await ask(client, str(uuid.uuid4()), alice)).status_code == 404
    assert llm.calls == []


def _listed(point, **said):
    return {"point": point, "items": [{"item": item, "mentioned": m} for item, m in said.items()]}


CLASSES = "Common complexity classes (O(1), O(log n), O(n), O(n log n), O(n\u00b2))"


@pytest.fixture
def classes(monkeypatch):
    """Grades one listed point, with the model calling it covered whatever was mentioned."""
    async def run(mentioned, advice="Nothing."):
        items = ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n\u00b2)"]

        async def reply(messages, **kwargs):
            return {"covered": [0], "missed": [], "praise": "You named growth rates.", "advice": advice,
                    "lists": [{"point": 0, "items": [{"item": i, "mentioned": i in mentioned} for i in items]}]}

        monkeypatch.setattr(feedback, "tracked_llm_call_with_json_retry", reply)
        return await feedback.grade([CLASSES], "O(n) and O(n^2)", None)

    return run


async def test_two_of_five_listed_items_is_missed_and_the_rest_are_named(classes):
    result = await classes({"O(n)", "O(n\u00b2)"})
    assert (result["covered"], result["missed"]) == ([], [0])
    assert result["advice"] == "Still to recall: O(1), O(log n), O(n log n)."


async def test_more_than_half_is_covered_and_what_is_left_is_still_named(classes):
    result = await classes({"O(1)", "O(n)", "O(n\u00b2)"})
    assert (result["covered"], result["missed"]) == ([0], [])
    assert result["advice"] == "Still to recall: O(log n), O(n log n)."


async def test_every_listed_item_leaves_only_praise(classes):
    result = await classes({"O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n\u00b2)"})
    assert (result["covered"], result["advice"]) == ([0], "You named growth rates.")


async def test_exactly_half_is_missed_and_other_advice_is_kept(client, db_session, llm):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say({"covered": [0, 1], "missed": [2, 3], "advice": "Say what c means.",
             "lists": [_listed(1, push=True, pop=False)]})
    got = (await ask(client, entry_id, alice)).json()["feedback"]
    assert (got["covered"], got["missed"]) == ([0], [1, 2, 3])
    assert got["advice"] == "Still to recall: pop. Say what c means."


@pytest.mark.parametrize("lists", [
    None, "all", [None], [_listed(9, a=False, b=False)], [_listed(0, only=False)],
    [{"point": 0, "items": [{"item": "a", "mentioned": "no"}, {"item": "b", "mentioned": "no"}]}],
])
async def test_an_unusable_list_leaves_the_models_grade(client, db_session, llm, lists):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say({"covered": [0], "missed": [1, 2, 3], "advice": "Say b.", "lists": lists})
    got = (await ask(client, entry_id, alice)).json()["feedback"]
    assert (got["covered"], got["advice"]) == ([0], "Say b.")


def test_the_prompt_asks_for_the_items_and_leaves_the_count_to_the_code():
    prompt = feedback.SYSTEM.lower()
    assert '"lists"' in prompt and '"mentioned"' in prompt
    assert "most of them" not in prompt and "advice names the missing ones" not in prompt


async def test_a_used_up_day_is_said_instead_of_a_general_error(client, db_session, llm):
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say(DailyLimitError())
    res = await ask(client, entry_id, alice)
    assert (res.status_code, res.json()["detail"]) == (429, str(DailyLimitError()))
