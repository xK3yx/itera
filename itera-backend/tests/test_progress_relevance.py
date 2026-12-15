import importlib.util

import pytest

from app.services.relevance import relevance_passes
from tests.conftest import register


def _kw(pct):
    return {
        "match_percentage": pct,
        "matched_keywords": ["for"],
        "unmatched_keywords": ["while"],
        "total_keywords": 2,
        "matched_count": 1,
    }


def test_relevance_passes_on_keyword_match():
    assert relevance_passes(_kw(20.0))[0] is True


def test_relevance_fails_below_threshold():
    assert relevance_passes(_kw(10.0))[0] is False


def test_match_details_has_no_semantic_score():
    _, details = relevance_passes(_kw(20.0))
    assert "semantic_score" not in details
    assert set(details) == {"keyword_match_percentage", "keywords_matched", "keywords_missed"}


def test_no_chroma_import():
    assert importlib.util.find_spec("app.services.chroma_service") is None


@pytest.mark.asyncio
async def test_reindex_route_gone(client):
    headers = await register(client, "admin@example.com", "admin")
    res = await client.post("/api/v3/admin/reindex-all", headers=headers)
    assert res.status_code in (404, 405)


def test_topic_without_keywords_does_not_block_the_log():
    from app.services.relevance import relevance_passes

    ok, details = relevance_passes({"match_percentage": 0.0, "total_keywords": 0, "matched_keywords": [], "unmatched_keywords": []})
    assert ok is True
    assert details["keyword_match_percentage"] == 0.0
