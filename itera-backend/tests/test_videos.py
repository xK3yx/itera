"""A pathway's videos: playlists and what is inside them, then single searches for the steps left without."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, update

from app.models.resource_cache import ResourceCache
from app.pathways import videos
from app.pathways.drafts import StepDraft
from app.services.resource_search import QuotaError

pytestmark = pytest.mark.asyncio

SKILL = "data structures and algorithms"


def step(title, *points):
    return StepDraft(title=title, goal="g", hours=1, key_points=list(points) or ["x", "y", "z"])


class YouTube:
    """A fake Data API. Each search is {playlist id: (title, [(video id, title), ...])}, one dict per playlist
    search. `singles` is {words in the query: [(video id, title), ...]}, for the searches for one video."""

    def __init__(self, *searches, singles=None, details=None, fail=None):
        self.searches, self.details, self.fail = list(searches), details or {}, fail or {}
        self.singles = singles or {}
        self.calls = []

    def count(self, endpoint):
        return sum(1 for name, _ in self.calls if name == endpoint)

    def queries(self, kind):
        return [p["q"] for name, p in self.calls if name == "search" and p["type"] == kind]

    def _playlists(self):
        return {pid: entry for found in self.searches for pid, entry in found.items()}

    def handle(self, request):
        endpoint, p = request.url.path.rsplit("/", 1)[1], dict(request.url.params)
        self.calls.append((endpoint, p))
        if failure := self.fail.get((endpoint, self.count(endpoint))):
            return failure
        if endpoint == "search" and p["type"] == "video":
            return httpx.Response(200, json={"items": [
                {"id": {"videoId": vid}, "snippet": {"title": title, "description": "", "channelTitle": "Solo"}}
                for words, found in self.singles.items() if words in p["q"] for vid, title in found]})
        if endpoint == "search":
            found = self.searches[min(len(self.queries("playlist")), len(self.searches)) - 1]
            return httpx.Response(200, json={"items": [
                {"id": {"playlistId": pid}, "snippet": {
                    "title": title, "description": "", "channelTitle": f"ch-{pid}", "channelId": f"ch-{pid}"}}
                for pid, (title, _) in found.items()]})
        if endpoint == "playlists":
            return httpx.Response(200, json={"items": [
                {"id": pid, "snippet": {}, "contentDetails": {"itemCount": len(self._playlists()[pid][1])}}
                for pid in p["id"].split(",")]})
        if endpoint == "channels":
            return httpx.Response(200, json={"items": []})
        if endpoint == "playlistItems":
            entries = self._playlists()[p["playlistId"]][1]
            start = int(p.get("pageToken") or 0)
            page = {"items": [{"snippet": {"resourceId": {"videoId": vid}, "title": title}}
                              for vid, title in entries[start:start + 50]]}
            if start + 50 < len(entries):
                page["nextPageToken"] = str(start + 50)
            return httpx.Response(200, json=page)
        titles = {vid: title for _, entries in self._playlists().values() for vid, title in entries}
        titles |= {vid: title for found in self.singles.values() for vid, title in found}
        items = []
        for vid in p["id"].split(","):
            extra = self.details.get(vid, {})
            if extra.get("removed"):
                continue
            items.append({
                "id": vid,
                "snippet": {"title": titles[vid], "channelTitle": "A channel",
                            **({"defaultAudioLanguage": extra["language"]} if "language" in extra else {})},
                "contentDetails": {"duration": extra.get("duration", "PT12M")},
                "status": {"privacyStatus": extra.get("privacy", "public")},
            })
        return httpx.Response(200, json={"items": items})


async def find(db, youtube, steps, skill=SKILL, language=None, allowed=lambda title: True):
    async with httpx.AsyncClient(transport=httpx.MockTransport(youtube.handle)) as client:
        return await videos.step_videos(skill, language, steps, client, db, "key", allowed=allowed)


def urls(candidates):
    return [c["url"] for c in candidates]


def watch(vid, pid="PL1"):
    return f"https://www.youtube.com/watch?v={vid}&list={pid}"


def listing(pid="PL1"):
    return f"https://www.youtube.com/playlist?list={pid}"


COURSE = {"PL1": ("Data Structures and Algorithms full course", [
    ("v1", "Introduction and welcome"), ("v2", "Hash Tables explained"), ("v3", "Merge Sort and Quick Sort"),
    ("v4", "Linked Lists"), ("v5", "Binary Search Trees")])}
STEPS = [step("Hash Tables", "collisions"), step("Sorting", "merge sort", "quick sort"), step("Linked Lists")]


async def test_one_search_of_50_covers_every_step(db_session):
    youtube = YouTube(COURSE)
    found = await find(db_session, youtube, STEPS, language="python")
    assert youtube.count("search") == 1 and found.stopped is None
    params = youtube.calls[0][1]
    assert (params["type"], params["maxResults"]) == ("playlist", "50")
    assert SKILL in params["q"] and "python" in params["q"]
    assert [urls(c) for c in found.candidates] == [
        [watch("v2")], [watch("v3")], [watch("v4")]]
    assert found.candidates[0][0] == {"title": "Hash Tables explained", "url": watch("v2"), "channel": "A channel"}


async def test_the_best_four_playlists_are_read_to_100_videos(db_session):
    many = {f"PL{n}": (f"Data Structures and Algorithms course {n}",
                       [(f"p{n}v{i}", f"Lesson {i}") for i in range(130)]) for n in range(1, 7)}
    youtube = YouTube(many)
    await find(db_session, youtube, [step("Lesson")], skill=SKILL)
    read = [p["playlistId"] for name, p in youtube.calls if name == "playlistItems"]
    assert len(set(read)) == 4 and len(read) == 8  # two pages of 50 each
    assert all(len(p["id"].split(",")) <= 50 for name, p in youtube.calls if name == "videos")


async def test_removed_private_short_and_foreign_videos_are_dropped(db_session):
    course = {"PL1": ("Data Structures and Algorithms full course", [
        (v, f"Hash Tables part {v}") for v in ("gone", "private", "short", "hindi", "english", "unset", "music")])}
    youtube = YouTube(course, details={
        "gone": {"removed": True}, "private": {"privacy": "private"}, "short": {"duration": "PT2M59S"},
        "hindi": {"language": "hi"}, "english": {"language": "en-GB", "duration": "PT3M"},
        "music": {"language": "zxx"}})
    found = await find(db_session, youtube, [step("Hash Tables")])
    assert urls(found.candidates[0]) == [watch("english"), watch("unset")]


async def test_a_step_gets_at_most_five_best_first_and_exam_cramming_last(db_session):
    titles = ["Hash Tables one shot revision", "Hashing", "Hash Tables and collisions", "Cooking rice",
              "Hash functions", "Hash maps", "Open addressing collisions", "Hash Tables"]
    course = {"PL1": ("Data Structures and Algorithms full course",
                      [(f"v{n}", t) for n, t in enumerate(titles)])}
    found = await find(db_session, YouTube(course), [step("Hash Tables", "collisions", "open addressing")])
    picked = [c["title"] for c in found.candidates[0]]
    assert picked[0] == "Hash Tables and collisions" and len(picked) == 5
    assert "Cooking rice" not in picked and "Hash Tables one shot revision" not in picked


async def test_titles_the_learner_cannot_use_are_left_out(db_session):
    course = {"PL1": ("Data Structures and Algorithms full course", [("j", "Hash Tables in Java"),
                                                                    ("p", "Hash Tables in Python")])}
    found = await find(db_session, YouTube(course), [step("Hash Tables")], allowed=lambda t: "Java" not in t)
    assert urls(found.candidates[0]) == [watch("p")]


SECOND = {"PL2": ("Data Structures and Algorithms lessons", [("g1", "Graph Traversal"), ("h1", "Heaps")])}


async def test_it_searches_again_when_more_than_half_have_nothing(db_session):
    youtube = YouTube(COURSE, SECOND)
    steps = [step("Hash Tables"), step("Graph Traversal"), step("Heaps")]
    found = await find(db_session, youtube, steps)
    assert youtube.count("search") == 2 and found.stopped is None
    assert len(set(youtube.queries("playlist"))) == 2
    assert [c[0]["url"] for c in found.candidates] == [watch("v2"), watch("g1", "PL2"), watch("h1", "PL2")]


async def test_half_without_a_video_is_not_enough_for_a_second_playlist_search(db_session):
    youtube = YouTube(COURSE, SECOND)
    found = await find(db_session, youtube, [step("Hash Tables"), step("Graph Traversal")])
    assert len(youtube.queries("playlist")) == 1 and len(youtube.queries("video")) == 1
    assert found.candidates[1] == []


async def test_a_whole_playlist_is_never_a_steps_candidate(db_session):
    found = await find(db_session, YouTube(COURSE), [step("Hash Tables"), step("Linked Lists"), step("Juggling")])
    assert not any("/playlist?" in url for step_urls in found.candidates for url in urls(step_urls))
    assert found.playlist == {"title": COURSE["PL1"][0], "url": listing(), "channel": "ch-PL1"}


UNFOUND = [step("Juggling"), step("Unicycles"), step("Hash Tables"), step("Stilts")]
SINGLES = {"Juggling": [("j", "Juggling data structures")], "Unicycles": [("u", "Unicycles and algorithms")],
           "Stilts": [("s", "Stilts for data structures")]}


def single(vid):
    return f"https://www.youtube.com/watch?v={vid}"


async def test_what_is_left_of_three_searches_goes_to_the_first_steps_without(db_session):
    youtube = YouTube(COURSE, COURSE, singles=SINGLES)  # three of four lack: a second playlist search
    found = await find(db_session, youtube, UNFOUND, language="python")
    assert youtube.count("search") == 3 and len(youtube.queries("video")) == 1
    query = youtube.queries("video")[0]
    assert "Juggling" in query and SKILL in query and "python" in query
    assert [urls(c) for c in found.candidates] == [[single("j")], [], [watch("v2")], []]
    assert found.candidates[0] == [{"title": "Juggling data structures", "url": single("j"), "channel": "A channel"}]


async def test_one_playlist_search_leaves_two_for_single_steps(db_session):
    youtube = YouTube(COURSE, singles=SINGLES)
    steps = [step("Hash Tables"), step("Sorting", "merge sort"), step("Juggling"), step("Linked Lists"),
             step("Unicycles")]
    found = await find(db_session, youtube, steps)
    assert len(youtube.queries("playlist")) == 1
    assert [q.split()[0] for q in youtube.queries("video")] == ["Juggling", "Unicycles"]
    assert urls(found.candidates[4]) == [single("u")]


async def test_a_single_videos_topic_language_and_length_are_checked(db_session):
    singles = {"Juggling": [(v, f"Juggling data structures {v}") for v in ("short", "hindi", "gone", "java", "good")]
               + [("off", "Cooking rice")]}
    youtube = YouTube(COURSE, COURSE, singles=singles, details={
        "short": {"duration": "PT2M"}, "hindi": {"language": "hi"}, "gone": {"removed": True}})
    found = await find(db_session, youtube, [step("Juggling")], allowed=lambda t: "java" not in t)
    assert urls(found.candidates[0]) == [single("good")]


async def test_a_steps_search_is_saved_for_30_days(db_session):
    steps = [step("Hash Tables"), step("Juggling")]
    first = await find(db_session, YouTube(COURSE, singles=SINGLES), steps)
    again = YouTube(COURSE, singles=SINGLES)
    assert (await find(db_session, again, steps)).candidates == first.candidates
    assert again.calls == []
    await db_session.execute(update(ResourceCache).values(
        created_at=datetime.now(timezone.utc) - timedelta(days=31)))
    old = YouTube(COURSE, singles=SINGLES)
    await find(db_session, old, steps)
    assert len(old.queries("video")) == 1


async def test_only_the_wanted_steps_are_searched_for(db_session):
    youtube = YouTube(COURSE, COURSE, singles=SINGLES)
    async with httpx.AsyncClient(transport=httpx.MockTransport(youtube.handle)) as client:
        await videos.step_videos(SKILL, None, UNFOUND, client, db_session, "key", wanted={3})
    assert [q.split()[0] for q in youtube.queries("video")] == ["Stilts"]


async def test_never_more_than_three_searches(db_session):
    youtube = YouTube(COURSE, COURSE)
    found = await find(db_session, youtube, [step("Juggling"), step("Unicycles"), step("Stilts")])
    assert youtube.count("search") == 3 and found.stopped is None


async def test_the_same_skill_costs_no_search_for_30_days(db_session):
    youtube = YouTube(COURSE, SECOND)
    steps = [step("Hash Tables"), step("Graph Traversal"), step("Heaps")]
    first = await find(db_session, youtube, steps, language="python")
    again = YouTube(COURSE, SECOND)
    assert (await find(db_session, again, steps, language="python")).candidates == first.candidates
    assert again.calls == []
    await find(db_session, again, [step("Juggling")], language="python")  # both playlist searches have been made
    assert again.queries("playlist") == []

    await find(db_session, again, [step("Hash Tables")], language=None)  # another language, another search
    assert len(again.queries("playlist")) == 1
    await db_session.execute(update(ResourceCache).values(
        created_at=datetime.now(timezone.utc) - timedelta(days=31)))
    old = YouTube(COURSE)
    await find(db_session, old, [step("Hash Tables")], language="python")
    assert old.count("search") == 1
    await find(db_session, old, [step("Hash Tables")], language="python")
    assert old.count("search") == 1  # saved afresh


QUOTA = httpx.Response(403, json={"error": {"errors": [{"reason": "quotaExceeded"}]}})


async def test_a_spent_quota_says_so_and_saves_nothing(db_session):
    youtube = YouTube(COURSE, fail={("search", 1): QUOTA})
    found = await find(db_session, youtube, STEPS)
    assert isinstance(found.stopped, QuotaError) and found.candidates == [[], [], []]
    assert (await db_session.execute(select(ResourceCache))).first() is None


@pytest.mark.parametrize("endpoint", ["playlistItems", "videos"])
async def test_an_error_after_the_search_stops_it_too(db_session, endpoint):
    youtube = YouTube(COURSE, fail={(endpoint, 1): httpx.Response(500)})
    found = await find(db_session, youtube, STEPS)
    assert found.stopped is not None and not isinstance(found.stopped, QuotaError)
    assert found.candidates == [[], [], []]


async def test_a_failed_second_search_keeps_what_the_first_found(db_session):
    youtube = YouTube(COURSE, fail={("search", 2): QUOTA})
    found = await find(db_session, youtube, [step("Hash Tables"), step("Graph Traversal"), step("Heaps")])
    assert isinstance(found.stopped, QuotaError)
    assert urls(found.candidates[0]) == [watch("v2")]


async def test_no_results_is_not_an_error(db_session):
    youtube = YouTube({})
    found = await find(db_session, youtube, STEPS)
    assert found.stopped is None and found.candidates == [[], [], []]
    assert youtube.count("search") == 3


async def test_a_failed_step_search_keeps_the_rest(db_session):
    youtube = YouTube(COURSE, fail={("search", 2): QUOTA})
    found = await find(db_session, youtube, [step("Hash Tables"), step("Juggling")])
    assert isinstance(found.stopped, QuotaError)
    assert urls(found.candidates[0]) == [watch("v2")] and found.playlist["url"] == listing()


@pytest.mark.parametrize("title, video", [
    ("Glazing", "How to glaze"),
    ("Organizing", "Organize your talk"),
    ("Speeches", "Writing a speech"),
    ("PivotTables", "Pivot Tables"),
    ("Formatting", "Cell format"),
])
async def test_word_endings_and_joined_words_still_match(db_session, title, video):
    course = {"PL1": ("Data Structures and Algorithms full course", [("v", video)])}
    found = await find(db_session, YouTube(course), [step(title)])
    assert urls(found.candidates[0]) == [watch("v")]


async def test_a_look_alike_word_does_not_match(db_session):
    course = {"PL1": ("Data Structures and Algorithms full course", [("v", "Formulas")])}
    found = await find(db_session, YouTube(course), [step("Formatting")])
    assert found.candidates[0] == []


@pytest.mark.parametrize("word", ["Software", "File", "Architecture", "Engineering"])
async def test_generic_words_stay_generic_after_stemming(db_session, word):
    course = {"PL1": ("Data Structures and Algorithms full course", [("v", f"{word} tour")])}
    found = await find(db_session, YouTube(course), [step(word)])
    assert found.candidates[0] == []


@pytest.mark.parametrize("title, video", [
    ("Gather materials and tools", "What are the best supplies for beginners?"),
    ("Art supplies", "Choosing your materials"),
    ("Choosing a paper supply", "Paper and other materials"),
])
async def test_supplies_and_materials_are_one_word(db_session, title, video):
    course = {"PL1": ("Data Structures and Algorithms full course", [("v", video)])}
    found = await find(db_session, YouTube(course), [step(title)])
    assert urls(found.candidates[0]) == [watch("v")]
