"""Recall, step progress, and who may see them."""
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models.pathway import Pathway, PathwayStep
from app.models.progress import RecallEntry, ReviewCard
from app.models.user import User
from app.services import llm_tracker
from tests.conftest import register

pytestmark = pytest.mark.asyncio

PID = "abcdefghijklmnopqrstuv"


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    async def fail(*args, **kwargs):
        raise AssertionError("recall must not call an LLM")

    monkeypatch.setattr(llm_tracker, "_call_providers", fail)


async def seed(db, client, owner=True, **fields):
    """alice (the owner) and bob, and a three-step pathway. Returns (alice, bob, step ids)."""
    alice = await register(client, "a@example.com", "alice")
    bob = await register(client, "b@example.com", "bob")
    owner_id = (await db.execute(select(User.id).where(User.username == "alice"))).scalar_one() if owner else None
    ids = [str(uuid.uuid4()) for _ in range(3)]
    fields = {"status": "ready", **fields}
    db.add(Pathway(
        id=PID, owner_id=owner_id, skill="python", request={"text": "python"}, kind="anchored", title="CS50P",
        steps=[PathwayStep(id=ids[n], position=n + 1, title=title, goal="g", hours=2, key_points=["a", "b", "c"],
                           problem_sets=[{"title": "p0"}, {"title": "p1"}])
               for n, title in enumerate(["Functions", "Loops", "Files"])],
        **fields,
    ))
    await db.commit()
    return alice, bob, ids


async def recall(client, step_id, headers, text="Functions name a piece of work", mark="got", pid=PID, **body):
    return await client.post(f"/api/progress/pathways/{pid}/steps/{step_id}/recall",
                             json={"text": text, "mark": mark, **body}, headers=headers)


async def progress(client, headers, pid=PID):
    res = await client.get(f"/api/progress/pathways/{pid}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


async def count(db, model):
    return await db.scalar(select(func.count()).select_from(model))


def when(value):
    return datetime.fromisoformat(value).replace(tzinfo=None)  # SQLite forgets the time zone


async def test_first_got_it(client, db_session):
    alice, _, ids = await seed(db_session, client)
    res = await recall(client, ids[0], alice, built="  a greeting function  ")
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["step_state"] == "recalled"
    assert (data["entry"]["mark"], data["entry"]["step_title"], data["entry"]["step_position"]) == (
        "got", "Functions", 1)
    assert data["entry"]["built"] == "a greeting function"
    assert data["entry"]["feedback"] is None
    assert data["card"]["box"] == 2
    assert when(data["card"]["due_at"]) - when(data["entry"]["created_at"]) == timedelta(days=3)

    states = (await progress(client, alice))["steps"]
    assert [states[i]["state"] for i in ids] == ["recalled", "current", "not_started"]
    assert states[ids[0]]["entries"] == 1
    assert (states[ids[0]]["last_mark"], states[ids[0]]["box"], states[ids[0]]["checks"]) == ("got", 2, [])
    assert states[ids[1]] == {"state": "current", "entries": 0, "last_mark": None, "box": None,
                              "due_at": None, "learned_at": None, "checks": []}


async def test_a_missed_card_is_not_a_recalled_one(client, db_session):
    alice, _, ids = await seed(db_session, client)
    assert (await recall(client, ids[0], alice, mark="missed")).json()["step_state"] == "current"
    states = (await progress(client, alice))["steps"]
    assert [states[i]["state"] for i in ids] == ["current", "not_started", "not_started"]
    assert (states[ids[0]]["entries"], states[ids[0]]["last_mark"], states[ids[0]]["box"]) == (1, "missed", 1)

    # Missed on a later step: still not recalled, and only the first such step is current.
    assert (await recall(client, ids[1], alice, mark="missed")).json()["step_state"] == "not_started"
    # Once it has one Got it or Partly it stays recalled, whatever comes after.
    assert (await recall(client, ids[0], alice, mark="partly")).json()["step_state"] == "recalled"
    assert (await recall(client, ids[0], alice, mark="missed")).json()["step_state"] == "recalled"


async def test_two_recalls_the_same_day_are_both_saved_and_both_move_the_card(client, db_session):
    alice, _, ids = await seed(db_session, client)
    await recall(client, ids[0], alice)
    latest = (await recall(client, ids[0], alice, text="second go")).json()
    assert latest["card"]["box"] == 3
    assert when(latest["card"]["due_at"]) - when(latest["entry"]["created_at"]) == timedelta(days=7)
    assert await count(db_session, RecallEntry) == 2
    assert await count(db_session, ReviewCard) == 1
    assert (await progress(client, alice))["steps"][ids[0]]["entries"] == 2


async def test_got_it_from_the_last_box_is_learned(client, db_session):
    alice, _, ids = await seed(db_session, client)
    for _ in range(4):  # boxes 2, 3, 4, learned
        data = (await recall(client, ids[0], alice)).json()
    assert data["step_state"] == "learned"
    assert data["card"]["due_at"] is None and data["card"]["learned_at"]


async def test_who_may_recall_and_read(client, db_session):
    alice, bob, ids = await seed(db_session, client)
    assert (await recall(client, ids[0], {})).status_code == 401
    assert (await client.get(f"/api/progress/pathways/{PID}")).status_code == 401
    assert (await recall(client, ids[0], bob)).status_code == 404
    assert (await client.get(f"/api/progress/pathways/{PID}", headers=bob)).status_code == 404
    assert (await recall(client, ids[0], alice, pid="nope")).status_code == 404
    assert (await recall(client, str(uuid.uuid4()), alice)).status_code == 404  # not a step of this pathway
    assert await count(db_session, RecallEntry) == 0


async def test_a_pathway_with_no_owner_has_no_progress(client, db_session):
    alice, _, ids = await seed(db_session, client, owner=False)
    assert (await recall(client, ids[0], alice)).status_code == 404


async def test_no_recall_while_the_pathway_is_building(client, db_session):
    """A failed build deletes its steps, which would take journal entries with them."""
    alice, _, ids = await seed(db_session, client, status="building")
    assert (await recall(client, ids[0], alice)).status_code == 409


@pytest.mark.parametrize("body", [
    {"text": "", "mark": "got"},
    {"text": "   ", "mark": "got"},
    {"text": "x" * 4001, "mark": "got"},
    {"text": "ok", "mark": "maybe"},
    {"text": "ok", "mark": "got", "built": "x" * 1001},
], ids=["empty", "blank", "too long", "bad mark", "built too long"])
async def test_bad_recall_bodies(client, db_session, body):
    alice, _, ids = await seed(db_session, client)
    res = await client.post(f"/api/progress/pathways/{PID}/steps/{ids[0]}/recall", json=body, headers=alice)
    assert res.status_code == 422


async def test_review_switched_off_keeps_the_journal_only(client, db_session):
    alice, _, ids = await seed(db_session, client, review_enabled=False)
    res = await recall(client, ids[0], alice)
    assert res.status_code == 201
    assert res.json()["card"] is None and res.json()["step_state"] == "recalled"
    assert await count(db_session, RecallEntry) == 1
    assert await count(db_session, ReviewCard) == 0
    data = await progress(client, alice)
    assert data["review_enabled"] is False
    assert data["steps"][ids[0]]["last_mark"] == "got"


async def test_tracking_a_copy_starts_with_no_progress(client, db_session):
    # /track refuses your own pathway, so the second user is the one who copies.
    alice, bob, ids = await seed(db_session, client)
    await recall(client, ids[0], alice)
    copy = (await client.post(f"/api/pathways/{PID}/track", headers=bob)).json()["id"]
    states = (await progress(client, bob, pid=copy))["steps"]
    assert sorted(s["state"] for s in states.values()) == ["current", "not_started", "not_started"]
    assert all(s["entries"] == 0 for s in states.values())
    assert (await progress(client, alice))["steps"][ids[0]]["entries"] == 1


async def test_reading_a_pathway_includes_progress_for_its_owner_only(client, db_session):
    alice, bob, ids = await seed(db_session, client)
    await recall(client, ids[0], alice)
    mine = (await client.get(f"/api/pathways/{PID}", headers=alice)).json()
    assert [s["id"] for s in mine["steps"]] == ids
    assert mine["progress"] == await progress(client, alice)
    for headers in (bob, {}):
        other = (await client.get(f"/api/pathways/{PID}", headers=headers)).json()
        assert other["progress"] is None


async def test_the_card_says_whether_this_was_its_first_mark(client, db_session):
    alice, _, ids = await seed(db_session, client)
    first = await recall(client, ids[0], alice, mark="partly")
    again = await recall(client, ids[0], alice, mark="missed")
    assert (first.json()["card"]["first"], again.json()["card"]["first"]) == (True, False)
