"""doctor tells people who set Itera up before the move to the root .env."""
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="bash not available")


def _run_doctor(tmp_path, root_env: str, legacy_env: str | None):
    (tmp_path / "scripts").mkdir()
    shutil.copy(REPO / "scripts" / "doctor.sh", tmp_path / "scripts" / "doctor.sh")
    (tmp_path / ".env").write_text(root_env, newline="")
    if legacy_env is not None:
        (tmp_path / "itera-backend").mkdir()
        (tmp_path / "itera-backend" / ".env").write_text(legacy_env, newline="")
    return subprocess.run(
        [BASH, "scripts/doctor.sh"], cwd=tmp_path, capture_output=True, text=True, timeout=60
    ).stdout


def test_reports_keys_only_the_old_env_file_has(tmp_path):
    out = _run_doctor(
        tmp_path,
        "GROQ_API_KEY=\nYOUTUBE_API_KEY=\nWEB_PORT=8080\n",
        "GROQ_API_KEY=gsk_secret_value\r\nYOUTUBE_API_KEY=yt_secret_value\r\n",
    )
    assert "itera-backend/.env" in out
    assert "GROQ_API_KEY" in out and "YOUTUBE_API_KEY" in out
    assert "gsk_secret_value" not in out and "yt_secret_value" not in out


def test_silent_when_root_env_already_has_the_value(tmp_path):
    out = _run_doctor(tmp_path, "GROQ_API_KEY=already\n", "GROQ_API_KEY=old\n")
    assert "itera-backend/.env" not in out


def test_silent_without_an_old_env_file(tmp_path):
    out = _run_doctor(tmp_path, "GROQ_API_KEY=\n", None)
    assert "itera-backend/.env" not in out
