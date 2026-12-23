from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"


@pytest.fixture(scope="module")
def compose():
    if not COMPOSE.exists():
        pytest.skip("docker-compose.yml not present")
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def test_db_not_published(compose):
    assert "ports" not in compose["services"]["db"]


def test_web_port_from_env(compose):
    assert compose["services"]["web"]["ports"][0] == "${WEB_PORT:-8080}:80"


def test_api_port_from_env_and_only_on_this_computer(compose):
    # Reached directly, the API would believe a forwarded address the visitor made up.
    assert compose["services"]["api"]["ports"] == ["127.0.0.1:${API_PORT:-8000}:8000"]


def test_the_api_trusts_one_proxy(compose):
    assert compose["services"]["api"]["environment"]["PROXY_HOPS"] == "${PROXY_HOPS:-1}"


def test_no_chroma_volume(compose):
    assert "chroma_data" not in (compose.get("volumes") or {})
    assert "chroma" not in COMPOSE.read_text(encoding="utf-8").lower()


def test_api_state_named_volume(compose):
    assert "api_state" in compose["volumes"]
    assert "api_state:/app/state" in compose["services"]["api"]["volumes"]


def test_old_backend_compose_removed():
    assert not (ROOT / "itera-backend" / "docker-compose.yml").exists()
