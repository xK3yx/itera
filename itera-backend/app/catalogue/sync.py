"""Copy the catalogue file into Postgres when it has changed."""
import hashlib
import logging
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalogue.schema import load_catalogue
from app.models.catalogue import CatalogueMeta, Course, CourseUnit

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "catalogue"
CATALOGUE_PATH = DATA_DIR / "courses.yaml"


async def sync_catalogue(db: AsyncSession, path: Path = CATALOGUE_PATH) -> bool:
    """Replace every course and unit if the file's hash changed. Returns whether it did."""
    file_hash = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    meta = await db.get(CatalogueMeta, 1)
    if meta is not None and meta.file_hash == file_hash:
        return False

    catalogue = load_catalogue(path)  # validated before anything is deleted
    await db.execute(delete(CourseUnit))
    await db.execute(delete(Course))
    for course in catalogue.courses:
        data = course.model_dump(mode="json", exclude={"units"})
        units = [
            CourseUnit(position=position, **unit.model_dump(mode="json"))
            for position, unit in enumerate(course.units, 1)
        ]
        db.add(Course(**data, units=units))
    if meta is None:
        db.add(CatalogueMeta(id=1, file_hash=file_hash))
    else:
        meta.file_hash = file_hash
    await db.commit()
    logger.info("Catalogue loaded: %d courses", len(catalogue.courses))
    return True
