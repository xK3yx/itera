"""The files Render and Vercel read."""
import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
RENDER = ROOT / "render.yaml"
VERCEL = ROOT / "itera-frontend" / "vercel.json"


@pytest.fixture(scope="module")
def service():
    if not RENDER.parent.joinpath("docker-compose.yml").exists():
        pytest.skip("repository root not present")
    return yaml.safe_load(RENDER.read_text(encoding="utf-8"))["services"][0]


@pytest.fixture(scope="module")
def vercel():
    if not VERCEL.parent.exists():
        pytest.skip("frontend not present")
    return json.loads(VERCEL.read_text(encoding="utf-8"))


def test_render_runs_the_api_image_free_in_singapore(service):
    assert (service["name"], service["plan"], service["region"]) == ("itera-api", "free", "singapore")
    assert service["runtime"] == "docker" and service["healthCheckPath"] == "/health"
    assert (ROOT / service["dockerfilePath"]).samefile(ROOT / "itera-backend" / "Dockerfile")
    assert (ROOT / service["dockerContext"]).samefile(ROOT / "itera-backend")


def test_render_holds_no_secret(service):
    env = {v["key"]: {k: v[k] for k in v if k != "key"} for v in service["envVars"]}
    generated, typed = {"generateValue": True}, {"sync": False}
    assert env == {
        "SECRET_KEY": generated, "JWT_SECRET_KEY": generated,
        "DATABASE_URL": typed, "GROQ_API_KEY": typed, "YOUTUBE_API_KEY": typed, "CORS_ORIGINS": typed,
        "USAGE_LIMITS": {"value": "true"}, "CLIENT_IP_HEADER": {"value": "CF-Connecting-IP"},
    }


def _headers(vercel, path):
    return {h["key"]: h["value"] for rule in vercel["headers"] if re.fullmatch(rule["source"], path)
            for h in rule["headers"]}


def _opens_the_app(vercel, path):
    return any(re.fullmatch(r["source"], path) and r["destination"] == "/index.html" for r in vercel["rewrites"])


def test_vercel_builds_the_site(vercel):
    assert (vercel["framework"], vercel["outputDirectory"]) == ("vite", "dist")


@pytest.mark.parametrize("path", ["/", "/signup", "/p/abc123/step/2", "/assetsandmore"])
def test_every_page_address_opens_the_app_uncached(vercel, path):
    assert _opens_the_app(vercel, path)
    assert _headers(vercel, path)["Cache-Control"] == "no-cache"


def test_a_missing_asset_stays_missing_and_assets_are_kept(vercel):
    assert not _opens_the_app(vercel, "/assets/gone-1a2b.js")
    assert _headers(vercel, "/assets/index-1a2b.js")["Cache-Control"] == "public, max-age=31536000, immutable"


@pytest.mark.parametrize("path", ["/", "/signup", "/assets/index-1a2b.js"])
def test_every_response_has_the_security_headers(vercel, path):
    headers = _headers(vercel, path)
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_the_readme_points_to_the_deploy_steps(service):
    assert "](DEPLOY.md)" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert (ROOT / "DEPLOY.md").is_file()
