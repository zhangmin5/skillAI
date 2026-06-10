"""API integration tests for agents endpoints."""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio

# ── Helpers ─────────────────────────────────────────────────────────

async def _register(client: AsyncClient, suffix: str = "") -> dict:
    """Register a user and return auth headers."""
    email = f"agent-test{suffix}@example.com"
    resp = await client.post("/api/v1/auth/register", json={
        "tenant_name": f"AgentTenant{suffix}",
        "email": email,
        "password": "secret12345",
        "name": f"AgentTester{suffix}",
    })
    assert resp.status_code == 200
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _create_agent(client: AsyncClient, headers: dict, name: str = "TestAgent"):
    """Create an agent and return the response json."""
    resp = await client.post("/api/v1/agents", headers=headers, json={
        "name": name,
        "description": "A test agent",
        "system_prompt": "You are a test assistant.",
    })
    assert resp.status_code == 200
    return resp.json()


# ── Tests ────────────────────────────────────────────────────────────

async def test_create_agent(client: AsyncClient):
    """POST /agents creates an agent and returns it."""
    headers = await _register(client, "-create")
    body = await _create_agent(client, headers, "MyAgent")

    assert body["success"] is True
    data = body["data"]
    assert data["name"] == "MyAgent"
    assert data["description"] == "A test agent"
    assert data["system_prompt"] == "You are a test assistant."
    assert data["status"] == "draft"
    assert "id" in data


async def test_list_agents_empty(client: AsyncClient):
    """GET /agents returns empty list for a fresh tenant."""
    headers = await _register(client, "-list-empty")
    resp = await client.get("/api/v1/agents", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["total"] == 0
    assert body["data"]["items"] == []


async def test_list_agents_after_create(client: AsyncClient):
    """GET /agents returns created agent."""
    headers = await _register(client, "-list")
    await _create_agent(client, headers, "ListedAgent")

    resp = await client.get("/api/v1/agents", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["data"]["total"] == 1
    assert body["data"]["items"][0]["name"] == "ListedAgent"


async def test_get_agent_by_id(client: AsyncClient):
    """GET /agents/{id} returns the specific agent."""
    headers = await _register(client, "-get")
    agent_data = (await _create_agent(client, headers, "GetAgent"))["data"]
    agent_id = agent_data["id"]

    resp = await client.get(f"/api/v1/agents/{agent_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["name"] == "GetAgent"
    assert resp.json()["data"]["id"] == agent_id


async def test_update_agent(client: AsyncClient):
    """PUT /agents/{id} updates fields."""
    headers = await _register(client, "-update")
    agent_data = (await _create_agent(client, headers, "OldName"))["data"]
    agent_id = agent_data["id"]

    resp = await client.put(f"/api/v1/agents/{agent_id}", headers=headers, json={
        "name": "NewName",
        "description": "updated desc",
    })
    assert resp.status_code == 200
    assert resp.json()["data"]["name"] == "NewName"
    assert resp.json()["data"]["description"] == "updated desc"


async def test_delete_agent(client: AsyncClient):
    """DELETE /agents/{id} removes the agent."""
    headers = await _register(client, "-delete")
    agent_data = (await _create_agent(client, headers, "DeleteMe"))["data"]
    agent_id = agent_data["id"]

    resp = await client.delete(f"/api/v1/agents/{agent_id}", headers=headers)
    assert resp.status_code == 200

    # Verify gone
    resp2 = await client.get(f"/api/v1/agents/{agent_id}", headers=headers)
    assert resp2.status_code == 404


async def test_get_nonexistent_agent(client: AsyncClient):
    """GET /agents/{fake-uuid} returns 404."""
    headers = await _register(client, "-404")
    resp = await client.get(
        "/api/v1/agents/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    assert resp.status_code == 404


async def test_agents_require_auth(client: AsyncClient):
    """All agent endpoints return 401 without token."""
    resp_list = await client.get("/api/v1/agents")
    assert resp_list.status_code == 401

    resp_create = await client.post("/api/v1/agents", json={
        "name": "x", "description": "d",
    })
    assert resp_create.status_code == 401

    fake_id = "00000000-0000-0000-0000-000000000000"
    assert (await client.get(f"/api/v1/agents/{fake_id}")).status_code == 401
    assert (await client.put(f"/api/v1/agents/{fake_id}", json={"name": "x"})).status_code == 401
    assert (await client.delete(f"/api/v1/agents/{fake_id}")).status_code == 401
