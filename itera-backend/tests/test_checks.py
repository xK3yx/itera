"""Ticking off problem sets. A tick is not a recall."""
import uuid

import pytest
from sqlalchemy import select

from app.models.pathway import Pathway, PathwayStep
from app.models.user import User
from tests.conftest import register

pytestmark = pytest.mark.asyncio

PID = "abcdefghijklmnopqrstuv"


async def seed(db, client):
    """alice's pathway: two steps with three problem sets each."""
    alice = await register(client, "a@example.com", "alice")
    bob = await register(client, "b@example.com", "bob")
    user_id = (await db.execute(select(User.id).where(User.username == "alice"))).scalar_one()
    ids = [str(uuid.uuid4()) for _ in range(2)]
    db.add(Pathway(id=PID, owner_id=user_id, skill="python", request={"text": "python"}, kind="anchored",
                   title="CS50P", status="ready",
                   steps=[PathwayStep(id=ids[n], position=n + 1, title=f"step {n + 1}", goal="g", hours=2,
                                      problem_sets=[{"title": "p0"}, {"title": "p1"}, {"title": "p2"}])
                          for n in range(2)]))
    await db.commit()
    return alice, bob, ids


async def tick(client, step_id, headers, done):
    return await client.put(f"/api/progress/pathways/{PID}/steps/{step_id}/checks", json={"done": done},
                            headers=headers)


async def import_ticks(client, headers, steps):
    return await client.post(f"/api/progress/pathways/{PID}/checks/import", json={"steps": steps}, headers=headers)


async def states(client, headers):
    return (await client.get(f"/api/progress/pathways/{PID}", headers=headers)).json()["steps"]


async def test_set_and_read_back(client, db_session):
    alice, _, ids = await seed(db_session, client)
    res = await tick(client, ids[0], alice, [2, 0, 2])
    assert res.status_code == 200 and res.json() == {"done": [0, 2]}
    assert (await states(client, alice))[ids[0]]["checks"] == [0, 2]
    assert (await tick(client, ids[0], alice, [1])).json() == {"done": [1]}  # replaces, so unticking works
    assert (await states(client, alice))[ids[0]]["checks"] == [1]


@pytest.mark.parametrize("done", [[3], [-1], ["one"]])
async def test_out_of_range_is_rejected(client, db_session, done):
    alice, _, ids = await seed(db_session, client)
    assert (await tick(client, ids[0], alice, done)).status_code == 422
    assert (await states(client, alice))[ids[0]]["checks"] == []


async def test_ticking_everything_is_not_a_recall(client, db_session):
    alice, _, ids = await seed(db_session, client)
    await tick(client, ids[0], alice, [0, 1, 2])
    await tick(client, ids[1], alice, [0, 1, 2])
    assert [(await states(client, alice))[i]["state"] for i in ids] == ["current", "not_started"]


async def test_who_may_tick(client, db_session):
    alice, bob, ids = await seed(db_session, client)
    assert (await tick(client, ids[0], {}, [0])).status_code == 401
    assert (await tick(client, ids[0], bob, [0])).status_code == 404
    assert (await tick(client, str(uuid.uuid4()), alice, [0])).status_code == 404
    assert (await import_ticks(client, {}, {})).status_code == 401
    assert (await import_ticks(client, bob, {ids[0]: [0]})).status_code == 404


async def test_import_merges_and_never_removes(client, db_session):
    alice, _, ids = await seed(db_session, client)
    await tick(client, ids[0], alice, [0])
    res = await import_ticks(client, alice, {ids[0]: [2, 2], ids[1]: [1]})
    assert res.status_code == 200
    assert res.json() == {"steps": {ids[0]: [0, 2], ids[1]: [1]}}
    assert (await import_ticks(client, alice, {ids[0]: []})).json() == {"steps": {ids[0]: [0, 2]}}


async def test_import_skips_stale_browser_ticks(client, db_session):
    """One out-of-date entry in localStorage must not lose the rest."""
    alice, _, ids = await seed(db_session, client)
    res = await import_ticks(client, alice, {ids[0]: [0, 9, -1], str(uuid.uuid4()): [0]})
    assert res.json() == {"steps": {ids[0]: [0]}}
