from pathlib import Path

import pytest
import yaml
from sqlalchemy import func, select

from app.catalogue.schema import CatalogueError, load_catalogue
from app.catalogue.sync import sync_catalogue
from app.models.catalogue import CatalogueMeta, Course, CourseUnit

FIXTURE = Path(__file__).parent / "fixtures" / "catalogue_small.yaml"
DATA = Path(__file__).resolve().parents[1] / "data" / "catalogue"


def _write(tmp_path, mutate):
    data = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
    mutate(data)
    path = tmp_path / "courses.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


async def _count(db, model):
    return (await db.execute(select(func.count()).select_from(model))).scalar()


def test_valid_fixture_loads():
    catalogue = load_catalogue(FIXTURE)
    assert [c.id for c in catalogue.courses] == ["cs50p", "cs50x"]
    assert len(catalogue.courses[0].units) == 3


def test_committed_catalogue_is_valid():
    assert load_catalogue(DATA / "courses.yaml").courses


def test_two_key_points_rejected(tmp_path):
    path = _write(tmp_path, lambda d: d["courses"][0]["units"][1].update(key_points=["one", "two"]))
    with pytest.raises(CatalogueError) as exc:
        load_catalogue(path)
    assert "cs50p" in str(exc.value) and "unit 2" in str(exc.value)


def test_unknown_next_course_rejected(tmp_path):
    path = _write(tmp_path, lambda d: d["courses"][0].update(next_course_id="nope"))
    with pytest.raises(CatalogueError, match="nope"):
        load_catalogue(path)


def test_every_problem_is_listed(tmp_path):
    def mutate(d):
        d["courses"][1]["id"] = "cs50p"
        d["courses"][0]["url"] = "http://cs50.harvard.edu/python/"
        d["courses"][1]["units"] = []
        d["courses"][1]["prerequisites"] = ["ghost"]

    with pytest.raises(CatalogueError) as exc:
        load_catalogue(_write(tmp_path, mutate))
    message = str(exc.value)
    for expected in ("duplicate id", "https", "no units", "ghost"):
        assert expected in message


@pytest.mark.asyncio
async def test_sync_inserts_then_skips_when_unchanged(db_session):
    assert await sync_catalogue(db_session, FIXTURE) is True
    assert await _count(db_session, Course) == 2
    assert await _count(db_session, CourseUnit) == 4
    assert await sync_catalogue(db_session, FIXTURE) is False


@pytest.mark.asyncio
async def test_sync_replaces_on_change(db_session, tmp_path):
    await sync_catalogue(db_session, FIXTURE)

    def mutate(d):
        d["courses"] = d["courses"][:1]
        d["courses"][0].pop("next_course_id")

    assert await sync_catalogue(db_session, _write(tmp_path, mutate)) is True
    assert await _count(db_session, Course) == 1
    assert await _count(db_session, CourseUnit) == 3
    assert await _count(db_session, CatalogueMeta) == 1
