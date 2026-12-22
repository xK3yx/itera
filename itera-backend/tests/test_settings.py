import pytest

from app.env_files import ensure_local_secrets, read_env_file
from app.config import load_settings

PLACEHOLDERS = {"SECRET_KEY": "change-me-secret", "JWT_SECRET_KEY": "change-me-jwt"}


def test_bom_crlf_env_parsed(tmp_path):
    f = tmp_path / ".env"
    f.write_bytes(b"\xef\xbb\xbfSECRET_KEY=abc\r\nDEBUG=false\r\n")
    assert read_env_file(f) == {"SECRET_KEY": "abc", "DEBUG": "false"}


def test_quotes_stripped_and_comments_ignored(tmp_path):
    f = tmp_path / ".env"
    f.write_text('# note\n\nGROQ_API_KEY="gsk_1"\nX=\'y\'\n', encoding="utf-8")
    assert read_env_file(f) == {"GROQ_API_KEY": "gsk_1", "X": "y"}


def test_missing_file_is_empty(tmp_path):
    assert read_env_file(tmp_path / "nope.env") == {}


def test_placeholder_secret_replaced_once(tmp_path):
    f = tmp_path / "secrets.env"
    first = ensure_local_secrets(f, dict(PLACEHOLDERS))
    assert len(first["SECRET_KEY"]) == 64
    assert first["SECRET_KEY"] != first["JWT_SECRET_KEY"]
    second = ensure_local_secrets(f, dict(PLACEHOLDERS))
    assert second["SECRET_KEY"] == first["SECRET_KEY"]
    assert sum(1 for l in f.read_text().splitlines() if l.startswith("SECRET_KEY=")) == 1


def test_real_secret_kept(tmp_path):
    f = tmp_path / "secrets.env"
    cur = {"SECRET_KEY": "mine", "JWT_SECRET_KEY": "mine2"}
    assert ensure_local_secrets(f, cur) == cur
    assert not f.exists()


def test_missing_secret_generated(tmp_path):
    out = ensure_local_secrets(tmp_path / "s.env", {})
    assert len(out["SECRET_KEY"]) == 64 and len(out["JWT_SECRET_KEY"]) == 64


def _clean_env(monkeypatch):
    for k in ("DATABASE_URL", "SECRET_KEY", "JWT_SECRET_KEY", "GROQ_API_KEY", "YOUTUBE_API_KEY"):
        monkeypatch.delenv(k, raising=False)


def test_missing_database_url_message(tmp_path, monkeypatch):
    _clean_env(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        load_settings(env_file=tmp_path / ".env", state_dir=tmp_path / "state")
    assert "DATABASE_URL" in str(exc.value)


def test_starts_without_llm_or_youtube_keys(tmp_path, monkeypatch):
    _clean_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_bytes(b"\xef\xbb\xbfDATABASE_URL=sqlite+aiosqlite:///:memory:\r\nGROQ_API_KEY=\r\nYOUTUBE_API_KEY=\r\nSECRET_KEY=change-me\r\n")
    s = load_settings(env_file=env, state_dir=tmp_path / "state")
    assert s.llm_provider_order == ["ollama"]
    assert s.youtube_api_key == ""
    assert len(s.secret_key) == 64
    # stable across restarts
    again = load_settings(env_file=env, state_dir=tmp_path / "state")
    assert again.secret_key == s.secret_key and again.jwt_secret_key == s.jwt_secret_key


def test_env_vars_win_over_files(tmp_path, monkeypatch):
    _clean_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("DATABASE_URL=sqlite+aiosqlite:///:memory:\nSECRET_KEY=a\nJWT_SECRET_KEY=b\nADMIN_EMAILS=file@x.com\n")
    monkeypatch.setenv("ADMIN_EMAILS", "env@x.com")
    s = load_settings(env_file=env, state_dir=tmp_path / "state")
    assert s.admin_emails == "env@x.com"


def test_real_env_value_beats_stale_stored_secret(tmp_path):
    from app.env_files import ensure_local_secrets

    local = tmp_path / "secrets.env"
    local.write_text("SECRET_KEY=generated-earlier\nJWT_SECRET_KEY=generated-jwt\n")
    merged = ensure_local_secrets(local, {"SECRET_KEY": "mine-set-later", "JWT_SECRET_KEY": "change-me"})
    assert merged["SECRET_KEY"] == "mine-set-later"
    assert merged["JWT_SECRET_KEY"] == "generated-jwt"


def test_sign_in_lasts_thirty_days_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("JWT_EXPIRE_MINUTES", raising=False)
    f = tmp_path / ".env"
    f.write_text("DATABASE_URL=sqlite+aiosqlite:///:memory:\n", encoding="utf-8")
    assert load_settings(f, tmp_path).jwt_expire_minutes == 43200
