"""Sign-in protection, on whether or not USAGE_LIMITS is, and the daily limit on new accounts."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app import jobs, sign_in_limit
from app.config import get_settings
from app.models.usage import SignInAttempt
from app.routers import auth
from tests.conftest import register

pytestmark = pytest.mark.asyncio

PASSWORD = "password123"


@pytest.fixture(autouse=True)
def quick_passwords(monkeypatch):
    """bcrypt takes a quarter of a second a time. Records what was checked."""
    checked = []

    def verify(plain, hashed):
        checked.append(hashed)
        return plain == PASSWORD

    monkeypatch.setattr(auth, "verify_password", verify)
    return checked


@pytest.fixture
def clock(monkeypatch):
    moment = [datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)]
    monkeypatch.setattr(sign_in_limit, "now", lambda: moment[0])

    def forward(**delta):
        moment[0] += timedelta(**delta)

    return forward


async def sign_in(client, email="a@example.com", password="wrong-password", address=None):
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password},
                             headers={"X-Forwarded-For": address} if address else {})


async def fail(client, times, email="a@example.com", **kwargs):
    return [(await sign_in(client, email, **kwargs)).status_code for _ in range(times)]


async def test_ten_failures_lock_that_email_for_the_window(client, clock):
    await register(client, "a@example.com", "alice")
    assert await fail(client, 10) == [401] * 10
    res = await sign_in(client, password=PASSWORD)  # even the right one
    assert res.status_code == 429
    assert res.json()["detail"] == "Too many failed sign-ins. Try again in 15 minutes."
    assert res.headers["Retry-After"] == "900"
    clock(minutes=14)
    assert (await sign_in(client, password=PASSWORD)).status_code == 429
    clock(seconds=30)
    assert (await sign_in(client)).json()["detail"] == "Too many failed sign-ins. Try again in 1 minute."
    clock(seconds=30)
    assert (await sign_in(client, password=PASSWORD)).status_code == 200


async def test_the_answer_is_the_same_for_an_email_with_no_account(client, clock, quick_passwords):
    await register(client, "a@example.com", "alice")

    async def answers(email):
        found = [await sign_in(client, email) for _ in range(11)]
        return [(r.status_code, r.json(), r.headers.get("Retry-After")) for r in found]

    assert await answers("a@example.com") == await answers("nobody@example.com")
    assert len(quick_passwords) == 20  # a password is checked either way, so the time taken says nothing


async def test_another_account_can_still_sign_in_from_that_address(client):
    await register(client, "b@example.com", "bob")
    await fail(client, 11)
    assert (await sign_in(client, "b@example.com", PASSWORD)).status_code == 200


async def test_the_email_is_counted_however_it_is_typed(client):
    await fail(client, 10)
    assert (await sign_in(client, "A@Example.com")).status_code == 429


async def test_signing_in_clears_the_emails_count(client):
    await register(client, "a@example.com", "alice")
    await fail(client, 9)
    assert (await sign_in(client, password=PASSWORD)).status_code == 200
    assert await fail(client, 10) == [401] * 10


async def test_fifty_failures_lock_the_address_for_an_hour(client, clock):
    await register(client, "z@example.com", "zoe")
    for n in range(5):
        assert await fail(client, 10, f"u{n}@example.com") == [401] * 10
    res = await sign_in(client, "z@example.com", PASSWORD)
    assert (res.status_code, res.headers["Retry-After"]) == (429, "3600")
    clock(hours=1)
    assert (await sign_in(client, "z@example.com", PASSWORD)).status_code == 200


async def test_sign_ins_that_work_do_not_count_against_the_address(client):
    await register(client, "a@example.com", "alice")
    for _ in range(55):
        assert (await sign_in(client, password=PASSWORD)).status_code == 200


async def test_other_addresses_are_not_locked(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "proxy_hops", 1)
    await fail(client, 11, address="203.0.113.7")
    assert (await sign_in(client, address="203.0.113.8")).status_code == 401


async def test_neither_the_email_nor_the_address_is_stored(client, db_session):
    await sign_in(client)
    keys = list(await db_session.scalars(select(SignInAttempt.key)))
    assert len(keys) == 2
    assert not [k for k in keys if "example.com" in k or "127.0.0.1" in k]


async def test_the_daily_job_deletes_old_attempts(db_session):
    now = datetime.now(timezone.utc)
    db_session.add_all([SignInAttempt(key="old", count=1, window_start=now - timedelta(days=2, minutes=1)),
                        SignInAttempt(key="new", count=1, window_start=now - timedelta(days=1))])
    await db_session.commit()
    await jobs.prune_usage(db_session, now)
    assert list(await db_session.scalars(select(SignInAttempt.key))) == ["new"]


# ---------- New accounts ----------

async def new_account(client, n, email=None):
    return await client.post("/api/v1/auth/register", json={
        "email": email or f"new{n}@example.com", "username": f"new{n}", "password": PASSWORD})


async def test_ten_new_accounts_a_day_from_one_address(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "usage_limits", True)
    assert [(await new_account(client, n)).status_code for n in range(10)] == [201] * 10
    refused = await new_account(client, 10)
    assert refused.status_code == 429
    assert refused.json()["detail"] == (
        "10 accounts have been made from your network today, the daily limit. Try again tomorrow.")
    # A taken email gets the very same answer, so it says nothing about who has an account.
    assert (await new_account(client, 11, "new0@example.com")).json() == refused.json()


async def test_a_refused_sign_up_is_not_counted(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "usage_limits", True)
    await new_account(client, 0)
    for n in range(12):
        assert (await new_account(client, n + 1, "new0@example.com")).status_code == 400
    assert [(await new_account(client, n + 1)).status_code for n in range(10)] == [201] * 9 + [429]


async def test_new_accounts_are_not_limited_at_home(client):
    assert [(await new_account(client, n)).status_code for n in range(11)] == [201] * 11
