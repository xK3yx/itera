"""Forgotten passwords: the recovery code, resetting with it, and what a new password ends."""
import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt
from sqlalchemy import select

from app.config import get_settings
from app.models.user import User
from app.routers import auth

pytestmark = pytest.mark.asyncio

EMAIL, PASSWORD, NEW_PASSWORD = "a@example.com", "password123", "another-password"
CODE_SHAPE = re.compile(r"[2-9A-HJKMNP-TV-Z]{5}(-[2-9A-HJKMNP-TV-Z]{5}){3}")
NO_MATCH = "That email and recovery code don't match."


@pytest.fixture(autouse=True)
def quick_passwords(monkeypatch):
    """bcrypt takes a quarter of a second a time."""
    monkeypatch.setattr(auth, "hash_password", lambda password: f"hashed:{password}")
    monkeypatch.setattr(auth, "verify_password", lambda plain, hashed: hashed == f"hashed:{plain}")


async def sign_up(client, email=EMAIL, username="alice"):
    res = await client.post("/api/v1/auth/register",
                            json={"email": email, "username": username, "password": PASSWORD})
    assert res.status_code == 201, res.text
    return res


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def me(client, token):
    return await client.get("/api/v1/auth/me", headers=bearer(token))


async def sign_in(client, password=PASSWORD, email=EMAIL):
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password})


async def reset(client, code, password=NEW_PASSWORD, email=EMAIL):
    return await client.post("/api/v1/auth/reset", json={"email": email, "code": code, "password": password})


async def change(client, token, current=PASSWORD, password=NEW_PASSWORD):
    return await client.post("/api/v1/auth/password", headers=bearer(token),
                             json={"current_password": current, "password": password})


async def new_code(client, token, current=PASSWORD):
    return await client.post("/api/v1/auth/recovery-code", headers=bearer(token),
                             json={"current_password": current})


async def account(db_session, email=EMAIL):
    return await db_session.scalar(select(User).where(User.email == email).execution_options(populate_existing=True))


async def without_a_code(client, db_session):
    token = (await sign_up(client)).json()["access_token"]
    user = await account(db_session)
    user.recovery_code_hash = None
    await db_session.commit()
    return token


# ---------- Sign-up ----------

async def test_sign_up_gives_a_code_once_and_keeps_only_its_hash(client, db_session):
    res = await sign_up(client)
    code = res.json()["recovery_code"]
    assert CODE_SHAPE.fullmatch(code)
    assert res.headers["Cache-Control"] == "no-store"
    stored = (await account(db_session)).recovery_code_hash
    assert stored == hashlib.sha256(code.replace("-", "").encode()).hexdigest()
    # Never again: not signing in, not asking who I am.
    signed = (await sign_in(client)).json()
    assert "recovery_code" not in signed
    mine = (await me(client, res.json()["access_token"])).json()
    assert mine["has_recovery_code"] is True
    assert code not in str(mine) and stored not in str(mine)


async def test_every_account_gets_its_own_code(client):
    first = (await sign_up(client)).json()["recovery_code"]
    second = (await sign_up(client, "b@example.com", "bob")).json()["recovery_code"]
    assert first != second


# ---------- Reset ----------

async def test_the_code_sets_a_new_password_signs_in_and_is_replaced(client):
    code = (await sign_up(client)).json()["recovery_code"]
    res = await reset(client, code)
    assert res.status_code == 200, res.text
    assert res.headers["Cache-Control"] == "no-store"
    body = res.json()
    assert CODE_SHAPE.fullmatch(body["recovery_code"]) and body["recovery_code"] != code
    assert body["user"]["email"] == EMAIL
    assert (await me(client, body["access_token"])).status_code == 200
    assert (await sign_in(client)).status_code == 401
    assert (await sign_in(client, NEW_PASSWORD)).status_code == 200
    assert (await reset(client, code)).status_code == 401
    assert (await reset(client, body["recovery_code"])).status_code == 200


@pytest.mark.parametrize("typed", [
    str.lower,
    lambda code: code.replace("-", ""),
    lambda code: code.replace("-", " "),
    lambda code: f"  {code.lower().replace('-', ' - ')}  ",
    lambda code: code.replace("-", "–"),  # a phone's keyboard may make a dash of a hyphen
])
async def test_the_code_is_read_back_however_it_is_typed(client, typed):
    code = (await sign_up(client)).json()["recovery_code"]
    assert (await reset(client, typed(code))).status_code == 200


async def test_an_unknown_email_a_wrong_code_and_no_code_are_answered_alike(client, db_session, monkeypatch):
    code = (await sign_up(client)).json()["recovery_code"]
    await sign_up(client, "b@example.com", "bob")
    bob = await account(db_session, "b@example.com")
    bob.recovery_code_hash = None
    await db_session.commit()
    compared = []
    real = auth.same_code
    monkeypatch.setattr(auth, "same_code", lambda *args: compared.append(args) or real(*args))
    answers = [await reset(client, code, email="nobody@example.com"),
               await reset(client, "22222-22222-22222-22222"),
               await reset(client, code, email="b@example.com")]
    assert [(r.status_code, r.json()) for r in answers] == [(401, {"detail": NO_MATCH})] * 3
    assert len(compared) == 3  # the same work each time, so the time taken says nothing


async def test_wrong_codes_count_towards_the_sign_in_limit(client):
    code = (await sign_up(client)).json()["recovery_code"]
    tries = [(await reset(client, "22222-22222-22222-22222")).status_code for _ in range(11)]
    assert tries == [401] * 10 + [429]
    assert (await reset(client, code)).status_code == 429  # even the right one
    assert (await sign_in(client)).status_code == 429      # the one limit, shared with sign-in


@pytest.mark.parametrize("password, message", [
    ("seven77", "Use at least 8 characters for your password."),
    ("é" * 37, "Use a shorter password: the limit is 72 bytes."),
])
async def test_a_new_password_follows_the_sign_up_rule(client, password, message):
    signed = (await sign_up(client)).json()
    for res in (await reset(client, signed["recovery_code"], password),
                await change(client, signed["access_token"], password=password)):
        assert res.status_code == 422
        assert [e["msg"] for e in res.json()["detail"]] == [message]
    assert (await sign_in(client)).status_code == 200  # nothing changed


@pytest.mark.parametrize("path, body", [
    ("reset", {"code": "SECRET-CODE", "password": "seven77"}),           # no email
    ("reset", {"email": "not-an-email", "code": "SECRET-CODE", "password": NEW_PASSWORD}),
    ("reset", {"email": EMAIL, "code": ["SECRET-CODE"], "password": NEW_PASSWORD}),
    ("reset", {"email": EMAIL, "code": "SECRET-CODE" * 100, "password": NEW_PASSWORD}),
    ("register", {"username": "u", "password": "SECRET-CODE"}),
    ("login", {"password": "SECRET-CODE"}),
])
async def test_an_error_never_repeats_what_was_sent(client, path, body):
    res = await client.post(f"/api/v1/auth/{path}", json=body)
    assert res.status_code == 422
    assert "SECRET-CODE" not in res.text and "seven77" not in res.text


async def test_the_code_is_never_logged(client, caplog):
    caplog.set_level(logging.DEBUG)
    code = (await sign_up(client)).json()["recovery_code"]
    second = (await reset(client, code)).json()["recovery_code"]
    for value in (code, second):
        assert value not in caplog.text and value.replace("-", "") not in caplog.text


# ---------- Signed in ----------

async def test_changing_the_password_ends_the_other_sign_ins(client):
    signed = (await sign_up(client)).json()
    other = (await sign_in(client)).json()["access_token"]
    res = await change(client, signed["access_token"])
    assert res.status_code == 200, res.text
    assert (await me(client, res.json()["access_token"])).status_code == 200  # this one carries on
    assert (await me(client, other)).status_code == 401
    assert (await me(client, signed["access_token"])).status_code == 401
    assert (await sign_in(client)).status_code == 401
    assert (await sign_in(client, NEW_PASSWORD)).status_code == 200
    assert (await reset(client, signed["recovery_code"])).status_code == 200  # the code is kept


async def test_resetting_ends_every_earlier_sign_in(client):
    signed = (await sign_up(client)).json()
    await reset(client, signed["recovery_code"])
    assert (await me(client, signed["access_token"])).status_code == 401
    # Also where a sign-in is optional.
    res = await client.post("/api/pathways/claim", json={"ids": []}, headers=bearer(signed["access_token"]))
    assert res.status_code == 401


async def test_a_sign_in_made_before_this_change_keeps_working_until_then(client, db_session):
    signed = (await sign_up(client)).json()
    expire = datetime.now(timezone.utc) + timedelta(days=1)
    old = jwt.encode({"sub": str((await account(db_session)).id), "exp": expire},
                     get_settings().jwt_secret_key, algorithm=get_settings().jwt_algorithm)
    assert (await me(client, old)).status_code == 200
    await change(client, signed["access_token"])
    assert (await me(client, old)).status_code == 401


async def test_a_new_code_replaces_the_old_one_and_ends_no_sign_in(client):
    signed = (await sign_up(client)).json()
    res = await new_code(client, signed["access_token"])
    assert res.status_code == 200, res.text
    assert res.headers["Cache-Control"] == "no-store"
    code = res.json()["recovery_code"]
    assert CODE_SHAPE.fullmatch(code) and code != signed["recovery_code"]
    assert (await me(client, signed["access_token"])).status_code == 200
    assert (await reset(client, signed["recovery_code"])).status_code == 401
    assert (await reset(client, code)).status_code == 200


async def test_an_account_without_a_code_can_make_one(client, db_session):
    token = await without_a_code(client, db_session)
    assert (await me(client, token)).json()["has_recovery_code"] is False
    code = (await new_code(client, token)).json()["recovery_code"]
    assert (await me(client, token)).json()["has_recovery_code"] is True
    assert (await reset(client, code)).status_code == 200


@pytest.mark.parametrize("attempt", [change, new_code])
async def test_wrong_current_passwords_count_towards_the_sign_in_limit(client, attempt):
    token = (await sign_up(client)).json()["access_token"]
    res = [await attempt(client, token, current="wrong-password") for _ in range(11)]
    assert [r.status_code for r in res] == [403] * 10 + [429]
    assert res[0].json()["detail"] == "That isn't your current password."
    assert (await attempt(client, token)).status_code == 429
    assert (await sign_in(client)).status_code == 429


@pytest.mark.parametrize("attempt", [change, new_code])
async def test_the_right_current_password_is_not_counted(client, attempt):
    token = (await sign_up(client)).json()["access_token"]
    current = PASSWORD
    for _ in range(12):
        res = await attempt(client, token, current=current)
        assert res.status_code == 200, res.text
        if attempt is change:
            token, current = res.json()["access_token"], NEW_PASSWORD


@pytest.mark.parametrize("path, body", [
    ("password", {"current_password": PASSWORD, "password": NEW_PASSWORD}),
    ("recovery-code", {"current_password": PASSWORD}),
])
async def test_a_sign_in_is_needed(client, path, body):
    assert (await client.post(f"/api/v1/auth/{path}", json=body)).status_code in (401, 403)
