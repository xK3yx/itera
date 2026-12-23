"""Skills that need a degree, apprenticeship or licence: the real route, shown before step 1."""
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.catalogue.schema import HttpsUrl, describe, read_yaml_list
from app.catalogue.sync import DATA_DIR
from app.pathways.matcher import close_match, normalise_skill
from app.spelling import same_spelling

FORMAL_ROUTES_PATH = DATA_DIR / "formal_routes.yaml"


class FormalRouteError(Exception):
    pass


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rung(_Strict):
    step: str
    detail: str | None = None


class Source(_Strict):
    title: str
    url: HttpsUrl


class FormalRoute(_Strict):
    id: str
    tags: list[str]
    aliases: list[str] = []
    gated: bool | Literal["sometimes"]  # "sometimes": only for some of the work, such as public sign-off
    summary: str
    ladder: list[Rung]
    naming_notes: list[str] = []
    licence_note: str | None = None
    sources: list[Source]


def load_formal_routes(path: Path = FORMAL_ROUTES_PATH) -> list[FormalRoute]:
    routes, problems, ids = [], [], []
    for number, item in enumerate(read_yaml_list(path, "routes", FormalRouteError), 1):
        rid = item.get("id") if isinstance(item, dict) else None
        if rid:
            ids.append(str(rid))
        try:
            routes.append(FormalRoute.model_validate(item))
        except ValidationError as e:
            problems += describe(e, f"route {rid or f'#{number}'}")
    problems += [f"route {rid}: duplicate id" for rid, n in Counter(ids).items() if n > 1]
    if problems:
        raise FormalRouteError(f"{path}:\n  - " + "\n  - ".join(problems))
    return routes


@lru_cache
def committed_routes() -> tuple[FormalRoute, ...]:
    return tuple(load_formal_routes())


# "become a doctor" names the occupation "doctor".
_AMBITION = re.compile(r"^(?:to )?(?:become|be|train(?: to be)?(?: as)?|work(?: as)?|qualify(?: as)?) (?:(?:a|an) )?")


def match_formal_route(skill: str, routes) -> FormalRoute | None:
    """Exact tag, then alias, then fuzzy. No LLM."""
    skill = same_spelling(_AMBITION.sub("", normalise_skill(skill)))
    stages = (
        lambda r: skill in [same_spelling(normalise_skill(t)) for t in r.tags],
        lambda r: skill in [same_spelling(normalise_skill(a)) for a in r.aliases],
        lambda r: any(close_match(skill, normalise_skill(n)) for n in [*r.tags, *r.aliases]),
    )
    for matches in stages:
        for route in routes:
            if matches(route):
                return route
    return None


def formal_route_fields(skill: str, routes) -> dict:
    """The two pathway columns. Only routes that are never gated start collapsed."""
    route = match_formal_route(skill, routes)
    return {
        "formal_route": route.model_dump(mode="json") if route else None,
        "formal_route_collapsed": bool(route and route.gated is False),
    }
