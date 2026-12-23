"""Progress tables: constraints, cascades, and the migration."""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.database import Base
from app.models.message import Message
from app.models.pathway import Pathway, PathwayStep
from app.models.progress import RecallEntry, ReviewCard, StepCheck
from app.models.session import Session
from app.models.user import User

BACKEND = Path(__file__).resolve().parents[1]
PID = "abcdefghijklmnopqrstuv"


@pytest_asyncio.fixture
async def db():
    """SQLite with foreign keys on, so the database does the cascading."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    event.listen(engine.sync_engine, "connect",
                 lambda conn, _: conn.cursor().execute("PRAGMA foreign_keys=ON"))
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session
    await engine.dispose()


async def _seed(db):
    """A user with a pathway, one step, and one row of every kind of progress."""
    user_id, step_id, session_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    db.add(User(id=user_id, email="a@example.com", username="alice", hashed_password="x"))
    await db.commit()
    db.add(Pathway(id=PID, owner_id=user_id, skill="python", request={"text": "python"}, kind="anchored",
                   title="CS50P", status="ready",
                   steps=[PathwayStep(id=step_id, position=1, title="Loops", goal="Repeat", hours=2)]))
    await db.commit()
    db.add_all([
        RecallEntry(user_id=user_id, pathway_id=PID, step_id=step_id, step_position=1, step_title="Loops",
                    text="A loop repeats", mark="got"),
        ReviewCard(user_id=user_id, pathway_id=PID, step_id=step_id, box=1, last_mark="got"),
        StepCheck(user_id=user_id, pathway_id=PID, step_id=step_id, done=[0]),
        Session(id=session_id, user_id=user_id, pathway_id=PID),
    ])
    await db.commit()
    db.add(Message(session_id=session_id, role="user", content="help", order=1))
    await db.commit()
    return user_id, step_id


async def _counts(db):
    return [await db.scalar(select(func.count()).select_from(model))
            for model in (RecallEntry, ReviewCard, StepCheck, Session, Message)]


@pytest.mark.asyncio
async def test_deleting_a_pathway_removes_its_progress_and_guide_chat(db):
    await _seed(db)
    await db.delete(await db.get(Pathway, PID))
    await db.commit()
    assert await _counts(db) == [0, 0, 0, 0, 0]


@pytest.mark.asyncio
async def test_deleting_a_user_removes_their_progress(db):
    user_id, _ = await _seed(db)
    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
    await db.commit()
    assert await _counts(db) == [0, 0, 0, 0, 0]


@pytest.mark.asyncio
@pytest.mark.parametrize("row", [
    lambda u, s: RecallEntry(user_id=u, pathway_id=PID, step_id=s, step_position=1, step_title="Loops",
                             text="x", mark="maybe"),
    lambda u, s: ReviewCard(user_id=u, pathway_id=PID, step_id=s, box=5, last_mark="got"),
], ids=["unknown mark", "box 5"])
async def test_database_rejects_bad_values(db, row):
    user_id, step_id = await _seed(db)
    await db.execute(text("DELETE FROM review_cards"))
    db.add(row(user_id, step_id))
    with pytest.raises(IntegrityError, match="CHECK"):
        await db.commit()


# ---------- The migration needs a real Postgres ----------

POSTGRES = os.environ.get("TEST_POSTGRES_URL")  # postgresql+asyncpg://... to an EMPTY throwaway database


def _alembic(*args):
    done = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, capture_output=True, text=True,
                          env={**os.environ, "DATABASE_URL": POSTGRES})
    assert done.returncode == 0, done.stderr


async def _sql(statement):
    engine = create_async_engine(POSTGRES)
    try:
        async with engine.begin() as conn:
            result = await conn.execute(text(statement))
            return result.all() if result.returns_rows else None
    finally:
        await engine.dispose()


def _schema_drift():
    """Models vs database, in a clean process: conftest swaps Postgres types on the shared metadata."""
    done = subprocess.run([sys.executable, "-c", _COMPARE], cwd=BACKEND, capture_output=True, text=True,
                          env={**os.environ, "DATABASE_URL": POSTGRES})
    assert done.returncode == 0, done.stderr
    return done.stdout


_COMPARE = """
import asyncio
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.ext.asyncio import create_async_engine
import app.models
from app.config import get_settings
from app.database import Base

OURS = {"recall_entries", "review_cards", "step_checks", "sessions", "messages"}

def include(obj, name, kind, reflected, compare_to):
    table = name if kind == "table" else obj.table.name
    return table in OURS

async def main():
    engine = create_async_engine(get_settings().database_url)
    async with engine.connect() as conn:
        print(await conn.run_sync(lambda c: compare_metadata(
            MigrationContext.configure(c, opts={"include_object": include}), Base.metadata)))
    await engine.dispose()

asyncio.run(main())
"""


@pytest.mark.skipif(not POSTGRES, reason="set TEST_POSTGRES_URL to test the migration")
@pytest.mark.asyncio
async def test_migration_upgrades_downgrades_and_cascades_on_postgres():
    await _sql("DROP SCHEMA public CASCADE")
    await _sql("CREATE SCHEMA public")
    _alembic("upgrade", "i5j6k7l8m9n0")
    _alembic("upgrade", "head")
    _alembic("downgrade", "i5j6k7l8m9n0")
    assert await _sql("SELECT to_regclass('recall_entries')") == [(None,)]
    _alembic("upgrade", "head")
    assert _schema_drift().strip() == "[]"

    user, step, chat = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await _sql(f"INSERT INTO users (id, email, username, hashed_password) VALUES ('{user}', 'a@x.com', 'a', 'x')")
    await _sql("INSERT INTO pathways (id, owner_id, skill, request, kind, title, status, before_you_start, "
               f"review_enabled) VALUES ('{PID}', '{user}', 's', '{{}}', 'anchored', 't', 'ready', '[]', true)")
    await _sql("INSERT INTO pathway_steps (id, pathway_id, position, title, goal, hours, key_points, resources, "
               f"problem_sets) VALUES ('{step}', '{PID}', 1, 't', 'g', 1, '[]', '[]', '[]')")
    await _sql(f"INSERT INTO sessions (id, user_id, pathway_id) VALUES ('{chat}', '{user}', '{PID}')")
    await _sql(f"INSERT INTO messages (id, session_id, role, content, \"order\") "
               f"VALUES ('{uuid.uuid4()}', '{chat}', 'user', 'hi', 1)")
    await _sql(f"DELETE FROM pathways WHERE id = '{PID}'")
    assert await _sql("SELECT count(*) FROM messages") == [(0,)]


@pytest.mark.skipif(not POSTGRES, reason="set TEST_POSTGRES_URL to test the migration")
@pytest.mark.asyncio
async def test_migration_clears_learner_text_already_in_the_call_log():
    await _sql("DROP SCHEMA public CASCADE")
    await _sql("CREATE SCHEMA public")
    _alembic("upgrade", "k7l8m9n0o1p2")
    for call_type, error in (("guide", "'bad request: my words'"), ("recall_feedback", "NULL"),
                             ("step_outline", "'kept'")):
        await _sql(
            "INSERT INTO llm_call_logs (id, call_type, model_used, provider, prompt_messages, raw_response, "
            "parsed_successfully, latency_ms, tokens_total, error_message, hallucination_flags) VALUES "
            f"('{uuid.uuid4()}', '{call_type}', 'm', 'groq', '[{{\"content\": \"my words\"}}]', 'my words', "
            f"true, 12, 34, {error}, '[{{\"value\": \"my words\"}}]')")
    _alembic("upgrade", "head")
    rows = await _sql("SELECT call_type, prompt_messages, raw_response, error_message, hallucination_flags, "
                      "latency_ms, tokens_total FROM llm_call_logs ORDER BY call_type")
    assert [tuple(r) for r in rows] == [
        ("guide", [], "", "removed", None, 12, 34),
        ("recall_feedback", [], "", None, None, 12, 34),
        ("step_outline", [{"content": "my words"}], "my words", "kept", [{"value": "my words"}], 12, 34),
    ]


@pytest.mark.skipif(not POSTGRES, reason="set TEST_POSTGRES_URL to test the migration")
@pytest.mark.asyncio
async def test_migration_marks_ai_written_pathways_missing_a_video():
    await _sql("DROP SCHEMA public CASCADE")
    await _sql("CREATE SCHEMA public")
    _alembic("upgrade", "n0o1p2q3r4s5")
    video, reading = '[{"kind": "video"}]', '[{"kind": "reading"}]'
    pathways = {"some": ("generated", "ready", [video, reading]), "none": ("generated", "ready", ["[]"]),
                "full": ("generated", "ready", [video, video]), "course": ("anchored", "ready", [reading]),
                "failed": ("generated", "failed", [reading])}
    for pid, (kind, status, steps) in pathways.items():
        await _sql("INSERT INTO pathways (id, skill, request, kind, title, status, before_you_start, review_enabled, "
                   f"formal_route_collapsed) VALUES ('{pid}', 's', '{{}}', '{kind}', 't', '{status}', '[]', true, false)")
        for position, resources in enumerate(steps, 1):
            await _sql("INSERT INTO pathway_steps (id, pathway_id, position, title, goal, hours, key_points, "
                       f"resources, problem_sets) VALUES ('{uuid.uuid4()}', '{pid}', {position}, 't', 'g', 1, '[]', "
                       f"'{resources}', '[]')")
    _alembic("upgrade", "head")
    marked = await _sql("SELECT id FROM pathways WHERE videos_waiting ORDER BY id")
    assert [r[0] for r in marked] == ["none", "some"]
