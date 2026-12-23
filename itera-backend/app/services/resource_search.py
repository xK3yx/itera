"""
Find real, English, on-topic learning resources for a roadmap topic.

Every link comes from an API result or is an honestly labelled search/browse
page. Nothing is guessed. YouTube results are filtered (English only, on topic,
no clashing programming language) and then ranked, preferring well-known
educational channels and real courses over short clips.

Quota: YouTube allows about 100 searches a day. The other lookups cost 1 unit
a call from a separate allowance of 10,000.
"""
from __future__ import annotations

import asyncio
import html
import logging
import math
import re
from urllib.parse import quote_plus

import httpx

logger = logging.getLogger(__name__)

YT_API = "https://www.googleapis.com/youtube/v3"
FREECODECAMP_CHANNEL_ID = "UC8butISFwT-Wl7EV0hUK0BQ"
FREECODECAMP_BROWSE_URL = "https://www.freecodecamp.org/learn"

# Bump when the selection rules change, so cached results from older rules are not reused.
RULES_VERSION = "v4"

# Lower-cased channel titles of educators known for clear, English, full-length courses.
TRUSTED_CHANNELS = {
    "freecodecamp.org", "cs50", "mit opencourseware", "stanford online", "harvard university",
    "corey schafer", "programming with mosh", "traversy media", "fireship", "the net ninja",
    "net ninja", "tech with tim", "bro code", "web dev simplified", "kevin powell",
    "techworld with nana", "3blue1brown", "statquest with josh starmer", "sentdex",
    "andrej karpathy", "deeplearningai", "neetcode", "abdul bari", "derek banas",
    "academind", "the coding train", "hussein nasser", "arjancodes", "mcoding",
    "computerphile", "google for developers", "microsoft developer", "aws events",
    "ibm technology", "simplilearn", "edureka!", "great learning", "amigoscode",
}

# Programming languages, for keeping a topic's language consistent with its results.
# Patterns are matched against lower-cased text.
LANGUAGES: dict[str, str] = {
    "python": r"\bpython\b",
    "javascript": r"\bjavascript\b|\bjs\b",
    "typescript": r"\btypescript\b",
    "java": r"\bjava\b(?!\s*script)",
    "c++": r"\bc\+\+|\bcpp\b",
    "c#": r"\bc#|\bc sharp\b|\bcsharp\b",
    "c": r"(?<![\w+#])c(?= programming| language| tutorial| course| for beginners)",
    "go": r"\bgolang\b|\bgo (?:programming|language|tutorial|course)\b",
    "rust": r"\brust\b",
    "php": r"\bphp\b",
    "ruby": r"\bruby\b",
    "kotlin": r"\bkotlin\b",
    "swift": r"\bswift\b",
    "dart": r"\bdart\b",
    "scala": r"\bscala\b",
    "sql": r"\bsql\b|\bmysql\b|\bpostgres(?:ql)?\b",
}
_LANG_RE = {name: re.compile(pat) for name, pat in LANGUAGES.items()}

# Words that mark a Latin-script title as being in, or taught in, another language.
NON_ENGLISH_MARKERS = re.compile(
    r"\b(?:hindi|urdu|bangla|bengali|tamil|telugu|kannada|malayalam|marathi|gujarati|punjabi|"
    r"nepali|sinhala|arabic|español|espanol|spanish|portugu[eê]s|portuguese|fran[cç]ais|french|"
    r"deutsch|german|italiano|italian|t[uü]rk[cç]e|turkish|indonesia|bahasa|tagalog|filipino|"
    r"vietnamese|ti[eế]ng vi[eệ]t|russian|русский|polski|polish|"
    r"curso|completo|desde cero|para principiantes|aula|programa[cç][aã]o|iniciantes|"
    r"kursus|belajar|dasar|pemula|dersleri|e[gğ]itimi|lernen|anf[aä]nger|f[uü]r|"
    r"d[ée]butants?|cours|corso|principianti|tutoriel)\b",
    re.IGNORECASE,
)

_STOPWORDS = {
    "a", "an", "and", "the", "to", "of", "for", "in", "on", "with", "how", "what", "is", "are",
    "intro", "introduction", "basics", "basic", "beginner", "beginners", "tutorial", "tutorials",
    "course", "courses", "full", "guide", "learn", "learning", "programming", "complete",
    "fundamentals", "using", "your", "from", "into", "via", "best", "practice", "practical",
    "understanding", "mastering", "working", "getting", "started", "overview", "essentials",
    "core", "concepts", "key", "effective", "modern", "hands", "exploring", "deep", "dive",
    "implementing", "building", "applying", "techniques", "principles", "part",
}


# ---------- Pure helpers (unit-tested) ----------

def languages_in(text: str) -> set[str]:
    """Programming languages named in the text."""
    low = (text or "").lower()
    return {name for name, rx in _LANG_RE.items() if rx.search(low)}


def topic_language(*texts: str) -> str | None:
    """The main programming language of a topic, read from its own text first, then its context."""
    for text in texts:
        found = languages_in(text)
        if found:
            # Prefer the most specific match when e.g. both "c" and "c++" hit.
            for name in LANGUAGES:
                if name in found:
                    return name
    return None


def is_english_title(title: str) -> bool:
    """English titles use ASCII letters only and carry no other-language marker words."""
    if any(ch.isalpha() and not ch.isascii() for ch in title):
        return False
    return not NON_ENGLISH_MARKERS.search(title)


def is_english_metadata(*language_codes: str | None) -> bool:
    """YouTube's own language fields, when present, must be English."""
    codes = [c for c in language_codes if c]
    return all(c.lower().startswith("en") for c in codes)


def keyword_list(text: str, singular: bool = True) -> list[str]:
    """Meaningful words in order, without duplicates. Singular forms by default, for matching."""
    out: list[str] = []
    for w in re.findall(r"[a-z0-9+#.]+", (text or "").lower()):
        w = w.strip(".")
        if singular:
            w = _singular(w)
        if (len(w) > 2 or w in LANGUAGES) and w not in _STOPWORDS and w not in out:
            out.append(w)
    return out


def _singular(w: str) -> str:
    """'tokens' and 'token' should match. Applied to both sides, so imperfect stems still line up."""
    if len(w) > 4 and w.endswith("s") and not w.endswith("ss") and w not in LANGUAGES:
        return w[:-1]
    return w


def keywords(text: str) -> set[str]:
    return set(keyword_list(text))


def phrases(text: str) -> set[str]:
    """Adjacent keyword pairs, e.g. 'data types', so a shared generic word like 'data' is not enough."""
    words = keyword_list(text)
    return {f"{a} {b}" for a, b in zip(words, words[1:])}


def short_query(title: str, language: str | None, max_words: int = 5) -> str:
    """A short search built from the topic title. Long, very specific queries return nothing on YouTube."""
    words = [w for w in keyword_list(title, singular=False) if w != language][:max_words]
    if language:
        words.append(language)
    return " ".join(words) or (title or "").strip()


COURSE_SIGNAL = re.compile(r"full course|complete course|for beginners|crash course|bootcamp|"
                           r"tutorial for beginners|masterclass|from scratch|zero to", re.IGNORECASE)


# Words too common in course titles to show, alone, that a result is about the topic.
GENERIC_WORDS = {
    "file", "data", "system", "setup", "install", "installation", "project", "management",
    "design", "application", "app", "code", "development", "tool", "tooling", "process",
    "architecture", "framework", "service", "feature", "method", "performance", "advanced",
    "web", "software", "computer", "science", "engineering", "skill", "level", "step",
}


def _topic_hits(title: str, query: str, language: str | None) -> set[str]:
    """Specific topic words (not the language, not generic words) the title shares with the query."""
    return (keywords(query) - {language or ""} - GENERIC_WORDS) & keywords(title)


def _teaches_other_language(title: str, language: str | None) -> bool:
    named = languages_in(title)
    return bool(language and named and language not in named)


def is_on_topic(title: str, description: str, query: str, language: str | None) -> bool:
    """Shares a real topic word with the query, or is a full course in the topic's language,
    and does not teach a different language. Only the title counts: descriptions are often
    long keyword lists."""
    if _teaches_other_language(title, language):
        return False
    wanted = keywords(query) - {language or ""} - GENERIC_WORDS
    if not wanted:
        return True
    if _topic_hits(title, query, language) or phrases(query) & phrases(title):
        return True
    return bool(language and language in languages_in(title) and COURSE_SIGNAL.search(title))


def is_strong_match(title: str, query: str, language: str | None) -> bool:
    """Stricter, for the single freeCodeCamp pick: a shared phrase, two topic words, or the
    topic's language plus a topic word. One shared generic word such as 'architecture' is not enough."""
    if _teaches_other_language(title, language):
        return False
    hits = _topic_hits(title, query, language)
    if phrases(query) & phrases(title) or len(hits) >= 2:
        return True
    return bool(hits and language and language in languages_in(title))


def is_trusted(channel_title: str) -> bool:
    return (channel_title or "").strip().lower() in TRUSTED_CHANNELS


def _iso_minutes(duration: str) -> float:
    """ISO 8601 duration (PT1H2M3S) to minutes."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration or "")
    if not m:
        return 0.0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 1440 + h * 60 + mi + s / 60


def score(candidate: dict, query: str) -> float:
    """Higher is better. Trusted educators first, then real courses, then topic fit and popularity."""
    title = candidate["title"]
    s = 0.0
    if is_trusted(candidate.get("channel", "")):
        s += 5
    if candidate["format"] == "playlist":
        items = candidate.get("item_count") or 0
        s += 2 if items >= 5 else (0.5 if items == 0 else (0 if items >= 3 else -3))
    else:
        minutes = candidate.get("minutes", 0)
        s += 2 if minutes >= 40 else (1 if minutes >= 20 else -2)
        s += min(math.log10((candidate.get("views") or 0) + 1) / 2, 4)
    s += min(math.log10((candidate.get("subscribers") or 0) + 1) / 2, 4)
    s += min(len(keywords(query) & keywords(title)), 3) * 0.5
    s += 1.5 if phrases(query) & phrases(title) else 0
    s += 1 if languages_in(query) & languages_in(title) else 0
    s += 0.5 if re.search(r"full course|complete course|for beginners", title, re.I) else 0
    return s


# Last-minute exam material: fine for someone who asked for it, a poor first lesson for anyone else.
EXAM_CRAM = [re.compile(p, re.I) for p in (
    r"\bone[\s-]?shot\b", r"\brevision\b", r"\bsemester\b", r"\bmcqs?\b", r"\bprevious years?'? questions?\b")]


def is_exam_cram(title: str, asked: str) -> bool:
    return any(rx.search(title) and not rx.search(asked) for rx in EXAM_CRAM)


def select(candidates: list[dict], query: str, language: str | None, limit: int, learner: str = "") -> list[dict]:
    """Drop non-English or off-topic results, rank the rest (exam cramming last), and keep one per channel."""
    kept = [
        c for c in candidates
        if is_english_title(c["title"])
        and is_english_metadata(*c.get("languages", ()))
        and is_on_topic(c["title"], c.get("description", ""), query, language)
    ]
    asked = f"{query} {learner}"
    kept.sort(key=lambda c: (is_exam_cram(c["title"], asked), -score(c, query)))
    out, channels = [], set()
    for c in kept:
        if c.get("channel") in channels:
            continue
        channels.add(c.get("channel"))
        out.append(c)
        if len(out) == limit:
            break
    return out


# ---------- YouTube API ----------

class QuotaError(RuntimeError):
    """A day's allowance is used up. It comes back at midnight Pacific time."""


def read(response: httpx.Response, what: str) -> dict:
    """The reply's body, or the error it stands for. The message never holds the address, which has the key."""
    if response.status_code == 200:
        return response.json()
    message = f"YouTube {what} returned {response.status_code}"
    if response.status_code in (403, 429) and ("quotaExceeded" in response.text or "per day" in response.text):
        raise QuotaError(message)
    raise RuntimeError(message)


async def _yt_search(client: httpx.AsyncClient, key: str, q: str, kind: str, **extra) -> list[dict]:
    params = {
        "part": "snippet", "q": q, "type": kind, "maxResults": 10,
        "relevanceLanguage": "en", "safeSearch": "moderate", "key": key, **extra,
    }
    for wait in (2, 6, None):
        resp = await client.get(f"{YT_API}/search", params=params)
        # 429 is a short burst limit, not the daily quota: wait and try again.
        if resp.status_code != 429 or wait is None or "per day" in resp.text:
            break
        await asyncio.sleep(wait)
    out = []
    for item in read(resp, "search").get("items", []):
        sn = item.get("snippet", {})
        item_id = item.get("id", {})
        out.append({
            "id": item_id.get("playlistId") or item_id.get("videoId"),
            "format": "playlist" if kind == "playlist" else "video",
            "title": html.unescape(sn.get("title", "")),
            "description": html.unescape(sn.get("description", "")),
            "channel": html.unescape(sn.get("channelTitle", "")),
            "channel_id": sn.get("channelId"),
            "languages": [],
        })
    return [c for c in out if c["id"]]


async def _yt_details(client: httpx.AsyncClient, key: str, candidates: list[dict]) -> None:
    """Add language, length and popularity in one batched call (1 quota unit)."""
    if not candidates:
        return
    kind = candidates[0]["format"]
    endpoint = "playlists" if kind == "playlist" else "videos"
    part = "snippet,contentDetails" if kind == "playlist" else "snippet,contentDetails,statistics"
    resp = await client.get(
        f"{YT_API}/{endpoint}",
        params={"part": part, "id": ",".join(c["id"] for c in candidates), "key": key},
    )
    if resp.status_code != 200:
        return
    by_id = {it["id"]: it for it in resp.json().get("items", [])}
    for c in candidates:
        it = by_id.get(c["id"])
        if not it:
            continue
        sn, cd = it.get("snippet", {}), it.get("contentDetails", {})
        c["languages"] = [sn.get("defaultAudioLanguage"), sn.get("defaultLanguage")]
        if kind == "playlist":
            c["item_count"] = cd.get("itemCount", 0)
        else:
            c["minutes"] = _iso_minutes(cd.get("duration", ""))
            c["views"] = int(it.get("statistics", {}).get("viewCount", 0) or 0)


async def _playlist_audio_language(client: httpx.AsyncClient, key: str, candidates: list[dict]) -> None:
    """Playlists carry no audio language, so read it from each playlist's first video (about 1 unit each)."""
    async def first_video(c):
        resp = await client.get(f"{YT_API}/playlistItems", params={
            "part": "contentDetails", "playlistId": c["id"], "maxResults": 1, "key": key})
        if resp.status_code != 200:
            return None
        items = resp.json().get("items", [])
        return items[0]["contentDetails"].get("videoId") if items else None

    firsts = await asyncio.gather(*[first_video(c) for c in candidates])
    ids = {vid: c for vid, c in zip(firsts, candidates) if vid}
    if not ids:
        return
    resp = await client.get(f"{YT_API}/videos", params={"part": "snippet", "id": ",".join(ids), "key": key})
    if resp.status_code != 200:
        return
    for it in resp.json().get("items", []):
        sn = it.get("snippet", {})
        ids[it["id"]]["languages"] += [sn.get("defaultAudioLanguage"), sn.get("defaultLanguage")]


async def _channel_subscribers(client: httpx.AsyncClient, key: str, candidates: list[dict]) -> None:
    """Channel size as a quality signal, in one batched call (1 unit)."""
    channel_ids = list({c["channel_id"] for c in candidates if c.get("channel_id")})
    if not channel_ids:
        return
    resp = await client.get(f"{YT_API}/channels", params={
        "part": "statistics", "id": ",".join(channel_ids[:50]), "key": key})
    if resp.status_code != 200:
        return
    subs = {it["id"]: int(it.get("statistics", {}).get("subscriberCount", 0) or 0)
            for it in resp.json().get("items", [])}
    for c in candidates:
        c["subscribers"] = subs.get(c.get("channel_id"), 0)


def _youtube_resource(c: dict) -> dict:
    if c["format"] == "playlist":
        url = f"https://www.youtube.com/playlist?list={c['id']}"
    else:
        url = f"https://www.youtube.com/watch?v={c['id']}"
    return {"title": c["title"], "platform": "YouTube", "url": url, "type": "free",
            "format": c["format"], "channel": c["channel"]}


async def find_youtube(client, key: str, query: str, language: str | None, limit: int = 2,
                       learner: str = "") -> list[dict]:
    """Up to `limit` ranked, English, on-topic YouTube courses (playlists first, then long videos)."""
    playlists = await _yt_search(client, key, f"{query} full course", "playlist")
    playlists = [c for c in playlists if _passes_text_checks(c, query, language)]
    await _yt_details(client, key, playlists)
    await _playlist_audio_language(client, key, playlists)
    await _channel_subscribers(client, key, playlists)
    picked = select(playlists, query, language, limit=limit, learner=learner)
    if not picked:
        videos = await _yt_search(client, key, f"{query} full course", "video", videoDuration="long")
        videos = [c for c in videos if _passes_text_checks(c, query, language)]
        await _yt_details(client, key, videos)
        await _channel_subscribers(client, key, videos)
        picked = select(videos, query, language, limit=limit, learner=learner)
    return [_youtube_resource(c) for c in picked]


def _passes_text_checks(c: dict, query: str, language: str | None) -> bool:
    """The free checks, run before spending quota on details."""
    return is_english_title(c["title"]) and is_on_topic(c["title"], c.get("description", ""), query, language)


async def find_freecodecamp(client, key: str, query: str, language: str | None) -> dict | None:
    """A real freeCodeCamp course from its YouTube channel, where most of its full courses live."""
    picked = await _freecodecamp_search(client, key, query, query, language)
    if not picked and language and query != language:
        # Nothing on this exact topic: take freeCodeCamp's best course for the language,
        # still ranked by how well it fits the topic.
        picked = await _freecodecamp_search(client, key, language, query, language)
    if not picked:
        return None
    v = picked[0]
    return {"title": v["title"], "platform": "freeCodeCamp",
            "url": f"https://www.youtube.com/watch?v={v['id']}", "type": "free", "format": "video"}


async def _freecodecamp_search(client, key: str, q: str, topic_query: str, language: str | None) -> list[dict]:
    widened = q != topic_query
    videos = await _yt_search(client, key, q, "video", channelId=FREECODECAMP_CHANNEL_ID)
    await _yt_details(client, key, videos)
    fits = [
        v for v in videos
        if v.get("minutes", 0) >= 20
        and (is_on_topic(v["title"], "", topic_query, language) if widened
             else is_strong_match(v["title"], topic_query, language))
    ]
    return select(fits, topic_query, language, limit=1)


# ---------- Public entry point ----------

async def find_resources(client: httpx.AsyncClient, yt_key: str, query: str, language: str | None) -> tuple[list[dict], bool]:
    """All resources for one topic, and whether every API lookup succeeded.

    `query` should be short and name the topic's language (see short_query). When a
    lookup fails (no key, quota used up, network), honest fallback links are returned
    and `complete` is False, so the caller does not cache them as final.
    """
    resources: list[dict] = []
    fcc = None
    complete = bool(yt_key)
    if yt_key:
        try:
            resources += await find_youtube(client, yt_key, query, language)
        except Exception as e:
            complete = False
            logger.warning("[Resources] YouTube search failed for '%s': %s", query, e)
        try:
            fcc = await find_freecodecamp(client, yt_key, query, language)
        except Exception as e:
            complete = False
            logger.warning("[Resources] freeCodeCamp search failed for '%s': %s", query, e)

    if not any(r["platform"] == "YouTube" for r in resources):
        resources.append({
            "title": f"Search YouTube: {query} (English)",
            "platform": "YouTube",
            "url": "https://www.youtube.com/results?search_query="
                   + quote_plus(f"{query} full course in English"),
            "type": "free",
            "format": "search",
        })

    resources.append(fcc or {
        "title": "Browse freeCodeCamp's free courses",
        "platform": "freeCodeCamp",
        "url": FREECODECAMP_BROWSE_URL,
        "type": "free",
        "format": "browse",
    })

    resources.append({
        "title": f"Search Coursera: {query}",
        "platform": "Coursera",
        "url": f"https://www.coursera.org/search?query={quote_plus(query)}&language=English",
        "type": "paid",
        "format": "search",
    })
    resources.append({
        "title": f"Search Udemy: {query}",
        "platform": "Udemy",
        "url": f"https://www.udemy.com/courses/search/?q={quote_plus(query)}&lang=en",
        "type": "paid",
        "format": "search",
    })
    return resources, complete
