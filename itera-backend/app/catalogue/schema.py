"""The shape of data/catalogue/courses.yaml, validated before it reaches the database."""
from collections import Counter
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, UrlConstraints, ValidationError

HttpsUrl = Annotated[HttpUrl, UrlConstraints(allowed_schemes=["https"])]


class CatalogueError(Exception):
    """A catalogue file that can't be used. The message lists every problem found."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Link(_Strict):
    name: str
    url: HttpsUrl


class Reading(_Strict):
    title: str
    author: str
    chapter_note: str | None = None
    unit: int | None = None  # 1-based unit position the chapter note belongs to


class UnitIn(_Strict):
    title: str
    url: HttpsUrl
    hours: float = Field(gt=0)
    problem_sets: list[Link] = []
    key_points: list[str] = Field(min_length=3, max_length=6)


class CourseIn(_Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9.\-]*$")
    title: str
    institution: str
    url: HttpsUrl
    cost_note: str
    level: Literal["beginner", "intermediate", "advanced"]
    priority: int
    next_course_id: str | None = None
    tags: list[str] = []
    aliases: list[str] = []
    prerequisites: list[str] = []
    readings: list[Reading] = []
    units: list[UnitIn] = []


class Catalogue(_Strict):
    courses: list[CourseIn]


def read_yaml_list(path: Path, key: str, error: type[Exception]) -> list:
    """The list under `key` in a YAML file, or `error` with a readable reason."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, yaml.YAMLError) as e:
        raise error(f"{path}: cannot read the file ({e})") from None
    if not isinstance(data, dict) or not isinstance(data.get(key), list):
        raise error(f"{path}: expected a top-level '{key}' list")
    return data[key]


def describe(err: ValidationError, owner: str) -> list[str]:
    """Pydantic errors as 'owner unit 2: key_points: message' lines."""
    lines = []
    for e in err.errors():
        where, loc = owner, list(e["loc"])
        if len(loc) > 1 and loc[0] == "units" and isinstance(loc[1], int):
            where, loc = f"{owner} unit {loc[1] + 1}", loc[2:]
        field = ".".join(str(part) for part in loc)
        lines.append(f"{where}: {field}: {e['msg']}")
    return lines


def load_catalogue(path: Path) -> Catalogue:
    raw = read_yaml_list(path, "courses", CatalogueError)
    problems: list[str] = []
    courses: list[CourseIn] = []
    ids: list[str] = []
    for number, item in enumerate(raw, 1):
        cid = item.get("id") if isinstance(item, dict) else None
        owner = f"course {cid or f'#{number}'}"
        if cid:
            ids.append(str(cid))
        if isinstance(item, dict) and not item.get("units"):
            problems.append(f"{owner}: has no units")
        try:
            courses.append(CourseIn.model_validate(item))
        except ValidationError as e:
            problems += describe(e, owner)

    problems += [f"course {cid}: duplicate id" for cid, n in Counter(ids).items() if n > 1]
    for item in raw:
        if not isinstance(item, dict):
            continue
        refs = list(item.get("prerequisites") or [])
        if item.get("next_course_id"):
            refs.append(item["next_course_id"])
        problems += [f"course {item.get('id')}: refers to unknown course '{ref}'" for ref in refs if ref not in ids]

    if problems:
        raise CatalogueError(f"{path} has {len(problems)} problem(s):\n  - " + "\n  - ".join(problems))
    return Catalogue(courses=courses)
