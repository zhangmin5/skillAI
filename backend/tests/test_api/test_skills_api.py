"""API integration tests for skills endpoints."""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio

# ── Helpers ─────────────────────────────────────────────────────────

async def _register(client: AsyncClient, suffix: str = "") -> dict:
    """Register a user and return auth headers + raw response data."""
    email = f"skill-test{suffix}@example.com"
    resp = await client.post("/api/v1/auth/register", json={
        "tenant_name": f"SkillTenant{suffix}",
        "email": email,
        "password": "secret12345",
        "name": f"SkillTester{suffix}",
    })
    assert resp.status_code == 200
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _create_skill(client: AsyncClient, headers: dict, name: str = "TestSkill"):
    """Create a skill and return the response json."""
    resp = await client.post("/api/v1/skills", headers=headers, json={
        "name": name,
        "type": "api",
        "visibility": "private",
    })
    assert resp.status_code == 200
    return resp.json()


# ── Tests ────────────────────────────────────────────────────────────

async def test_create_skill(client: AsyncClient):
    """POST /skills creates a skill and returns it."""
    headers = await _register(client, "-create")
    body = await _create_skill(client, headers, "MySkill")

    assert body["success"] is True
    data = body["data"]
    assert data["name"] == "MySkill"
    assert data["type"] == "api"
    assert data["visibility"] == "private"
    assert data["status"] == "draft"
    assert "id" in data


async def test_list_skills_empty(client: AsyncClient):
    """GET /skills returns empty list for a fresh tenant."""
    headers = await _register(client, "-list-empty")
    resp = await client.get("/api/v1/skills", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["total"] == 0
    assert body["data"]["items"] == []


async def test_list_skills_after_create(client: AsyncClient):
    """GET /skills returns created skill."""
    headers = await _register(client, "-list")
    await _create_skill(client, headers, "ListedSkill")

    resp = await client.get("/api/v1/skills", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["data"]["total"] == 1
    assert body["data"]["items"][0]["name"] == "ListedSkill"


async def test_get_skill_by_id(client: AsyncClient):
    """GET /skills/{id} returns the specific skill."""
    headers = await _register(client, "-get")
    skill_data = (await _create_skill(client, headers, "GetSkill"))["data"]
    skill_id = skill_data["id"]

    resp = await client.get(f"/api/v1/skills/{skill_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["name"] == "GetSkill"
    assert resp.json()["data"]["id"] == skill_id


async def test_update_skill(client: AsyncClient):
    """PUT /skills/{id} updates fields."""
    headers = await _register(client, "-update")
    skill_data = (await _create_skill(client, headers, "OldName"))["data"]
    skill_id = skill_data["id"]

    resp = await client.put(f"/api/v1/skills/{skill_id}", headers=headers, json={
        "name": "NewName",
        "description": "updated desc",
    })
    assert resp.status_code == 200
    assert resp.json()["data"]["name"] == "NewName"
    assert resp.json()["data"]["description"] == "updated desc"


async def test_delete_skill(client: AsyncClient):
    """DELETE /skills/{id} removes the skill."""
    headers = await _register(client, "-delete")
    skill_data = (await _create_skill(client, headers, "DeleteMe"))["data"]
    skill_id = skill_data["id"]

    resp = await client.delete(f"/api/v1/skills/{skill_id}", headers=headers)
    assert resp.status_code == 200

    # Verify gone
    resp2 = await client.get(f"/api/v1/skills/{skill_id}", headers=headers)
    assert resp2.status_code == 404


async def test_get_nonexistent_skill(client: AsyncClient):
    """GET /skills/{fake-uuid} returns 404."""
    headers = await _register(client, "-404")
    resp = await client.get(
        "/api/v1/skills/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    assert resp.status_code == 404


async def test_skills_require_auth(client: AsyncClient):
    """All skill endpoints return 401 without token."""
    resp_list = await client.get("/api/v1/skills")
    assert resp_list.status_code == 401

    resp_create = await client.post("/api/v1/skills", json={
        "name": "x", "type": "api",
    })
    assert resp_create.status_code == 401

    fake_id = "00000000-0000-0000-0000-000000000000"
    assert (await client.get(f"/api/v1/skills/{fake_id}")).status_code == 401
    assert (await client.put(f"/api/v1/skills/{fake_id}", json={"name": "x"})).status_code == 401
    assert (await client.delete(f"/api/v1/skills/{fake_id}")).status_code == 401
