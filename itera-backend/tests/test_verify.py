from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.models.link_check import LinkCheck
from app.pathways.verify import verify_many, verify_url

pytestmark = pytest.mark.asyncio

URL = "https://example.org/page"


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _unreachable(request):
    raise AssertionError(f"no request expected, got {request.method} {request.url}")


async def _cached(db, ok, age_days):
    db.add(LinkCheck(url=URL, ok=ok, status=200, checked_at=datetime.now(timezone.utc) - timedelta(days=age_days)))
    await db.commit()


@pytest.mark.parametrize("status, expected", [(200, True), (204, True), (404, False), (500, False)])
async def test_status_decides(db_session, status, expected):
    async with _client(lambda request: httpx.Response(status)) as client:
        assert await verify_url(URL, client, db_session) is expected
    stored = await db_session.get(LinkCheck, URL)
    assert (stored.ok, stored.status) == (expected, status)


@pytest.mark.parametrize("head_status", [403, 405, 501])
async def test_head_refused_falls_back_to_get(db_session, head_status):
    def handler(request):
        return httpx.Response(head_status if request.method == "HEAD" else 200)

    async with _client(handler) as client:
        assert await verify_url(URL, client, db_session) is True


async def test_redirects_are_followed(db_session):
    def handler(request):
        if request.url.path == "/page":
            return httpx.Response(301, headers={"location": "https://example.org/gone"})
        return httpx.Response(404)

    async with _client(handler) as client:
        assert await verify_url(URL, client, db_session) is False


@pytest.mark.parametrize("body, expected", [("<title>Video unavailable</title>", False),
                                            ("This video isn't available any more", False),
                                            ("<title>Loops in Python</title>", True)])
async def test_youtube_soft_404(db_session, body, expected):
    async with _client(lambda request: httpx.Response(200, text="" if request.method == "HEAD" else body)) as client:
        assert await verify_url("https://www.youtube.com/watch?v=abc", client, db_session) is expected


async def test_body_is_only_fetched_for_soft_404_hosts(db_session):
    methods = []

    def handler(request):
        methods.append(request.method)
        return httpx.Response(200, text="Video unavailable")

    async with _client(handler) as client:
        assert await verify_url(URL, client, db_session) is True
    assert methods == ["HEAD"]


async def test_fresh_cache_is_returned_without_a_request(db_session):
    await _cached(db_session, ok=True, age_days=6)
    async with _client(_unreachable) as client:
        assert await verify_url(URL, client, db_session) is True


async def test_stale_cache_is_checked_again(db_session):
    await _cached(db_session, ok=True, age_days=8)
    async with _client(lambda request: httpx.Response(404)) as client:
        assert await verify_url(URL, client, db_session) is False
    await db_session.commit()
    db_session.expire_all()
    assert (await db_session.get(LinkCheck, URL)).ok is False


async def test_timeout_is_false_and_stored(db_session):
    def handler(request):
        raise httpx.ConnectTimeout("slow", request=request)

    async with _client(handler) as client:
        assert await verify_url(URL, client, db_session) is False
    stored = await db_session.get(LinkCheck, URL)
    assert (stored.ok, stored.status) == (False, None)


async def test_verify_many_checks_each_url_once(db_session):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(404 if "dead" in str(request.url) else 200)

    urls = [URL, "https://example.org/dead", URL]
    async with _client(handler) as client:
        result = await verify_many(urls, client, db_session)
    assert result == {URL: True, "https://example.org/dead": False}
    assert sorted(seen) == ["https://example.org/dead", URL]


@pytest.mark.parametrize("url", ["https://www.youtube.com/watch?v=gone", "https://youtu.be/gone"])
async def test_youtube_soft_404_in_another_language(db_session, url):
    # YouTube translates its message to the viewer's location; the player status is not translated.
    body = '"playabilityStatus":{"status":"ERROR","reason":"এই ভিডিও উপলভ্য নেই"'
    async with _client(lambda request: httpx.Response(200, text=body)) as client:
        assert await verify_url(url, client, db_session) is False
