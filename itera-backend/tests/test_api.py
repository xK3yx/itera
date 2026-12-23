"""Health and admin endpoints."""
import pytest

from tests.conftest import register

pytestmark = pytest.mark.asyncio


async def test_health_reports_app_version(client):
    from app.main import APP_VERSION

    res = await client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "healthy", "app": "Itera", "version": APP_VERSION}


async def test_admin_endpoints_reject_regular_users(client):
    headers = await register(client)
    for path in ("/api/v3/admin/llm-logs", "/api/v3/admin/llm-logs/summary"):
        res = await client.get(path, headers=headers)
        assert res.status_code == 403, path


async def test_admin_endpoints_allow_configured_admin(client):
    headers = await register(client, "admin@example.com", "admin")
    res = await client.get("/api/v3/admin/llm-logs", headers=headers)
    assert res.status_code == 200, res.text


async def test_admin_llm_summary_with_no_calls(client):
    headers = await register(client, "admin@example.com", "admin")
    res = await client.get("/api/v3/admin/llm-logs/summary", headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["total_calls"] == 0


async def test_old_roadmap_routes_are_gone(client):
    headers = await register(client)
    assert (await client.get("/api/v3/roadmaps/", headers=headers)).status_code == 404
    res = await client.post("/api/v1/admin/reindex-all", headers=headers)
    assert res.status_code == 404


async def test_the_site_has_its_own_awake_check(client):
    """EasyPrivacy, in Brave and most ad blockers, blocks "||onrender.com/health"."""
    res = await client.get("/api/awake")
    assert res.status_code == 200
    assert res.json() == (await client.get("/health")).json()
