"""API integration tests for workflows endpoints."""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio

# ── Helpers ─────────────────────────────────────────────────────────

async def _register(client: AsyncClient, suffix: str = "") -> dict:
    """Register a user and return auth headers."""
    email = f"wf-test{suffix}@example.com"
    resp = await client.post("/api/v1/auth/register", json={
        "tenant_name": f"WfTenant{suffix}",
        "email": email,
        "password": "secret12345",
        "name": f"WfTester{suffix}",
    })
    assert resp.status_code == 200
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _create_workflow(client: AsyncClient, headers: dict, name: str = "TestWorkflow"):
    """Create a workflow and return the response json."""
    resp = await client.post("/api/v1/workflows", headers=headers, json={
        "name": name,
        "description": "A test workflow",
    })
    assert resp.status_code == 200
    return resp.json()


# ── Tests ────────────────────────────────────────────────────────────

async def test_create_workflow(client: AsyncClient):
    """POST /workflows creates a workflow and returns it."""
    headers = await _register(client, "-create")
    body = await _create_workflow(client, headers, "MyWorkflow")

    assert body["success"] is True
    data = body["data"]
    assert data["name"] == "MyWorkflow"
    assert data["description"] == "A test workflow"
    assert data["status"] == "draft"
    assert data["trigger_type"] == "manual"
    assert "id" in data


async def test_list_workflows_empty(client: AsyncClient):
    """GET /workflows returns empty list for a fresh tenant."""
    headers = await _register(client, "-list-empty")
    resp = await client.get("/api/v1/workflows", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["total"] == 0
    assert body["data"]["items"] == []


async def test_list_workflows_after_create(client: AsyncClient):
    """GET /workflows returns created workflow."""
    headers = await _register(client, "-list")
    await _create_workflow(client, headers, "ListedWorkflow")

    resp = await client.get("/api/v1/workflows", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["data"]["total"] == 1
    assert body["data"]["items"][0]["name"] == "ListedWorkflow"


async def test_get_workflow_by_id(client: AsyncClient):
    """GET /workflows/{id} returns the specific workflow."""
    headers = await _register(client, "-get")
    wf_data = (await _create_workflow(client, headers, "GetWorkflow"))["data"]
    wf_id = wf_data["id"]

    resp = await client.get(f"/api/v1/workflows/{wf_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["name"] == "GetWorkflow"
    assert resp.json()["data"]["id"] == wf_id


async def test_update_workflow(client: AsyncClient):
    """PUT /workflows/{id} updates fields."""
    headers = await _register(client, "-update")
    wf_data = (await _create_workflow(client, headers, "OldName"))["data"]
    wf_id = wf_data["id"]

    resp = await client.put(f"/api/v1/workflows/{wf_id}", headers=headers, json={
        "name": "NewName",
        "description": "updated desc",
    })
    assert resp.status_code == 200
    assert resp.json()["data"]["name"] == "NewName"
    assert resp.json()["data"]["description"] == "updated desc"


async def test_delete_workflow(client: AsyncClient):
    """DELETE /workflows/{id} removes the workflow."""
    headers = await _register(client, "-delete")
    wf_data = (await _create_workflow(client, headers, "DeleteMe"))["data"]
    wf_id = wf_data["id"]

    resp = await client.delete(f"/api/v1/workflows/{wf_id}", headers=headers)
    assert resp.status_code == 200

    # Verify gone
    resp2 = await client.get(f"/api/v1/workflows/{wf_id}", headers=headers)
    assert resp2.status_code == 404


async def test_get_nonexistent_workflow(client: AsyncClient):
    """GET /workflows/{fake-uuid} returns 404."""
    headers = await _register(client, "-404")
    resp = await client.get(
        "/api/v1/workflows/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    assert resp.status_code == 404


async def test_workflows_require_auth(client: AsyncClient):
    """All workflow endpoints return 401 without token."""
    resp_list = await client.get("/api/v1/workflows")
    assert resp_list.status_code == 401

    resp_create = await client.post("/api/v1/workflows", json={
        "name": "x", "description": "d",
    })
    assert resp_create.status_code == 401

    fake_id = "00000000-0000-0000-0000-000000000000"
    assert (await client.get(f"/api/v1/workflows/{fake_id}")).status_code == 401
    assert (await client.put(f"/api/v1/workflows/{fake_id}", json={"name": "x"})).status_code == 401
    assert (await client.delete(f"/api/v1/workflows/{fake_id}")).status_code == 401
