import time

import pytest

from app import bootstrap

URL = "postgresql+asyncpg://u:secretpw@db:5432/x"


@pytest.mark.asyncio
async def test_wait_for_db_succeeds_after_retries(monkeypatch):
    calls = {"n": 0}

    async def flaky(url):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise OSError("not ready")

    monkeypatch.setattr(bootstrap, "_try_connect", flaky)
    start = time.monotonic()
    await bootstrap.wait_for_db(URL, timeout_s=10, interval_s=0.05)
    assert calls["n"] == 3
    assert time.monotonic() - start < 3 * 0.05 + 0.5


@pytest.mark.asyncio
async def test_wait_for_db_times_out_without_password(monkeypatch):
    async def always_fail(url):
        raise OSError("refused")

    monkeypatch.setattr(bootstrap, "_try_connect", always_fail)
    with pytest.raises(SystemExit) as exc:
        await bootstrap.wait_for_db(URL, timeout_s=0.2, interval_s=0.05)
    msg = str(exc.value)
    assert "secretpw" not in msg
    assert "db:5432" in msg


def test_main_order(monkeypatch):
    order = []
    monkeypatch.setattr(bootstrap, "_wait", lambda: order.append("wait"))
    monkeypatch.setattr(bootstrap, "run_migrations", lambda: order.append("migrate"))
    monkeypatch.setattr(bootstrap, "_sync", lambda: order.append("sync"))
    monkeypatch.setattr(bootstrap, "_serve", lambda: order.append("serve"))
    bootstrap.main()
    assert order == ["wait", "migrate", "sync", "serve"]
