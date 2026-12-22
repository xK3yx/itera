import pytest

from app.models.user import User
from app.routers.auth import hash_password

pytestmark = pytest.mark.asyncio


async def test_register_success(client):
    response = await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "username": "testuser",
        "password": "password123"
    })
    assert response.status_code == 201
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "test@example.com"


async def test_register_duplicate_email(client):
    await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "username": "testuser",
        "password": "password123"
    })
    response = await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "username": "testuser2",
        "password": "password123"
    })
    assert response.status_code == 400


async def test_register_duplicate_username(client):
    await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "username": "testuser",
        "password": "password123"
    })
    response = await client.post("/api/v1/auth/register", json={
        "email": "test2@example.com",
        "username": "testuser",
        "password": "password123"
    })
    assert response.status_code == 400


async def test_login_success(client):
    await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "username": "testuser",
        "password": "password123"
    })
    response = await client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "password123"
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data


async def test_login_wrong_password(client):
    await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "username": "testuser",
        "password": "password123"
    })
    response = await client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "wrongpassword"
    })
    assert response.status_code == 401


async def test_login_wrong_email(client):
    response = await client.post("/api/v1/auth/login", json={
        "email": "nobody@example.com",
        "password": "password123"
    })
    assert response.status_code == 401


async def test_get_me_without_token(client):
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 403


async def test_get_me_with_token(client):
    register = await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "username": "testuser",
        "password": "password123"
    })
    assert register.status_code == 201
    token = register.json()["access_token"]

    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "test@example.com"


async def test_get_me_with_invalid_token(client):
    response = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401


async def _register(client, password):
    return await client.post("/api/v1/auth/register", json={
        "email": "pw@example.com", "username": "pw", "password": password,
    })


@pytest.mark.parametrize("password, message", [
    ("seven77", "Use at least 8 characters for your password."),
    ("a" * 73, "Use a shorter password: the limit is 72 bytes."),
    ("é" * 37, "Use a shorter password: the limit is 72 bytes."),  # 37 characters, 74 bytes
])
async def test_register_rejects_a_password_bcrypt_or_the_rule_cannot_take(client, password, message):
    res = await _register(client, password)
    assert res.status_code == 422
    assert [e["msg"] for e in res.json()["detail"]] == [message]


@pytest.mark.parametrize("password", ["eight888", "a" * 72, "é" * 36])
async def test_register_accepts_the_limits(client, password):
    assert (await _register(client, password)).status_code == 201


async def test_an_account_made_before_the_rule_still_signs_in(client, db_session):
    db_session.add(User(email="old@example.com", username="old", hashed_password=hash_password("short"),
                        tech_stack=[]))
    await db_session.commit()
    res = await client.post("/api/v1/auth/login", json={"email": "old@example.com", "password": "short"})
    assert res.status_code == 200
