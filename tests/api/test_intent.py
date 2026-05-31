"""API tests for intent analysis and plan workflows with mocked model output.

Covers Task 4.3: End-to-end API tests for intent analysis, plan creation,
plan retrieval, and plan approval endpoints using mocked model responses.
"""

import json
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from deeptasks.api.app import create_app
from deeptasks.integrations.providers import ChatResponse
from deeptasks.storage.database import Database


@pytest.fixture
async def client():
    """Create a test client with an in-memory database."""
    app = create_app()
    db = Database(":memory:")
    await db.initialize()
    app.state.db = db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    await db.close()


def _mock_chat_response(content: str) -> ChatResponse:
    """Create a mock ChatResponse with given content."""
    return ChatResponse(content=content, model="test-model")


MOCK_INTENT_RESPONSE = json.dumps(
    {
        "category": "taskable",
        "goal": "Create a new Python project with tests",
        "confidence": 0.85,
        "constraints": ["Must use pytest"],
        "expected_outputs": ["Project directory", "Test suite"],
        "missing_information": [],
        "risk_indicators": [],
        "risk_level": "none",
        "risk_details": [],
        "clarification_questions": [],
    }
)

MOCK_INTENT_LOW_CONFIDENCE = json.dumps(
    {
        "category": "ambiguous",
        "goal": "",
        "confidence": 0.3,
        "constraints": [],
        "expected_outputs": [],
        "missing_information": ["What kind of project?"],
        "risk_indicators": ["unclear_scope"],
        "risk_level": "none",
        "risk_details": [],
        "clarification_questions": ["What kind of project do you want to create?"],
    }
)

MOCK_INTENT_UNSAFE = json.dumps(
    {
        "category": "unsafe",
        "goal": "Delete all files in the system",
        "confidence": 0.9,
        "constraints": [],
        "expected_outputs": [],
        "missing_information": [],
        "risk_indicators": ["shell_execution", "destructive_operation"],
        "risk_level": "critical",
        "risk_details": ["Implies destructive filesystem operations"],
        "clarification_questions": [],
    }
)

MOCK_PLAN_RESPONSE = json.dumps(
    {
        "title": "Create Python Project",
        "description": "Set up a new Python project with standard structure",
        "task_nodes": [
            {
                "id": "task_1",
                "title": "Initialize project directory",
                "description": "Create project root and basic directories",
                "task_type": "implementation",
                "dependencies": [],
                "expected_outputs": ["Project directory structure"],
                "acceptance_criteria": [
                    {"description": "Directory exists", "validation_method": "automated"},
                ],
            },
            {
                "id": "task_2",
                "title": "Set up test suite",
                "description": "Configure pytest and create initial test files",
                "task_type": "testing",
                "dependencies": ["task_1"],
                "expected_outputs": ["pytest.ini", "tests/ directory"],
                "acceptance_criteria": [
                    {"description": "Tests run successfully", "validation_method": "automated"},
                ],
            },
        ],
        "dependencies": [
            {"from_task_id": "task_1", "to_task_id": "task_2"},
        ],
        "assumptions": ["Python 3.11+ is available"],
        "risk_level": "none",
    }
)


class TestIntentAnalysisAPI:
    """Tests for the /intent/analyze endpoint."""

    @patch("deeptasks.core.intent_service.ModelProviderFactory.get_default_model")
    async def test_analyze_taskable_input(
        self, mock_get_model: AsyncMock, client: AsyncClient
    ) -> None:
        mock_model = AsyncMock()
        mock_model.chat.return_value = _mock_chat_response(MOCK_INTENT_RESPONSE)
        mock_get_model.return_value = mock_model

        response = await client.post(
            "/intent/analyze",
            json={"user_input": "create a new Python project with tests"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["category"] == "taskable"
        assert data["confidence"] == 0.85
        assert data["goal"] == "Create a new Python project with tests"
        assert data["recommendation"] in ("execution_ready", "create_plan")

    @patch("deeptasks.core.intent_service.ModelProviderFactory.get_default_model")
    async def test_analyze_low_confidence_returns_clarify(
        self, mock_get_model: AsyncMock, client: AsyncClient
    ) -> None:
        mock_model = AsyncMock()
        mock_model.chat.return_value = _mock_chat_response(MOCK_INTENT_LOW_CONFIDENCE)
        mock_get_model.return_value = mock_model

        response = await client.post(
            "/intent/analyze",
            json={"user_input": "do something"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["category"] == "ambiguous"
        assert data["confidence"] == 0.3
        assert data["recommendation"] == "clarify"
        assert len(data["clarification_questions"]) > 0

    @patch("deeptasks.core.intent_service.ModelProviderFactory.get_default_model")
    async def test_analyze_unsafe_input(
        self, mock_get_model: AsyncMock, client: AsyncClient
    ) -> None:
        mock_model = AsyncMock()
        mock_model.chat.return_value = _mock_chat_response(MOCK_INTENT_UNSAFE)
        mock_get_model.return_value = mock_model

        response = await client.post(
            "/intent/analyze",
            json={"user_input": "rm -rf /"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["category"] == "unsafe"
        assert data["risk"]["level"] == "critical"

    async def test_analyze_empty_input_returns_422(self, client: AsyncClient) -> None:
        response = await client.post(
            "/intent/analyze",
            json={"user_input": ""},
        )
        assert response.status_code == 422

    @patch("deeptasks.core.intent_service.ModelProviderFactory.get_default_model")
    async def test_analyze_no_provider_returns_503(
        self, mock_get_model: AsyncMock, client: AsyncClient
    ) -> None:
        mock_get_model.side_effect = RuntimeError("No enabled providers")
        response = await client.post(
            "/intent/analyze",
            json={"user_input": "test input"},
        )
        assert response.status_code == 503


class TestThresholdsAPI:
    """Tests for the /intent/thresholds endpoints."""

    async def test_get_default_thresholds(self, client: AsyncClient) -> None:
        response = await client.get("/intent/thresholds")
        assert response.status_code == 200
        data = response.json()
        assert data["clarification"] == 0.4
        assert data["execution_ready"] == 0.85

    async def test_set_custom_thresholds(self, client: AsyncClient) -> None:
        custom = {
            "clarification": 0.3,
            "draft_plan": 0.5,
            "formal_plan": 0.7,
            "execution_ready": 0.9,
        }
        response = await client.put("/intent/thresholds", json=custom)
        assert response.status_code == 200
        data = response.json()
        assert data["clarification"] == 0.3
        assert data["execution_ready"] == 0.9


class TestPlanCreationAPI:
    """Tests for the /plans/ endpoint."""

    @patch("deeptasks.core.planning_service.ModelProviderFactory.get_default_model")
    async def test_create_plan(self, mock_get_model: AsyncMock, client: AsyncClient) -> None:
        mock_model = AsyncMock()
        mock_model.chat.return_value = _mock_chat_response(MOCK_PLAN_RESPONSE)
        mock_get_model.return_value = mock_model

        response = await client.post(
            "/plans/",
            json={"user_input": "create a new Python project with tests"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Create Python Project"
        assert len(data["task_nodes"]) == 2
        assert data["status"] == "draft"
        assert data["approved"] is False
        assert data["task_nodes"][1]["dependencies"] == ["task_1"]
        assert data["task_nodes"][0]["task_type"] == "implementation"
        assert data["task_nodes"][0]["expected_outputs"] == ["Project directory structure"]
        assert data["task_nodes"][0]["acceptance_criteria"][0]["description"] == "Directory exists"
        assert data["dependencies"] == [{"from_task_id": "task_1", "to_task_id": "task_2"}]

    @patch("deeptasks.core.planning_service.ModelProviderFactory.get_default_model")
    async def test_create_plan_with_intent_analysis(
        self, mock_get_model: AsyncMock, client: AsyncClient
    ) -> None:
        mock_model = AsyncMock()
        mock_model.chat.return_value = _mock_chat_response(MOCK_PLAN_RESPONSE)
        mock_get_model.return_value = mock_model

        response = await client.post(
            "/plans/",
            json={
                "user_input": "create a Python project",
                "intent_analysis": {"category": "taskable", "confidence": 0.9},
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Create Python Project"

    async def test_create_plan_no_provider_returns_503(self, client: AsyncClient) -> None:
        with patch(
            "deeptasks.core.planning_service.ModelProviderFactory.get_default_model",
            side_effect=RuntimeError("No enabled providers"),
        ):
            response = await client.post(
                "/plans/",
                json={"user_input": "test"},
            )
            assert response.status_code == 503


class TestPlanRetrievalAPI:
    """Tests for the /plans/{plan_id} endpoint."""

    @patch("deeptasks.core.planning_service.ModelProviderFactory.get_default_model")
    async def test_get_plan(self, mock_get_model: AsyncMock, client: AsyncClient) -> None:
        mock_model = AsyncMock()
        mock_model.chat.return_value = _mock_chat_response(MOCK_PLAN_RESPONSE)
        mock_get_model.return_value = mock_model

        create_response = await client.post(
            "/plans/",
            json={"user_input": "create a project"},
        )
        plan_id = create_response.json()["id"]

        get_response = await client.get(f"/plans/{plan_id}")
        assert get_response.status_code == 200
        data = get_response.json()
        assert data["id"] == plan_id
        assert data["title"] == "Create Python Project"
        assert data["original_input"] == "create a project"
        assert data["assumptions"] == ["Python 3.11+ is available"]
        assert data["dependencies"] == [{"from_task_id": "task_1", "to_task_id": "task_2"}]

    async def test_get_nonexistent_plan_returns_404(self, client: AsyncClient) -> None:
        response = await client.get("/plans/nonexistent")
        assert response.status_code == 404


class TestPlanApprovalAPI:
    """Tests for the /plans/{plan_id}/approve endpoint."""

    @patch("deeptasks.core.planning_service.ModelProviderFactory.get_default_model")
    async def test_approve_plan(self, mock_get_model: AsyncMock, client: AsyncClient) -> None:
        mock_model = AsyncMock()
        mock_model.chat.return_value = _mock_chat_response(MOCK_PLAN_RESPONSE)
        mock_get_model.return_value = mock_model

        create_response = await client.post(
            "/plans/",
            json={"user_input": "create a project"},
        )
        plan_id = create_response.json()["id"]

        approve_response = await client.post(
            f"/plans/{plan_id}/approve",
            json={"approved": True, "notes": "Looks good"},
        )
        assert approve_response.status_code == 200
        data = approve_response.json()
        assert data["status"] == "active"

    @patch("deeptasks.core.planning_service.ModelProviderFactory.get_default_model")
    async def test_reject_plan(self, mock_get_model: AsyncMock, client: AsyncClient) -> None:
        mock_model = AsyncMock()
        mock_model.chat.return_value = _mock_chat_response(MOCK_PLAN_RESPONSE)
        mock_get_model.return_value = mock_model

        create_response = await client.post(
            "/plans/",
            json={"user_input": "create a project"},
        )
        plan_id = create_response.json()["id"]

        reject_response = await client.post(
            f"/plans/{plan_id}/approve",
            json={"approved": False, "notes": "Too risky"},
        )
        assert reject_response.status_code == 200
        data = reject_response.json()
        assert data["status"] == "cancelled"

    async def test_approve_nonexistent_plan_returns_404(self, client: AsyncClient) -> None:
        response = await client.post(
            "/plans/nonexistent/approve",
            json={"approved": True},
        )
        assert response.status_code == 404


class TestIntentPlanWorkflow:
    """Integration-style tests covering the full intent-to-plan workflow."""

    @patch("deeptasks.core.intent_service.ModelProviderFactory.get_default_model")
    @patch("deeptasks.core.planning_service.ModelProviderFactory.get_default_model")
    async def test_full_workflow_high_confidence(
        self,
        mock_plan_model: AsyncMock,
        mock_intent_model: AsyncMock,
        client: AsyncClient,
    ) -> None:
        """Test: analyze intent -> create plan -> approve plan."""
        intent_mock = AsyncMock()
        intent_mock.chat.return_value = _mock_chat_response(MOCK_INTENT_RESPONSE)
        mock_intent_model.return_value = intent_mock

        plan_mock = AsyncMock()
        plan_mock.chat.return_value = _mock_chat_response(MOCK_PLAN_RESPONSE)
        mock_plan_model.return_value = plan_mock

        # Step 1: Analyze intent
        intent_resp = await client.post(
            "/intent/analyze",
            json={"user_input": "create a new Python project with tests"},
        )
        assert intent_resp.status_code == 200
        intent_data = intent_resp.json()
        assert intent_data["category"] == "taskable"

        # Step 2: Create plan
        plan_resp = await client.post(
            "/plans/",
            json={
                "user_input": "create a new Python project with tests",
                "intent_analysis": intent_data,
            },
        )
        assert plan_resp.status_code == 201
        plan_data = plan_resp.json()
        plan_id = plan_data["id"]

        # Step 3: Retrieve plan
        get_resp = await client.get(f"/plans/{plan_id}")
        assert get_resp.status_code == 200

        # Step 4: Approve plan
        approve_resp = await client.post(
            f"/plans/{plan_id}/approve",
            json={"approved": True},
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["status"] == "active"

    @patch("deeptasks.core.intent_service.ModelProviderFactory.get_default_model")
    async def test_low_confidence_does_not_auto_plan(
        self,
        mock_intent_model: AsyncMock,
        client: AsyncClient,
    ) -> None:
        """Test that low-confidence input returns clarification, not a plan."""
        intent_mock = AsyncMock()
        intent_mock.chat.return_value = _mock_chat_response(MOCK_INTENT_LOW_CONFIDENCE)
        mock_intent_model.return_value = intent_mock

        intent_resp = await client.post(
            "/intent/analyze",
            json={"user_input": "do something vague"},
        )
        assert intent_resp.status_code == 200
        data = intent_resp.json()
        assert data["recommendation"] == "clarify"
        assert data["category"] == "ambiguous"
        assert len(data["clarification_questions"]) > 0
