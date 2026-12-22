"""Validate the catalogue files and fetch every link in them.

    uv run python -m app.catalogue.check [data/catalogue/courses.yaml]

Exit code 0 means no schema errors and no dead links. Nothing is cached: each run asks again.
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx

# Nothing here touches a database, but the app's settings insist on one to import.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost/unused")

from app.catalogue.schema import CatalogueError, load_catalogue
from app.catalogue.sync import CATALOGUE_PATH
from app.pathways.formal_routes import FORMAL_ROUTES_PATH, FormalRouteError, load_formal_routes
from app.pathways.practice import PRACTICE_PATH, PracticeError, load_platforms
from app.pathways.verify import _fetch

AT_ONCE = 6


def links(courses: Path, practice: Path, routes: Path) -> dict[str, str]:
    """{url: where it is first used}. Raises on a file that doesn't validate."""
    found: dict[str, str] = {}
    for course in load_catalogue(courses).courses:
        found.setdefault(str(course.url), course.id)
        for n, unit in enumerate(course.units, 1):
            found.setdefault(str(unit.url), f"{course.id} unit {n}")
            for problem_set in unit.problem_sets:
                found.setdefault(str(problem_set.url), f"{course.id} unit {n}: {problem_set.name}")
    for platform in load_platforms(practice):
        found.setdefault(platform["url"], f"practice {platform['id']}")
    for route in load_formal_routes(routes):
        for source in route.sources:
            found.setdefault(str(source.url), f"route {route.id}")
    return found


async def dead_links(urls, client: httpx.AsyncClient) -> dict[str, int | None]:
    """{url: status} for each link that fails the same check a learner's pathway uses."""
    limit = asyncio.Semaphore(AT_ONCE)

    async def one(url):
        async with limit:
            return url, await _fetch(url, client)

    return {url: status for url, (ok, status) in await asyncio.gather(*map(one, urls)) if not ok}


def main(argv=None, *, client: httpx.AsyncClient | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the catalogue files and their links.")
    parser.add_argument("courses", nargs="?", default=CATALOGUE_PATH, type=Path)
    parser.add_argument("--practice", default=PRACTICE_PATH, type=Path)
    parser.add_argument("--routes", default=FORMAL_ROUTES_PATH, type=Path)
    args = parser.parse_args(argv)
    try:
        found = links(args.courses, args.practice, args.routes)
    except (CatalogueError, PracticeError, FormalRouteError) as e:
        print(f"problem in the files:\n{e}")
        return 1

    async def run():
        async with client or httpx.AsyncClient(headers={"User-Agent": "Itera (catalogue link check)"}) as c:
            return await dead_links(found, c)

    dead = asyncio.run(run())
    for url, status in dead.items():
        print(f"DEAD {status or 'no response'}  {url}  ({found[url]})")
    print(f"{len(found)} links checked, {len(dead)} dead")
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main())
