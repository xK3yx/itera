"""Free places to practise, picked by shared tags from data/catalogue/practice.yaml."""
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from app.catalogue.schema import HttpsUrl, describe, read_yaml_list
from app.catalogue.sync import DATA_DIR

PRACTICE_PATH = DATA_DIR / "practice.yaml"
LIMIT = 2


class PracticeError(Exception):
    pass


class Platform(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    url: HttpsUrl
    tags: list[str]


def load_platforms(path: Path = PRACTICE_PATH) -> list[dict]:
    platforms, problems = [], []
    for number, item in enumerate(read_yaml_list(path, "platforms", PracticeError), 1):
        try:
            platforms.append(Platform.model_validate(item).model_dump(mode="json"))
        except ValidationError as e:
            owner = item.get("id") if isinstance(item, dict) else None
            problems += describe(e, f"platform {owner or f'#{number}'}")
    if problems:
        raise PracticeError(f"{path}:\n  - " + "\n  - ".join(problems))
    return platforms


@lru_cache
def committed_platforms() -> list[dict]:
    return load_platforms()


def practice_for(tags: list[str], platforms: list[dict]) -> list[dict]:
    """Up to two platforms sharing a tag: most shared first, then file order."""
    wanted = {t.lower() for t in tags}
    scored = [(len(wanted & {t.lower() for t in p["tags"]}), p) for p in platforms]
    best = sorted((pair for pair in scored if pair[0]), key=lambda pair: -pair[0])[:LIMIT]
    return [{"kind": "practice", "title": p["name"], "url": p["url"], "source": p["name"]} for _, p in best]
