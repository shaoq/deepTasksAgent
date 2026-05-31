"""API tests for skill, tool, and MCP configuration routes."""

import pytest
from httpx import ASGITransport, AsyncClient

from deeptasks.api.app import create_app
from deeptasks.storage.database import Database


@pytest.fixture
async def client():
    """Create a test client with an initialized in-memory database."""
    app = create_app()
    db = Database(":memory:")
    await db.initialize()
    app.state.db = db
    app.state.skill_dirs = []

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    await db.close()


class TestToolRoutes:
    """Tests for /tools API routes."""

    async def test_create_tool(self, client: AsyncClient):
        response = await client.post(
            "/tools/",
            json={
                "name": "bash",
                "tool_type": "shell",
                "command": "/bin/bash",
                "args": ["-c"],
                "capabilities": ["shell"],
                "permissions": ["shell"],
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "bash"
        assert data["tool_type"] == "shell"
        assert data["command"] == "/bin/bash"
        assert data["enabled"] is True
        assert "id" in data

    async def test_list_tools_empty(self, client: AsyncClient):
        response = await client.get("/tools/")
        assert response.status_code == 200
        assert response.json() == []

    async def test_get_tool(self, client: AsyncClient):
        create_resp = await client.post(
            "/tools/",
            json={"name": "python", "tool_type": "runtime"},
        )
        tool_id = create_resp.json()["id"]
        response = await client.get(f"/tools/{tool_id}")
        assert response.status_code == 200
        assert response.json()["name"] == "python"

    async def test_get_tool_not_found(self, client: AsyncClient):
        response = await client.get("/tools/nonexistent")
        assert response.status_code == 404

    async def test_update_tool(self, client: AsyncClient):
        create_resp = await client.post(
            "/tools/",
            json={"name": "old-name", "tool_type": "shell"},
        )
        tool_id = create_resp.json()["id"]
        response = await client.patch(
            f"/tools/{tool_id}",
            json={"name": "new-name"},
        )
        assert response.status_code == 200
        assert response.json()["name"] == "new-name"

    async def test_update_tool_not_found(self, client: AsyncClient):
        response = await client.patch(
            "/tools/nonexistent",
            json={"name": "x"},
        )
        assert response.status_code == 404

    async def test_delete_tool(self, client: AsyncClient):
        create_resp = await client.post(
            "/tools/",
            json={"name": "to-delete", "tool_type": "test"},
        )
        tool_id = create_resp.json()["id"]
        response = await client.delete(f"/tools/{tool_id}")
        assert response.status_code == 204

        get_resp = await client.get(f"/tools/{tool_id}")
        assert get_resp.status_code == 404

    async def test_delete_tool_not_found(self, client: AsyncClient):
        response = await client.delete("/tools/nonexistent")
        assert response.status_code == 404

    async def test_list_tools_after_create(self, client: AsyncClient):
        await client.post("/tools/", json={"name": "a", "tool_type": "t1"})
        await client.post("/tools/", json={"name": "b", "tool_type": "t2"})
        response = await client.get("/tools/")
        assert response.status_code == 200
        assert len(response.json()) == 2


class TestMcpServerRoutes:
    """Tests for /mcp-servers API routes."""

    async def test_create_mcp_server(self, client: AsyncClient):
        response = await client.post(
            "/mcp-servers/",
            json={
                "name": "filesystem",
                "command": "npx",
                "args": ["-y", "@anthropic/mcp-filesystem"],
                "capabilities": ["fs"],
                "permissions": ["fs_read", "fs_write"],
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "filesystem"
        assert data["command"] == "npx"
        assert data["enabled"] is True

    async def test_list_mcp_servers_empty(self, client: AsyncClient):
        response = await client.get("/mcp-servers/")
        assert response.status_code == 200
        assert response.json() == []

    async def test_get_mcp_server(self, client: AsyncClient):
        create_resp = await client.post(
            "/mcp-servers/",
            json={"name": "test", "command": "test-cmd"},
        )
        server_id = create_resp.json()["id"]
        response = await client.get(f"/mcp-servers/{server_id}")
        assert response.status_code == 200
        assert response.json()["name"] == "test"

    async def test_get_mcp_server_not_found(self, client: AsyncClient):
        response = await client.get("/mcp-servers/nonexistent")
        assert response.status_code == 404

    async def test_update_mcp_server(self, client: AsyncClient):
        create_resp = await client.post(
            "/mcp-servers/",
            json={"name": "old", "command": "old-cmd"},
        )
        server_id = create_resp.json()["id"]
        response = await client.patch(
            f"/mcp-servers/{server_id}",
            json={"name": "new", "command": "new-cmd"},
        )
        assert response.status_code == 200
        assert response.json()["name"] == "new"
        assert response.json()["command"] == "new-cmd"

    async def test_delete_mcp_server(self, client: AsyncClient):
        create_resp = await client.post(
            "/mcp-servers/",
            json={"name": "gone", "command": "gone-cmd"},
        )
        server_id = create_resp.json()["id"]
        response = await client.delete(f"/mcp-servers/{server_id}")
        assert response.status_code == 204
        get_resp = await client.get(f"/mcp-servers/{server_id}")
        assert get_resp.status_code == 404

    async def test_delete_mcp_server_not_found(self, client: AsyncClient):
        response = await client.delete("/mcp-servers/nonexistent")
        assert response.status_code == 404


class TestSkillRoutes:
    """Tests for /skills API routes."""

    async def test_list_skills_empty(self, client: AsyncClient):
        response = await client.get("/skills/")
        assert response.status_code == 200
        assert response.json() == []

    async def test_reload_empty_directories(self, client: AsyncClient):
        response = await client.post("/skills/reload")
        assert response.status_code == 200
        assert response.json() == []

    async def test_reload_discovers_skills(self, client: AsyncClient, tmp_path):
        skill_dir = tmp_path / "skills"
        skill_dir.mkdir()
        sub = skill_dir / "my-skill"
        sub.mkdir()
        (sub / "SKILL.md").write_text("# My Skill\n\nDo things.")

        client._transport.app.state.skill_dirs = [str(skill_dir)]
        response = await client.post("/skills/reload")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "my-skill"

    async def test_list_after_reload(self, client: AsyncClient, tmp_path):
        skill_dir = tmp_path / "skills"
        skill_dir.mkdir()
        sub = skill_dir / "test-skill"
        sub.mkdir()
        (sub / "SKILL.md").write_text("---\nname: Test\n---\n\nBody")

        client._transport.app.state.skill_dirs = [str(skill_dir)]
        await client.post("/skills/reload")
        list_resp = await client.get("/skills/")
        assert list_resp.status_code == 200
        data = list_resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Test"

    async def test_get_skill_by_id(self, client: AsyncClient, tmp_path):
        skill_dir = tmp_path / "skills"
        skill_dir.mkdir()
        sub = skill_dir / "inspect-skill"
        sub.mkdir()
        (sub / "SKILL.md").write_text("---\nname: InspectMe\n---\n\nInstructions")

        client._transport.app.state.skill_dirs = [str(skill_dir)]
        reload_resp = await client.post("/skills/reload")
        skill_id = reload_resp.json()[0]["id"]

        get_resp = await client.get(f"/skills/{skill_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["name"] == "InspectMe"
        assert get_resp.json()["instructions"] == "Instructions"

    async def test_get_skill_not_found(self, client: AsyncClient):
        response = await client.get("/skills/nonexistent")
        assert response.status_code == 404

    async def test_reload_with_load_errors(self, client: AsyncClient, tmp_path):
        skill_dir = tmp_path / "skills"
        skill_dir.mkdir()
        sub = skill_dir / "broken"
        sub.mkdir()
        skill_file = sub / "SKILL.md"
        skill_file.write_text("content")
        skill_file.chmod(0o000)

        client._transport.app.state.skill_dirs = [str(skill_dir)]
        response = await client.post("/skills/reload")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["load_error"] is not None

        # Restore permissions for cleanup
        skill_file.chmod(0o644)

    async def test_reload_clears_previous(self, client: AsyncClient, tmp_path):
        skill_dir = tmp_path / "skills"
        skill_dir.mkdir()
        sub = skill_dir / "a"
        sub.mkdir()
        (sub / "SKILL.md").write_text("# A")

        client._transport.app.state.skill_dirs = [str(skill_dir)]
        await client.post("/skills/reload")
        assert len((await client.get("/skills/")).json()) == 1

        # Remove the skill file and reload
        (sub / "SKILL.md").unlink()
        await client.post("/skills/reload")
        assert len((await client.get("/skills/")).json()) == 0
