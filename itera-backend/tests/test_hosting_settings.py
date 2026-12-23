"""Settings a host needs: the database string as Neon shows it, and the port it gives the API."""
from pathlib import Path

import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

from app import bootstrap
from app.config import get_settings, load_settings

BACKEND = Path(__file__).resolve().parents[1]
NEON = "postgresql://owner:pa%25ss@ep-cool-1.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"


def _load(tmp_path, monkeypatch, **env):
    for name in ("DATABASE_URL", "PORT", "CLIENT_IP_HEADER"):
        monkeypatch.delenv(name, raising=False)
    env = {"DATABASE_URL": "sqlite+aiosqlite:///:memory:", "SECRET_KEY": "a", "JWT_SECRET_KEY": "b", **env}
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return load_settings(env_file=tmp_path / ".env", state_dir=tmp_path / "state")


@pytest.mark.parametrize("scheme", ["postgresql", "postgres"])
def test_a_neon_string_is_accepted_as_pasted(tmp_path, monkeypatch, scheme):
    pasted = NEON.replace("postgresql", scheme, 1)
    url = make_url(_load(tmp_path, monkeypatch, DATABASE_URL=pasted).database_url)
    assert url.drivername == "postgresql+asyncpg"
    assert (url.username, url.password, url.database) == ("owner", "pa%ss", "neondb")
    assert url.host == "ep-cool-1.ap-southeast-1.aws.neon.tech"
    assert dict(url.query) == {"ssl": "require"}  # asyncpg knows neither sslmode nor channel_binding


@pytest.mark.parametrize("unchanged", [
    "postgresql+asyncpg://itera_user:change-me@db:5432/itera_db",   # what docker compose builds
    "postgresql+asyncpg://itera_user:a%b@db:5432/itera_db",
    "sqlite+aiosqlite:///:memory:",
])
def test_an_address_that_already_works_is_left_alone(tmp_path, monkeypatch, unchanged):
    assert _load(tmp_path, monkeypatch, DATABASE_URL=unchanged).database_url == unchanged


def test_a_pooled_host_is_refused_without_showing_the_password(tmp_path, monkeypatch):
    pooled = "postgresql://owner:topsecret@ep-cool-1-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
    with pytest.raises(SystemExit) as refused:
        _load(tmp_path, monkeypatch, DATABASE_URL=pooled)
    message = str(refused.value)
    assert "-pooler" in message and "Connection pooling" in message
    assert "topsecret" not in message and "neon.tech" not in message


def test_alembic_takes_a_password_with_a_percent_sign(tmp_path, monkeypatch, capsys):
    converted = _load(tmp_path, monkeypatch, DATABASE_URL=NEON).database_url
    monkeypatch.setattr(get_settings(), "database_url", converted)
    cfg = Config()
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "m9n0o1p2q3r4:n0o1p2q3r4s5", sql=True)  # offline: runs env.py, no database
    assert "sign_in_attempts" in capsys.readouterr().out


@pytest.mark.parametrize("env, port", [({}, 8000), ({"PORT": "10000"}, 10000), ({"PORT": ""}, 8000)])
def test_the_api_listens_on_port_when_it_is_set(tmp_path, monkeypatch, env, port):
    settings = _load(tmp_path, monkeypatch, **env)
    asked = {}
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: asked.update(kwargs))
    monkeypatch.setattr(bootstrap, "get_settings", lambda: settings)
    bootstrap._serve()
    assert asked["port"] == port
