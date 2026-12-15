"""Tolerant .env reading and one-time secret generation."""
import secrets
from pathlib import Path

SECRET_KEYS = ("SECRET_KEY", "JWT_SECRET_KEY")


def read_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines. Handles a UTF-8 BOM, CRLF, comments and quotes."""
    path = Path(path)
    if not path.is_file():
        return {}
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    out: dict[str, str] = {}
    for raw in text.splitlines():  # splitlines drops \r\n and \r
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            out[key] = value
    return out


def _is_real(value: str | None) -> bool:
    return bool(value) and not value.startswith("change-me")


def ensure_local_secrets(env_local: Path, current: dict[str, str]) -> dict[str, str]:
    """Return `current` with SECRET_KEY/JWT_SECRET_KEY made real.

    A secret that is missing or still a `change-me` placeholder is taken from
    `env_local` if it holds one, otherwise generated and appended there once,
    so it stays the same across restarts. Existing values are never rewritten.
    """
    env_local = Path(env_local)
    merged = dict(current)
    stored = read_env_file(env_local)
    new_lines = []
    for key in SECRET_KEYS:
        if _is_real(merged.get(key)):
            continue  # a real value from env/.env always wins
        if _is_real(stored.get(key)):
            merged[key] = stored[key]
        else:
            merged[key] = secrets.token_urlsafe(48)[:64]
            new_lines.append(f"{key}={merged[key]}\n")
    if new_lines:
        env_local.parent.mkdir(parents=True, exist_ok=True)
        existing = env_local.read_bytes() if env_local.exists() else b""
        prefix = b"" if not existing or existing.endswith(b"\n") else b"\n"
        with env_local.open("ab") as f:
            f.write(prefix + "".join(new_lines).encode("utf-8"))
    return merged
