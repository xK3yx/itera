"""Daily limits per person, for a hosted Itera."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app import jobs, usage
from app.config import Settings, get_settings
from app.models.pathway import Pathway
from app.models.usage import UsageCount
from app.pathways import generated, service
from tests.conftest import register
from tests.test_feedback import ask, entry, llm  # noqa: F401  (llm is a fixture)
from tests.test_guide import PID, model, same_database, seed, web  # noqa: F401  (fixtures)
from tests.test_pathways_api import _built, _finish, env  # noqa: F401  (env is a fixture)

pytestmark = pytest.mark.asyncio


@pytest.fixture
def limits(monkeypatch):
    """Limits on, with small numbers."""
    settings = get_settings()
    for name, value in {"usage_limits": True, "daily_pathways_signed_in": 3, "daily_pathways_signed_out": 2,
                        "daily_guide_questions": 2, "daily_recall_feedback": 2}.items():
        monkeypatch.setattr(settings, name, value)
    return settings


def test_the_defaults():
    fields = Settings.model_fields
    assert [fields[n].default for n in (
        "usage_limits", "daily_pathways_signed_in", "daily_pathways_signed_out", "daily_guide_questions",
        "daily_recall_feedback")] == [False, 5, 2, 20, 20]


async def _make(env, text="watercolour painting", headers=None):  # noqa: F811
    res = await env.client.post("/api/pathways/", json={"text": text}, headers=headers or {})
    await _finish()
    return res


async def _counts(env):  # noqa: F811
    async with env.factory() as db:
        return sorted(c.count for c in await db.scalars(select(UsageCount)) if c.count)


async def test_with_limits_off_nothing_is_counted(env):  # noqa: F811
    for _ in range(3):
        assert (await _make(env)).status_code == 201
    assert await _counts(env) == []


async def test_ai_written_pathways_stop_at_the_signed_out_limit(env, limits):  # noqa: F811
    assert [(await _make(env)).status_code for _ in range(3)] == [201, 201, 429]
    async with env.factory() as db:
        assert len(list(await db.scalars(select(Pathway.id)))) == 2  # nothing saved for the refused one
    assert await _counts(env) == [2]


async def test_course_pathways_are_not_counted(env, limits):  # noqa: F811
    for _ in range(2):
        await _make(env)
    for _ in range(3):
        assert (await _make(env, "python")).status_code == 201
    assert await _counts(env) == [2]


async def test_signing_in_does_not_reset_what_the_address_used(env, limits):  # noqa: F811
    await _make(env)
    await _make(env)
    alice = await register(env.client, "a@example.com", "alice")
    assert [(await _make(env, headers=alice)).status_code for _ in range(2)] == [201, 429]  # 3 in all


async def test_each_account_has_its_own_count(env, limits):  # noqa: F811
    alice = await register(env.client, "a@example.com", "alice")
    assert [(await _make(env, headers=alice)).status_code for _ in range(4)] == [201, 201, 201, 429]
    bob = await register(env.client, "b@example.com", "bob")
    assert (await _make(env, headers=bob)).status_code == 201


async def test_the_address_itself_is_not_stored(env, limits):  # noqa: F811
    await _make(env)
    async with env.factory() as db:
        row = (await db.scalars(select(UsageCount))).one()
    assert "127.0.0.1" not in row.who
    assert len(row.who.split(":", 1)[1]) == 64  # a keyed SHA-256


async def test_a_failed_build_gives_the_count_back(env, limits, monkeypatch):  # noqa: F811
    async def broken(messages, **kwargs):
        raise RuntimeError("model down")

    monkeypatch.setattr(generated, "tracked_llm_call_with_json_retry", broken)
    for _ in range(3):
        assert (await _make(env)).status_code == 201
    assert await _counts(env) == []


async def test_a_build_interrupted_by_a_restart_gives_the_count_back(env, limits, monkeypatch):  # noqa: F811
    async def never(pid):
        return None

    monkeypatch.setattr(service, "_build", never)  # the process stops before the build ends
    assert (await _make(env)).status_code == 201
    assert await _counts(env) == [1]
    service.broadcaster._queues.clear()
    async with env.factory() as db:
        assert await service.fail_interrupted(db) == 1
    assert await _counts(env) == []


async def test_the_count_starts_again_the_next_day(env, limits, monkeypatch):  # noqa: F811
    await _make(env)
    await _make(env)
    tomorrow = usage.today() + timedelta(days=1)
    monkeypatch.setattr(usage, "today", lambda: tomorrow)
    assert (await _make(env)).status_code == 201


async def test_the_guide_stops_at_its_limit_and_keeps_no_question(client, db_session, limits):
    alice, _ = await seed(db_session, client)
    url = f"/api/guide/pathways/{PID}"
    codes = [(await client.post(url, json={"message": f"q{n}"}, headers=alice)).status_code for n in range(3)]
    assert codes == [200, 200, 429]
    asked = [m["content"] for m in (await client.get(url, headers=alice)).json() if m["role"] == "user"]
    assert asked == ["q0", "q1"]


async def test_a_failed_guide_reply_gives_the_count_back(client, db_session, limits, model):  # noqa: F811
    alice, _ = await seed(db_session, client)
    model.chunks = [RuntimeError("model down")]
    url = f"/api/guide/pathways/{PID}"
    for n in range(3):
        assert (await client.post(url, json={"message": f"q{n}"}, headers=alice)).status_code == 200
    model.chunks = ["Fine."]
    assert (await client.post(url, json={"message": "again"}, headers=alice)).status_code == 200


async def test_feedback_stops_at_its_limit(client, db_session, limits, llm, monkeypatch):  # noqa: F811
    monkeypatch.setattr(limits, "daily_recall_feedback", 1)
    alice, _, ids, first = await entry(client, db_session)
    llm.say({"covered": [0], "missed": [1], "advice": "x"})
    assert (await ask(client, first, alice)).status_code == 200
    assert (await ask(client, first, alice)).status_code == 200  # already graded: no AI, no count
    res = await client.post(f"/api/progress/pathways/{PID}/steps/{ids[0]}/recall",
                            json={"text": "more", "mark": "got"}, headers=alice)
    assert (await ask(client, res.json()["entry"]["id"], alice)).status_code == 429
    assert len(llm.calls) == 1


async def test_failed_feedback_gives_the_count_back(client, db_session, limits, llm, monkeypatch):  # noqa: F811
    monkeypatch.setattr(limits, "daily_recall_feedback", 1)
    alice, _, _, entry_id = await entry(client, db_session)
    llm.say(RuntimeError("down"))
    assert (await ask(client, entry_id, alice)).status_code == 502
    llm.say({"covered": [0], "missed": [1], "advice": "x"})
    llm.calls.clear()
    assert (await ask(client, entry_id, alice)).status_code == 200


async def test_the_daily_job_deletes_counts_two_days_old(db_session):
    today = usage.today()
    for age in range(4):
        db_session.add(UsageCount(day=today - timedelta(days=age), kind="guide", who="u:x", count=1))
    await db_session.commit()
    await jobs.prune_usage(db_session, datetime.now(timezone.utc))
    assert sorted(await db_session.scalars(select(UsageCount.day))) == [today - timedelta(days=1), today]


async def test_each_limit_says_what_happened_and_what_still_works(env, limits):  # noqa: F811
    await _make(env)
    await _make(env)
    assert (await _make(env)).json()["detail"] == (
        "You've made 2 AI-written pathways today, the daily limit. Course pathways, recall and review still work.")


async def test_the_guide_limit_sentence(client, db_session, limits, monkeypatch):
    monkeypatch.setattr(limits, "daily_guide_questions", 1)
    alice, _ = await seed(db_session, client)
    url = f"/api/guide/pathways/{PID}"
    await client.post(url, json={"message": "one"}, headers=alice)
    assert (await client.post(url, json={"message": "two"}, headers=alice)).json()["detail"] == (
        "You've asked the guide 1 question today, the daily limit. Your pathway, recall and review still work.")


async def test_the_feedback_limit_sentence(client, db_session, limits, llm, monkeypatch):  # noqa: F811
    monkeypatch.setattr(limits, "daily_recall_feedback", 1)
    alice, _, ids, first = await entry(client, db_session)
    llm.say({"covered": [0], "missed": [1], "advice": "x"})
    await ask(client, first, alice)
    res = await client.post(f"/api/progress/pathways/{PID}/steps/{ids[0]}/recall",
                            json={"text": "more", "mark": "got"}, headers=alice)
    assert (await ask(client, res.json()["entry"]["id"], alice)).json()["detail"] == (
        "You've had AI feedback 1 time today, the daily limit. Your self-check is saved, "
        "and recall and review still work.")
