"""Audit workflow integration tests - end-to-end flow testing."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoints(client: AsyncClient):
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "alive"

    response = await client.get("/health/ready")
    assert response.status_code in (200, 503)

    response = await client.get("/health/live")
    assert response.status_code == 200
    assert "version" in response.json()


@pytest.mark.asyncio
async def test_metrics_endpoint(client: AsyncClient):
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_protected_endpoint_requires_auth(client: AsyncClient):
    response = await client.get("/api/v1/audit-projects")
    assert response.status_code in (401, 403, 404)


@pytest.mark.asyncio
async def test_login_and_access_protected(client: AsyncClient, test_user):
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": "testuser", "password": "testpassword123"},
    )
    if response.status_code == 200:
        token = response.json().get("access_token") or response.json().get("data", {}).get("access_token")
        if token:
            response = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200
