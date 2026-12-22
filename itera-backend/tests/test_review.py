"""The review box: what is due, and switching it off."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models.pathway import Pathway, PathwayStep
from app.models.progress import ReviewCard
from app.models.user import User
from app.routers import progress
from tests.conftest import register

pytestmark = pytest.mark.asyncio

PID = "abcdefghijklmnopqrstuv"
NOW = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
DAY = timedelta(days=1)


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    monkeypatch.setattr(progress, "now", lambda: NOW)


async def seed(db, client, *cards):
    """alice's pathway with one step per card; a card is (due_at, learned_at)."""
    alice = await register(client, "a@example.com", "alice")
    bob = await register(client, "b@example.com", "bob")
    user_id = (await db.execute(select(User.id).where(User.username == "alice"))).scalar_one()
    ids = [str(uuid.uuid4()) for _ in cards]
    db.add(Pathway(id=PID, owner_id=user_id, skill="python", request={"text": "python"}, kind="anchored",
                   title="CS50P", status="ready",
                   steps=[PathwayStep(id=ids[n], position=n + 1, title=f"step {n + 1}", goal="g", hours=2,
                                      key_points=["a", "b", "c"]) for n in range(len(cards))]))
    await db.commit()
    for step_id, (due_at, learned_at) in zip(ids, cards):
        db.add(ReviewCard(user_id=user_id, step_id=step_id, pathway_id=PID, box=2, due_at=due_at,
                          learned_at=learned_at, last_mark="got"))
    await db.commit()
    return alice, bob, ids


async def due(client, headers, **params):
    res = await client.get("/api/progress/review/due", params=params, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


async def switch(client, headers, on):
    return await client.patch(f"/api/progress/pathways/{PID}", json={"review_enabled": on}, headers=headers)


def nothing(data):
    return (data["due"], data["next_due_at"], data["total_due"]) == ([], None, 0)


def titles(data):
    return [c["step_title"] for c in data["due"]]


async def test_only_due_cards_oldest_first(client, db_session):
    alice, bob, ids = await seed(
        db_session, client, (NOW - DAY, None), (NOW + DAY, None), (NOW - 3 * DAY, None), (None, NOW - DAY), (NOW, None))
    data = await due(client, alice)
    assert titles(data) == ["step 3", "step 1", "step 5"]
    first = data["due"][0]
    assert set(first) == {"pathway_id", "pathway_title", "step_id", "step_title", "step_position", "key_points", "problem_sets",
                          "box", "due_at"}
    assert first["problem_sets"] == []  # the session card shows what there was to practise with
    assert (first["pathway_id"], first["pathway_title"], first["step_id"], first["key_points"], first["box"]) == (
        PID, "CS50P", ids[2], ["a", "b", "c"], 2)
    assert data["next_due_at"] is None  # something is due now
    assert titles(await due(client, alice, limit=1)) == ["step 3"]
    assert nothing(await due(client, bob))
    assert (await client.get("/api/progress/review/due")).status_code == 401


async def test_next_due_at_when_nothing_is_due(client, db_session):
    alice, _, _ = await seed(db_session, client, (NOW + 5 * DAY, None), (NOW + 2 * DAY, None), (None, NOW))
    data = await due(client, alice)
    assert data["due"] == []
    assert datetime.fromisoformat(data["next_due_at"]).replace(tzinfo=timezone.utc) == NOW + 2 * DAY


async def test_switching_review_off_hides_cards_and_on_brings_them_back(client, db_session):
    alice, _, _ = await seed(db_session, client, (NOW - DAY, None), (NOW + DAY, None))
    before = await due(client, alice)

    res = await switch(client, alice, False)
    assert res.status_code == 200 and res.json() == {"review_enabled": False}
    assert nothing(await due(client, alice))

    assert (await switch(client, alice, True)).status_code == 200
    assert await due(client, alice) == before


async def test_only_the_owner_may_switch(client, db_session):
    alice, bob, _ = await seed(db_session, client, (NOW, None))
    assert (await switch(client, {}, False)).status_code == 401
    assert (await switch(client, bob, False)).status_code == 404
    assert titles(await due(client, alice)) == ["step 1"]


async def test_recalling_a_due_card_moves_it_out(client, db_session):
    alice, _, ids = await seed(db_session, client, (NOW - DAY, None))
    res = await client.post(f"/api/progress/pathways/{PID}/steps/{ids[0]}/recall",
                            json={"text": "again", "mark": "got"}, headers=alice)
    assert res.json()["card"]["box"] == 3
    data = await due(client, alice)
    assert data["due"] == []
    assert datetime.fromisoformat(data["next_due_at"]).replace(tzinfo=timezone.utc) == NOW + 7 * DAY


def iso(moment):
    return moment.astimezone(timezone(timedelta(hours=6))).isoformat()  # a learner's offset, not UTC


async def test_by_moves_the_cut_off_but_no_more_than_a_day(client, db_session):
    hour = timedelta(hours=1)
    alice, _, _ = await seed(db_session, client, (NOW + 6 * hour, None), (NOW + 30 * hour, None))
    assert titles(await due(client, alice)) == []
    assert titles(await due(client, alice, by=iso(NOW + 8 * hour))) == ["step 1"]
    assert titles(await due(client, alice, by=iso(NOW + 40 * hour))) == ["step 1"]  # capped at now + 24 h


async def test_by_in_the_past_counts_as_now(client, db_session):
    alice, _, _ = await seed(db_session, client, (NOW - timedelta(hours=1), None))
    assert titles(await due(client, alice, by=iso(NOW - 3 * DAY))) == ["step 1"]


async def test_boxes_count_every_card_past_the_limit(client, db_session):
    alice, _, ids = await seed(
        db_session, client, (NOW - DAY, None), (NOW - DAY, None), (NOW + 3 * DAY, None), (NOW + DAY, None),
        (None, NOW - DAY))
    (await db_session.scalar(select(ReviewCard).where(ReviewCard.step_id == ids[3]))).box = 4
    await db_session.commit()

    data = await due(client, alice, limit=1)
    assert len(data["due"]) == 1
    assert (data["total_due"], data["learned"]) == (2, 1)
    assert data["boxes"] == [{"box": 1, "cards": 0, "due": 0}, {"box": 2, "cards": 3, "due": 2},
                             {"box": 3, "cards": 0, "due": 0}, {"box": 4, "cards": 1, "due": 0}]

    await switch(client, alice, False)
    off = await due(client, alice)
    assert (off["total_due"], off["learned"]) == (0, 0)
    assert off["boxes"] == [{"box": n, "cards": 0, "due": 0} for n in (1, 2, 3, 4)]
