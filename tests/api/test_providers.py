"""API tests for provider management endpoints."""

from httpx import AsyncClient


class TestProviderEndpoints:
    """Tests for /providers API endpoints."""

    async def test_list_empty(self, client: AsyncClient) -> None:
        response = await client.get("/providers/")
        assert response.status_code == 200
        assert response.json() == []

    async def test_create_and_get_provider(self, client: AsyncClient) -> None:
        create_data = {
            "name": "test-openai",
            "provider_type": "openai_compatible",
            "default_model": "gpt-4o",
            "api_key_env": "TEST_API_KEY",
            "base_url": "https://api.openai.com",
        }
        create_resp = await client.post("/providers/", json=create_data)
        assert create_resp.status_code == 201
        body = create_resp.json()
        assert body["name"] == "test-openai"
        assert body["provider_type"] == "openai_compatible"
        assert "TEST_API_KEY" in body["api_key_env"]
        provider_id = body["id"]

        get_resp = await client.get(f"/providers/{provider_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["id"] == provider_id

    async def test_get_nonexistent(self, client: AsyncClient) -> None:
        response = await client.get("/providers/nonexistent")
        assert response.status_code == 404

    async def test_update_provider(self, client: AsyncClient) -> None:
        create_data = {
            "name": "orig",
            "provider_type": "openai_compatible",
            "default_model": "gpt-4o",
            "api_key_env": "K",
        }
        create_resp = await client.post("/providers/", json=create_data)
        provider_id = create_resp.json()["id"]

        update_resp = await client.patch(f"/providers/{provider_id}", json={"name": "updated"})
        assert update_resp.status_code == 200
        assert update_resp.json()["name"] == "updated"

    async def test_disable_provider(self, client: AsyncClient) -> None:
        create_data = {
            "name": "disable-me",
            "provider_type": "openai_compatible",
            "default_model": "gpt-4o",
            "api_key_env": "K",
        }
        create_resp = await client.post("/providers/", json=create_data)
        provider_id = create_resp.json()["id"]

        disable_resp = await client.post(f"/providers/{provider_id}/disable")
        assert disable_resp.status_code == 200
        assert disable_resp.json()["enabled"] is False

    async def test_validate_provider(self, client: AsyncClient) -> None:
        create_data = {
            "name": "validate-me",
            "provider_type": "openai_compatible",
            "default_model": "gpt-4o",
            "api_key_env": "MISSING_KEY_FOR_TEST",
        }
        create_resp = await client.post("/providers/", json=create_data)
        provider_id = create_resp.json()["id"]

        validate_resp = await client.post(f"/providers/{provider_id}/validate")
        assert validate_resp.status_code == 200
        body = validate_resp.json()
        assert body["valid"] is False

    async def test_response_masks_secret(self, client: AsyncClient) -> None:
        create_data = {
            "name": "masked",
            "provider_type": "openai_compatible",
            "default_model": "gpt-4o",
            "api_key_env": "MY_SECRET",
        }
        create_resp = await client.post("/providers/", json=create_data)
        body = create_resp.json()
        assert "api_key_env" in body
        assert "api_key_set" in body

    async def test_list_after_create(self, client: AsyncClient) -> None:
        create_data = {
            "name": "list-test",
            "provider_type": "anthropic",
            "default_model": "claude-3",
            "api_key_env": "K",
        }
        await client.post("/providers/", json=create_data)
        list_resp = await client.get("/providers/")
        assert list_resp.status_code == 200
        assert len(list_resp.json()) >= 1

    async def test_provider_role_default_crud(self, client: AsyncClient) -> None:
        create_data = {
            "name": "role-default",
            "provider_type": "openai_compatible",
            "default_model": "gpt-4o",
            "api_key_env": "K",
        }
        create_resp = await client.post("/providers/", json=create_data)
        provider_id = create_resp.json()["id"]

        set_resp = await client.put(
            "/providers/defaults/planning",
            json={"role": "planning", "provider_id": provider_id},
        )
        assert set_resp.status_code == 200
        assert set_resp.json() == {"role": "planning", "provider_id": provider_id}

        get_resp = await client.get("/providers/defaults/planning")
        assert get_resp.status_code == 200
        assert get_resp.json()["provider_id"] == provider_id

        list_resp = await client.get("/providers/defaults/")
        assert list_resp.status_code == 200
        assert {"role": "planning", "provider_id": provider_id} in list_resp.json()

    async def test_provider_role_default_validates_role_match(
        self, client: AsyncClient
    ) -> None:
        create_resp = await client.post(
            "/providers/",
            json={
                "name": "role-mismatch",
                "provider_type": "openai_compatible",
                "default_model": "gpt-4o",
                "api_key_env": "K",
            },
        )
        provider_id = create_resp.json()["id"]

        response = await client.put(
            "/providers/defaults/planning",
            json={"role": "evaluation", "provider_id": provider_id},
        )

        assert response.status_code == 422
