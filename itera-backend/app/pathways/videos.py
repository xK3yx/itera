"""The videos for a pathway: the skill's playlists and each step's pick from inside them, then one search
each for the first steps left without.

A search is YouTube's scarce allowance (about 100 a day), so a pathway spends at most three, and what each
finds is saved for 30 days. Reading playlists and videos costs 1 unit a call.
"""
import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.resource_cache import ResourceCache
from app.pathways.upsert import upsert
from app.pathways.verify import as_utc
from app.services import resource_search as rs

logger = logging.getLogger(__name__)

SEARCHES = ("full course", "tutorial for beginners")  # the second says the same thing in other words
MAX_SEARCHES = 3  # for one pathway: the playlist searches, then single steps with what is left
SINGLES_READ = 25  # results looked through in a search for one step
PLAYLISTS_KEPT = 4
PLAYLIST_LIMIT = 100  # videos read from each
PER_STEP = 5
SHORTEST_MIN = 3
FRESH_FOR = timedelta(days=30)
SEARCH_TIMEOUT_S = 20.0  # no card waits for it
_FITS = 2  # one word of the step's title, or two of its key points


@dataclass
class Found:
    candidates: list[list[dict]]  # per step, best first: {"title", "url", "channel"}
    stopped: Exception | None = None  # quota or an error cut the search short
    playlist: dict | None = None  # the best one that passed: the whole course on video


async def _playlist_videos(client: httpx.AsyncClient, key: str, playlist: str) -> list[str]:
    ids, page = [], None
    while len(ids) < PLAYLIST_LIMIT:
        response = await client.get(f"{rs.YT_API}/playlistItems", params={
            "part": "snippet", "playlistId": playlist, "maxResults": 50, "key": key,
            **({"pageToken": page} if page else {})})
        if response.status_code == 404:  # the playlist has gone since the search
            break
        body = rs.read(response, "playlistItems")
        ids += [item["snippet"]["resourceId"]["videoId"] for item in body.get("items", [])]
        page = body.get("nextPageToken")
        if not page:
            break
    return ids[:PLAYLIST_LIMIT]


async def _usable(client: httpx.AsyncClient, key: str, ids: list[str]) -> dict[str, dict]:
    """{id: video}, leaving out the removed, the private, the very short and those spoken in another language."""
    found = {}
    for start in range(0, len(ids), 50):
        response = await client.get(f"{rs.YT_API}/videos", params={
            "part": "snippet,contentDetails,status", "id": ",".join(ids[start:start + 50]), "key": key})
        for item in rs.read(response, "videos").get("items", []):
            snippet, status = item.get("snippet", {}), item.get("status", {})
            title = snippet.get("title", "")
            if (status.get("privacyStatus") == "private"
                    or status.get("uploadStatus") in ("deleted", "failed", "rejected")
                    or rs._iso_minutes(item.get("contentDetails", {}).get("duration", "")) < SHORTEST_MIN
                    or not rs.is_english_metadata(snippet.get("defaultAudioLanguage"))
                    or not rs.is_english_title(title)):
                continue
            found[item["id"]] = {"id": item["id"], "title": title, "channel": snippet.get("channelTitle", "")}
    return found


async def _search(client, key: str, skill: str, language: str | None, words: str, seen: set[str]) -> dict:
    """{"playlists", "videos"}: the best playlists for the skill and what is in them."""
    query = skill if not language or language in rs.languages_in(skill) else f"{skill} {language}"
    found = await rs._yt_search(client, key, f"{query} {words}", "playlist", maxResults=50)
    found = [c for c in found if c["id"] not in seen and rs._passes_text_checks(c, query, language)]
    await rs._yt_details(client, key, found)
    await rs._channel_subscribers(client, key, found)
    best = rs.select(found, query, language, limit=PLAYLISTS_KEPT, learner=skill)

    inside = await asyncio.gather(*[_playlist_videos(client, key, p["id"]) for p in best])
    usable = await _usable(client, key, list(dict.fromkeys(v for ids in inside for v in ids)))
    playlists, videos = [], {}
    for playlist, ids in zip(best, inside):
        kept = [usable[v] for v in ids if v in usable]
        if not kept:
            continue
        playlists.append({"id": playlist["id"], "title": playlist["title"], "channel": playlist["channel"]})
        for video in kept:
            videos.setdefault(video["id"], {**video, "playlist": playlist["id"]})
    return {"playlists": playlists, "videos": list(videos.values())}


async def _search_step(client, key: str, query: str, language: str | None) -> list[dict]:
    """Single videos for one step, in YouTube's order, with the same checks as those from a playlist."""
    words = query if not language or language in rs.languages_in(query) else f"{query} {language}"
    found = await rs._yt_search(client, key, words, "video", maxResults=SINGLES_READ)
    ids = [c["id"] for c in found if rs._passes_text_checks(c, query, language)]
    usable = await _usable(client, key, ids)
    return [usable[v] for v in ids if v in usable]


def _ranked(found: list[dict], asked: str, allowed: Callable[[str], bool]) -> list[dict]:
    fits = sorted((v for v in found if allowed(v["title"])), key=lambda v: rs.is_exam_cram(v["title"], asked))
    return [{"title": v["title"], "url": f"https://www.youtube.com/watch?v={v['id']}", "channel": v["channel"]}
            for v in fits[:PER_STEP]]


def _stem(word: str) -> str:
    """"glazing" and "glaze", "formatting" and "format", "speeches" and "speech" are one word."""
    if len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
        if word[-1] == word[-2] and word[-1] not in "ls":
            word = word[:-1]
    return word[:-1] if len(word) > 4 and word.endswith("e") else word


# A plan says "materials" where a video's title says "supplies". Keys and values are stemmed words.
_SAME_THING = {"suppli": "material", "supply": "material"}


def _words(text: str) -> set[str]:
    return {_SAME_THING.get(w, w) for w in map(_stem, rs.keywords(text))}


def _joined(text: str) -> set[str]:
    """"Pivot Tables" as "pivottable"."""
    words = rs.keyword_list(text)
    return {_stem(a + b) for a, b in zip(words, words[1:])}


_GENERIC = {_stem(w) for w in rs.GENERIC_WORDS}  # to compare with stemmed words


def names_the_step(step_title: str, skill: str, video_title: str) -> bool:
    """The video's title has two or more of the step's own words: not the skill's, not generic ones."""
    own = _words(step_title) - _words(skill) - _GENERIC
    return len(own & (_words(video_title) | _joined(video_title))) >= 2


def _match(step, skill: str, pool: dict, allowed: Callable[[str], bool]) -> list[dict]:
    """The step's up to five best videos, best first."""
    shared = _words(skill)  # nearly every video in the pool has these
    title = _words(step.title) - shared
    points = _words(" ".join(step.key_points)) - shared - title - _GENERIC
    pairs = rs.phrases(step.title)
    asked = f"{skill} {step.title}"
    rank = {p["id"]: n for n, p in enumerate(pool["playlists"])}

    scored = []
    for position, video in enumerate(pool["videos"]):
        words = _words(video["title"]) | (_joined(video["title"]) & title)
        fit = (3 * len((title - _GENERIC) & words) + len(title & _GENERIC & words)
               + len(points & words) + (2 if pairs & rs.phrases(video["title"]) else 0))
        if fit >= _FITS and allowed(video["title"]):
            order = (rs.is_exam_cram(video["title"], asked), -fit, rank[video["playlist"]], position)
            scored.append((order, video))
    return [{"title": v["title"], "url": f"https://www.youtube.com/watch?v={v['id']}&list={v['playlist']}",
             "channel": v["channel"]} for _, v in sorted(scored, key=lambda s: s[0])[:PER_STEP]]


def _candidates(steps, skill: str, pool: dict, allowed) -> tuple[list[list[dict]], int, dict | None]:
    """(each step's candidates, how many steps have no fitting video, the best whole playlist)."""
    matched = [_match(step, skill, pool, allowed) for step in steps]
    best = next(({"title": p["title"], "url": f"https://www.youtube.com/playlist?list={p['id']}",
                  "channel": p["channel"]} for p in pool["playlists"] if allowed(p["title"])), None)
    return matched, sum(not m for m in matched), best


async def step_videos(
    skill: str,
    language: str | None,
    steps: list,
    client: httpx.AsyncClient,
    db: AsyncSession,
    key: str,
    *,
    allowed: Callable[[str], bool] = lambda title: True,
    lock: asyncio.Lock | None = None,
    wanted: set[int] | None = None,
) -> Found:
    """Candidates for every step, with at most three searches. Never raises for YouTube's sake.

    `wanted` limits the single-step searches to those positions in `steps` (from 0). `lock` is held only
    around database work, so the caller's session can be shared."""
    lock = lock or asyncio.Lock()
    now = datetime.now(timezone.utc)

    async def saved(cache_key: str) -> tuple[dict, datetime] | None:
        async with lock:
            row = (await db.execute(select(ResourceCache.resources, ResourceCache.created_at)
                                    .where(ResourceCache.search_query == cache_key))).first()
        return (row[0], as_utc(row[1])) if row and now - as_utc(row[1]) < FRESH_FOR else None

    async def save(cache_key: str, found: dict, at: datetime) -> None:
        async with lock:
            await upsert(db, ResourceCache,
                         [{"search_query": cache_key, "resources": found, "created_at": at}], "search_query")
            await db.commit()

    spent = 0  # searches this call made: what is saved costs none

    async def spend(search) -> object:
        nonlocal spent
        spent += 1
        return await asyncio.wait_for(search, SEARCH_TIMEOUT_S)

    pool_key = f"{rs.RULES_VERSION}:videos:{language or ''}:{skill}"
    pool, saved_at = await saved(pool_key) or (None, now)
    stopped = None
    candidates, playlist = [[] for _ in steps], None
    try:
        if pool is None:
            pool = {**await spend(_search(client, key, skill, language, SEARCHES[0], set())), "searches": 1}
            await save(pool_key, pool, saved_at)
        candidates, without, playlist = _candidates(steps, skill, pool, allowed)
        if 2 * without > len(steps) and pool["searches"] < len(SEARCHES):
            seen = {p["id"] for p in pool["playlists"]}
            more = await spend(_search(client, key, skill, language, SEARCHES[1], seen))
            have = {v["id"] for v in pool["videos"]}
            pool = {"playlists": pool["playlists"] + more["playlists"],
                    "videos": pool["videos"] + [v for v in more["videos"] if v["id"] not in have],
                    "searches": 2}
            await save(pool_key, pool, saved_at)
            candidates, _, playlist = _candidates(steps, skill, pool, allowed)
        for at, step in enumerate(steps):  # step 1 first
            if candidates[at] or (wanted is not None and at not in wanted):
                continue
            query = f"{step.title} {skill}"
            step_key = f"{rs.RULES_VERSION}:step-video:{language or ''}:{query}"
            if hit := await saved(step_key):
                found = hit[0]["videos"]
            elif spent < MAX_SEARCHES:
                found = await spend(_search_step(client, key, query, language))
                await save(step_key, {"videos": found}, now)
            else:
                continue
            candidates[at] = _ranked(found, query, allowed)
    except Exception as e:  # noqa: BLE001 - quota or network; the message can hold the API key
        logger.warning("[Videos] search for '%s' stopped: %s", skill, type(e).__name__)
        stopped = e
    return Found(candidates, stopped, playlist)
