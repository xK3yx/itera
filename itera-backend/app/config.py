import os
import secrets
import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.env_files import SECRET_KEYS, ensure_local_secrets, read_env_file

# Repo root (parents[2] of app/config.py), so a root .env works outside Docker.
_REPO_ROOT = Path(__file__).resolve().parents[2]
_ENV_FILE = _REPO_ROOT / ".env"


class Settings(BaseSettings):
    # App
    app_name: str = "Itera"
    debug: bool = False
    secret_key: str
    port: int = 8000  # a host such as Render sets PORT

    # Database
    database_url: str

    # CORS: comma-separated list of allowed frontend origins
    cors_origins: str = "http://localhost:8080,http://localhost:5173"

    # Admin: comma-separated emails allowed to use /api/v3/admin/* endpoints.
    # Empty means admin endpoints are disabled for everyone.
    admin_emails: str = ""

    # Which LLM provider to try first: "groq" or "ollama". The other is the fallback.
    # Groq is skipped when GROQ_API_KEY is empty.
    llm_primary: str = "groq"

    # Ollama (local LLM)
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "qwen2.5:7b"

    # Groq (hosted LLM). Groq retires models regularly; override via GROQ_MODEL.
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    # Used when the main model has reached its daily limit.
    groq_fallback_model: str = "openai/gpt-oss-20b"
    # Groq's free tier has a low tokens-per-minute limit. The OpenAI SDK retries
    # 429s using Groq's retry-after header; this sets how many times.
    groq_max_retries: int = 8

    # Daily housekeeping (cache warming, link checks, expiry) inside the API process.
    run_jobs: bool = True

    # Sent to Wikipedia in the User-Agent, as Wikimedia asks. A URL or email; set your own if you prefer.
    wikipedia_contact: str = "https://github.com/xK3yx/itera"

    # YouTube
    youtube_api_key: str = ""

    # Daily limits per person (UTC), for hosting Itera for others. Off at home: the keys are your own.
    usage_limits: bool = False
    daily_pathways_signed_in: int = Field(default=5, ge=1)
    daily_pathways_signed_out: int = Field(default=2, ge=1)
    daily_guide_questions: int = Field(default=20, ge=1)
    daily_recall_feedback: int = Field(default=20, ge=1)

    # Trusted proxies in front of the API, for the visitor's address. 1 behind our own nginx (compose sets it).
    proxy_hops: int = Field(default=0, ge=0)
    # A header the host's edge sets to the visitor's address (Render: CF-Connecting-IP). Empty: none is believed.
    client_ip_header: str = ""

    # JWT
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 43200  # 30 days

    @property
    def llm_provider_order(self) -> list[str]:
        """Providers to try, in order. Groq is left out when no API key is set."""
        primary = self.llm_primary.strip().lower()
        order = ["ollama", "groq"] if primary == "ollama" else ["groq", "ollama"]
        if not self.groq_api_key:
            order.remove("groq")
        return order

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    model_config = {"extra": "ignore"}

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings):
        # Everything is merged by load_settings(); nothing else is read implicitly.
        return (init_settings,)


_HINTS = {
    "DATABASE_URL": "e.g. postgresql+asyncpg://user:password@db:5432/itera",
    "SECRET_KEY": "any long random string (generated automatically when left as change-me)",
    "JWT_SECRET_KEY": "any long random string (generated automatically when left as change-me)",
}


def database_url(raw: str) -> str:
    """The address as asyncpg takes it, from the one a host shows (Neon's postgresql://...?sslmode=require).

    asyncpg knows neither `sslmode` nor `channel_binding`, and its prepared statements break behind a
    transaction pooler, so a `-pooler` host is refused. Any other address is returned as it was written."""
    try:
        url = make_url(raw)
    except (ArgumentError, ValueError):
        return raw  # the database connection will say what is wrong with it
    if url.drivername not in ("postgres", "postgresql", "postgresql+asyncpg"):
        return raw
    if (url.host or "").split(".")[0].endswith("-pooler"):
        raise SystemExit(
            "Itera cannot start: DATABASE_URL points at a pooled host (-pooler). Use the direct "
            "connection string instead (in Neon, click Connect and turn Connection pooling off)."
        )
    if url.drivername == "postgresql+asyncpg" and not {"sslmode", "channel_binding"} & url.query.keys():
        return raw
    sslmode = url.query.get("sslmode")
    url = url.set(drivername="postgresql+asyncpg").difference_update_query(["sslmode", "channel_binding"])
    if sslmode:
        url = url.update_query_dict({"ssl": sslmode})
    return url.render_as_string(hide_password=False)


def load_settings(env_file: Path | None = None, state_dir: Path | None = None) -> Settings:
    """Build Settings. Precedence: environment variables > secrets.env > .env."""
    env_file = Path(env_file) if env_file else _ENV_FILE
    state_dir = Path(state_dir) if state_dir else Path(os.environ.get("ITERA_STATE_DIR") or _REPO_ROOT / ".itera-state")

    values = read_env_file(env_file)
    values.update({k: v for k, v in os.environ.items() if k.upper() in {n.upper() for n in Settings.model_fields}})
    values = {k.upper(): v for k, v in values.items()}
    # An empty value means "unset": fall back to the default (or report it missing).
    values = {k: v for k, v in values.items() if v != "" or k in ("GROQ_API_KEY", "YOUTUBE_API_KEY", "ADMIN_EMAILS")}

    try:
        values = ensure_local_secrets(state_dir / "secrets.env", values)
    except OSError as e:
        print(f"WARNING: could not save generated secrets in {state_dir} ({e}); "
              "they will change on restart.", file=sys.stderr)
        for key in SECRET_KEYS:
            if not values.get(key) or values[key].startswith("change-me"):
                values[key] = secrets.token_urlsafe(48)[:64]

    if "DATABASE_URL" in values:
        values["DATABASE_URL"] = database_url(values["DATABASE_URL"])

    fields = {n.upper(): n for n in Settings.model_fields}
    try:
        return Settings(**{fields[k]: v for k, v in values.items() if k in fields})
    except ValidationError as e:
        lines = ["Itera cannot start: fix these settings in your .env file:"]
        for err in e.errors():
            name = str(err["loc"][0]).upper() if err["loc"] else "?"
            hint = _HINTS.get(name, err["msg"])
            what = "is missing" if err["type"] == "missing" else "is invalid"
            lines.append(f"  - {name} {what}: {hint}")
        raise SystemExit("\n".join(lines)) from None


@lru_cache()
def get_settings() -> Settings:
    return load_settings()
