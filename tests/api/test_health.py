"""API tests for health and metadata endpoints."""

from httpx import AsyncClient


class TestHealthEndpoint:
    """Tests for GET /health."""

    async def test_health_returns_ok(self, client: AsyncClient) -> None:
        response = await client.get("/health")
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "ok"
        assert body["version"] == "0.1.0"
        assert body["service"] == "deeptasks-agent"

    async def test_health_response_schema(self, client: AsyncClient) -> None:
        response = await client.get("/health")
        body = response.json()
        assert "status" in body
        assert "version" in body
        assert "service" in body
        assert isinstance(body["status"], str)
        assert isinstance(body["version"], str)
        assert isinstance(body["service"], str)
