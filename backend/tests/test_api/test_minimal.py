"""Minimal test to verify pytest-asyncio works."""
import pytest

@pytest.mark.asyncio
async def test_simple():
    assert 1 + 1 == 2

@pytest.mark.asyncio
async def test_with_client(client):
    """Test with full client fixture."""
    resp = await client.get("/api/v1/auth/login")
    assert resp.status_code in (200, 401, 405, 422)
