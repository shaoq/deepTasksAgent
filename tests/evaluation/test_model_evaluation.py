"""Tests for model-backed evaluation with mocked model provider."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from deeptasks.core.evaluation_service import EvaluationService
from deeptasks.core.model_evaluation_service import ModelEvaluationService
from deeptasks.integrations.providers import ChatResponse
from deeptasks.storage.database import Database
from deeptasks.storage.evaluation_store import ensure_evaluation_table
from tests.evaluation.conftest import seed_completed_run


@pytest.fixture
async def db() -> Database:
    """Create an in-memory database with evaluation table."""
    database = Database(":memory:")
    await database.initialize()
    await ensure_evaluation_table(database)
    yield database
    await database.close()


@pytest.fixture
def evaluation_service(db: Database) -> EvaluationService:
    """Create an EvaluationService backed by the test database."""
    return EvaluationService(db)


def _make_mock_factory(mock_model: AsyncMock) -> MagicMock:
    """Create a mock factory that returns the given model via async methods."""
    factory = MagicMock()
    factory.get_default_model = AsyncMock(return_value=mock_model)
    factory.get_model = AsyncMock(return_value=mock_model)
    return factory


class TestModelEvaluationSuccess:
    """Tests for successful model-backed evaluation."""

    async def test_model_feedback_attached(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)

        mock_model = AsyncMock()
        mock_model.chat.return_value = ChatResponse(
            content="The task appears fully complete with high confidence.",
            model="test-model",
        )
        factory = _make_mock_factory(mock_model)

        svc = ModelEvaluationService(evaluation_service, factory)
        result = await svc.evaluate_with_model("run-1")

        assert result.evaluation_type == "model_backed"
        assert result.model_feedback is not None
        assert "complete" in result.model_feedback.lower()

    async def test_deterministic_scores_preserved(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)

        mock_model = AsyncMock()
        mock_model.chat.return_value = ChatResponse(
            content="Looks good.",
            model="test-model",
        )
        factory = _make_mock_factory(mock_model)

        det_result = await evaluation_service.evaluate("run-1")

        svc = ModelEvaluationService(evaluation_service, factory)
        model_result = await svc.evaluate_with_model("run-1")

        assert model_result.scores.completion == det_result.scores.completion
        assert model_result.scores.quality == det_result.scores.quality

    async def test_recommendation_preserved(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)

        mock_model = AsyncMock()
        mock_model.chat.return_value = ChatResponse(
            content="I disagree but the evidence is clear.",
            model="test-model",
        )
        factory = _make_mock_factory(mock_model)

        det_result = await evaluation_service.evaluate("run-1")
        svc = ModelEvaluationService(evaluation_service, factory)
        model_result = await svc.evaluate_with_model("run-1")

        assert model_result.recommendation == det_result.recommendation

    async def test_model_chat_called_with_correct_params(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)

        mock_model = AsyncMock()
        mock_model.chat.return_value = ChatResponse(
            content="OK",
            model="test-model",
        )
        factory = _make_mock_factory(mock_model)

        svc = ModelEvaluationService(evaluation_service, factory)
        await svc.evaluate_with_model("run-1")

        mock_model.chat.assert_called_once()
        call_args = mock_model.chat.call_args
        messages = call_args[0][0]
        assert any(m["role"] == "system" for m in messages)
        assert any(m["role"] == "user" for m in messages)


class TestModelEvaluationFailure:
    """Tests for graceful handling of model evaluation failures."""

    async def test_falls_back_to_deterministic_on_model_error(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)

        mock_model = AsyncMock()
        mock_model.chat.side_effect = RuntimeError("API unavailable")
        factory = _make_mock_factory(mock_model)

        svc = ModelEvaluationService(evaluation_service, factory)
        result = await svc.evaluate_with_model("run-1")

        assert result.evaluation_type == "deterministic"
        assert result.model_feedback is None

    async def test_falls_back_when_no_provider(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)

        factory = MagicMock()
        factory.get_default_model = AsyncMock(side_effect=RuntimeError("No provider"))

        svc = ModelEvaluationService(evaluation_service, factory)
        result = await svc.evaluate_with_model("run-1")

        assert result.evaluation_type == "deterministic"
        assert result.model_feedback is None


class TestModelEvaluationWithProviderId:
    """Tests for model evaluation with a specific provider."""

    async def test_uses_specific_provider(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)

        mock_model = AsyncMock()
        mock_model.chat.return_value = ChatResponse(
            content="Provider-specific review",
            model="custom-model",
        )
        factory = _make_mock_factory(mock_model)

        svc = ModelEvaluationService(evaluation_service, factory)
        result = await svc.evaluate_with_model("run-1", provider_id="provider-123")

        factory.get_model.assert_called_once_with("provider-123")
        assert result.model_feedback == "Provider-specific review"
