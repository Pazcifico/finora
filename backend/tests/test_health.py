from uuid import UUID

import pytest
from httpx2 import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.anyio
async def test_health_endpoint() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert UUID(hex=response.headers["X-Request-ID"]).version == 4
    assert response.json() == {
        "status": "healthy",
        "service": "finora-api",
        "version": "0.1.0",
    }
