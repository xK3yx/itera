"""bcrypt takes seconds on a small server, so it runs in a worker thread and other requests carry on."""
import asyncio
import threading
import time

import pytest

from app.models.user import User
from app.routers import auth
from tests.conftest import register

pytestmark = pytest.mark.asyncio

EMAIL, PASSWORD = "a@example.com", "password123"


@pytest.fixture
def bcrypt_calls(monkeypatch):
    """[(what, the thread it ran on, the hash checked)] around the real bcrypt."""
    calls = []
    real_hash, real_verify = auth.pwd_context.hash, auth.pwd_context.verify

    def hashing(password):
        calls.append(("hash", threading.get_ident(), None))
        return real_hash(password)

    def verifying(plain, hashed):
        calls.append(("verify", threading.get_ident(), hashed))
        return real_verify(plain, hashed)

    monkeypatch.setattr(auth.pwd_context, "hash", hashing)
    monkeypatch.setattr(auth.pwd_context, "verify", verifying)
    return calls


async def test_no_password_work_runs_on_the_loop_that_serves_requests(client, bcrypt_calls):
    async def post(path, body, headers=None):
        res = await client.post(f"/api/v1/auth/{path}", json=body, headers=headers or {})
        assert res.status_code < 500, res.text
        return res

    made = (await post("register", {"email": EMAIL, "username": "alice", "password": PASSWORD})).json()
    await post("login", {"email": EMAIL, "password": PASSWORD})
    await post("login", {"email": "nobody@example.com", "password": PASSWORD})
    reset = (await post("reset", {"email": EMAIL, "code": made["recovery_code"], "password": "another-password"})).json()
    bearer = {"Authorization": f"Bearer {reset['access_token']}"}
    changed = (await post("password", {"current_password": "another-password", "password": PASSWORD}, bearer)).json()
    bearer = {"Authorization": f"Bearer {changed['access_token']}"}
    await post("recovery-code", {"current_password": PASSWORD}, bearer)

    assert [what for what, *_ in bcrypt_calls] == ["hash", "verify", "verify", "hash", "verify", "hash", "verify"]
    assert threading.get_ident() not in {thread for _, thread, _ in bcrypt_calls}
    assert bcrypt_calls[2][2] == auth.NO_ACCOUNT_HASH  # an unknown email costs the same check


async def test_another_request_is_answered_while_a_password_is_checked(client, monkeypatch):
    def slow(plain, hashed):
        time.sleep(1)
        return False

    monkeypatch.setattr(auth, "verify_password", slow)
    started = time.perf_counter()
    signing_in = asyncio.create_task(client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD}))
    await asyncio.sleep(0.1)
    assert (await client.get("/health")).status_code == 200
    assert time.perf_counter() - started < 0.8
    assert (await signing_in).status_code == 401


async def test_an_email_taken_while_the_password_was_hashed_is_refused_plainly(client, db_session, monkeypatch):
    loop = asyncio.get_running_loop()
    real_hash = auth.hash_password

    async def take_it():
        db_session.add(User(email=EMAIL, username="first", hashed_password="x", tech_stack=[]))
        await db_session.commit()

    def hashing_while_another_signs_up(password):
        if threading.current_thread() is not threading.main_thread():
            asyncio.run_coroutine_threadsafe(take_it(), loop).result(timeout=5)
        return real_hash(password)

    monkeypatch.setattr(auth, "hash_password", hashing_while_another_signs_up)
    res = await client.post("/api/v1/auth/register",
                            json={"email": EMAIL, "username": "second", "password": PASSWORD})
    assert (res.status_code, res.json()["detail"]) == (400, "Email already registered")
