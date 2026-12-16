import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import Base
from app.models.pathway import Pathway, PathwayStep

pytestmark = pytest.mark.asyncio

RESOURCES = [{"kind": "lecture", "title": "Week 0", "url": "https://cs50.harvard.edu/x/weeks/0/", "source": "Harvard"}]


def _pathway():
    return Pathway(
        id="abcdefghijklmnopqrstuv",
        owner_id=None,
        skill="python",
        request={"text": "python"},
        kind="anchored",
        title="CS50P",
        status="ready",
        steps=[
            PathwayStep(position=2, title="Loops", goal="Repeat things", hours=5, key_points=["a", "b", "c"]),
            PathwayStep(position=1, title="Functions", goal="Name things", hours=4, key_points=["d", "e", "f"],
                        resources=RESOURCES),
        ],
    )


async def _load(db):
    db.expire_all()
    res = await db.execute(select(Pathway).options(selectinload(Pathway.steps)))
    return res.scalar_one_or_none()


async def test_pathway_with_steps_roundtrip(db_session):
    db_session.add(_pathway())
    await db_session.commit()

    loaded = await _load(db_session)
    assert loaded.owner_id is None
    assert loaded.review_enabled is True
    assert [s.title for s in loaded.steps] == ["Functions", "Loops"]
    assert loaded.steps[0].resources == RESOURCES
    assert loaded.steps[1].resources == []


async def test_delete_pathway_cascades_steps(db_session):
    db_session.add(_pathway())
    await db_session.commit()

    await db_session.delete(await _load(db_session))
    await db_session.commit()

    assert (await db_session.execute(select(PathwayStep))).scalars().all() == []


async def test_old_models_gone():
    tables = set(Base.metadata.tables)
    assert not tables & {"generated_roadmaps", "knowledge_bases", "roadmaps", "study_schedules",
                         "roadmap_enrollments", "topic_progress_logs"}
    assert {"courses", "course_units", "catalogue_meta", "pathways", "pathway_steps",
            "pathway_books", "link_checks", "book_cache"} <= tables
