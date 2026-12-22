"""The journal: every recall, across pathways, newest first."""
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models.pathway import Pathway, PathwayStep
from app.models.progress import RecallEntry
from app.models.user import User
from tests.conftest import register

pytestmark = pytest.mark.asyncio

PY, DATA = "p" * 22, "d" * 22


def at(month, day):
    return datetime(2026, month, day, 12, tzinfo=timezone.utc)


async def seed(db, client):
    """alice has two pathways with entries over three months; bob has none."""
    alice = await register(client, "a@example.com", "alice")
    bob = await register(client, "b@example.com", "bob")
    user_id = (await db.execute(select(User.id).where(User.username == "alice"))).scalar_one()
    steps = {}
    for pid, title in ((PY, "CS50P"), (DATA, "Data analyst")):
        steps[pid] = str(uuid.uuid4())
        db.add(Pathway(id=pid, owner_id=user_id, skill="s", request={"text": "s"}, kind="anchored", title=title,
                       status="ready",
                       steps=[PathwayStep(id=steps[pid], position=1, title="Loops", goal="g", hours=2,
                                          key_points=["for", "while"])]))
    await db.commit()
    for text, pid, when in (("oct py", PY, at(10, 5)), ("nov data", DATA, at(11, 2)), ("nov py", PY, at(11, 20)),
                            ("dec data", DATA, at(12, 1)), ("dec py", PY, at(12, 9))):
        db.add(RecallEntry(id=str(uuid.uuid4()), user_id=user_id, pathway_id=pid, step_id=steps[pid],
                           step_position=1, step_title="Loops", text=text, built=None, mark="got", feedback=None,
                           created_at=when))
    await db.commit()
    return alice, bob


async def journal(client, headers, **params):
    res = await client.get("/api/progress/journal", params=params, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def shape(data):
    return [(m["month"], [e["text"] for e in m["entries"]]) for m in data["months"]]


async def test_newest_first_across_pathways_grouped_by_month(client, db_session):
    alice, _ = await seed(db_session, client)
    data = await journal(client, alice)
    assert shape(data) == [("2026-12", ["dec py", "dec data"]), ("2026-11", ["nov py", "nov data"]),
                           ("2026-10", ["oct py"])]
    assert data["next_before"] is None
    entry = data["months"][0]["entries"][0]
    assert set(entry) == {"id", "created_at", "pathway_id", "pathway_title", "step_position", "step_title", "text",
                          "built", "mark", "feedback", "key_points"}
    assert entry["key_points"] == ["for", "while"]  # feedback is read against these
    assert (entry["pathway_id"], entry["pathway_title"]) == (PY, "CS50P")


async def test_one_pathway(client, db_session):
    alice, _ = await seed(db_session, client)
    assert shape(await journal(client, alice, pathway=DATA)) == [("2026-12", ["dec data"]), ("2026-11", ["nov data"])]


async def test_pages_do_not_overlap_and_end_with_null(client, db_session):
    alice, _ = await seed(db_session, client)
    seen, before = [], None
    for expected in (2, 2, 1):
        data = await journal(client, alice, limit=2, **({"before": before} if before else {}))
        page = [e["text"] for m in data["months"] for e in m["entries"]]
        assert len(page) == expected
        seen += page
        before = data["next_before"]
    assert seen == ["dec py", "dec data", "nov py", "nov data", "oct py"]
    assert before is None


async def test_a_full_last_page_has_no_next(client, db_session):
    alice, _ = await seed(db_session, client)
    assert (await journal(client, alice, limit=5))["next_before"] is None


async def test_only_your_own_entries(client, db_session):
    _, bob = await seed(db_session, client)
    assert await journal(client, bob) == {"months": [], "next_before": None}
    assert (await journal(client, bob, pathway=PY))["months"] == []
    assert (await client.get("/api/progress/journal")).status_code == 401


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"before": "yesterday"}])
async def test_bad_query(client, db_session, params):
    alice, _ = await seed(db_session, client)
    assert (await client.get("/api/progress/journal", params=params, headers=alice)).status_code == 422
