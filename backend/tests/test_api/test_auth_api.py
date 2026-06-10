"""API integration tests for auth endpoints."""
import pytest
import pytest_asyncio
from httpx import AsyncClient


pytestmark = pytest.mark.asyncio


async def test_register_success(client: AsyncClient):
    """Register a new tenant + admin user."""
    resp = await client.post("/api/v1/auth/register", json={
        "tenant_name": "TestCorp",
        "email": "new@example.com",
        "password": "secure123",
        "name": "Alice",
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    data = body["data"]
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["user"]["email"] == "new@example.com"
    assert data["user"]["role"] == "admin"


async def test_register_duplicate_email(client: AsyncClient):
    """Duplicate email should fail."""
    payload = {
        "tenant_name": "TestCorp2",
        "email": "dup@example.com",
        "password": "secure123",
        "name": "Bob",
    }
    r1 = await client.post("/api/v1/auth/register", json=payload)
    assert r1.status_code == 200
    r2 = await client.post("/api/v1/auth/register", json=payload)
    assert r2.status_code in (400, 409)


async def test_login_success(client: AsyncClient):
    """Login with correct credentials."""
    await client.post("/api/v1/auth/register", json={
        "tenant_name": "LoginCo",
        "email": "login@example.com",
        "password": "mypass123",
        "name": "Charlie",
    })
    resp = await client.post("/api/v1/auth/login", json={
        "email": "login@example.com",
        "password": "mypass123",
    })
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body["data"]


async def test_login_wrong_password(client: AsyncClient):
    """Login with wrong password should fail."""
    await client.post("/api/v1/auth/register", json={
        "tenant_name": "LoginCo2",
        "email": "login2@example.com",
        "password": "correct123",
        "name": "Dave",
    })
    resp = await client.post("/api/v1/auth/login", json={
        "email": "login2@example.com",
        "password": "wrongpass",
    })
    assert resp.status_code == 401


async def test_refresh_token(client: AsyncClient):
    """Refresh token exchange."""
    reg = await client.post("/api/v1/auth/register", json={
        "tenant_name": "RefreshCo",
        "email": "refresh@example.com",
        "password": "pass1234",
        "name": "Eve",
    })
    refresh_token = reg.json()["data"]["refresh_token"]
    resp = await client.post("/api/v1/auth/refresh", json={
        "refresh_token": refresh_token,
    })
    assert resp.status_code == 200
    assert "access_token" in resp.json()["data"]


async def test_access_protected_without_token(client: AsyncClient):
    """Protected endpoint without token returns 401."""
    resp = await client.get("/api/v1/skills")
    assert resp.status_code == 401


async def test_access_protected_with_valid_token(client: AsyncClient):
    """Protected endpoint with valid token returns 200."""
    reg = await client.post("/api/v1/auth/register", json={
        "tenant_name": "ProtectedCo",
        "email": "protected@example.com",
        "password": "pass1234",
        "name": "Frank",
    })
    token = reg.json()["data"]["access_token"]
    resp = await client.get("/api/v1/skills", headers={
        "Authorization": f"Bearer {token}",
    })
    assert resp.status_code == 200
