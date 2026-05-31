"""Tests for confidence threshold behavior and intent analysis schemas.

Covers Task 4.1: confidence threshold behavior including boundary conditions,
recommendation determination, risk interaction, and clarification handling.
"""

import pytest

from deeptasks.core.intent_service import IntentAnalysisService
from deeptasks.schemas.intent import (
    ConfidenceThresholds,
    ExecutionRecommendation,
    IntentAnalysisResult,
    IntentCategory,
    RiskIndicator,
    RiskLevel,
    RiskMetadata,
    determine_recommendation,
)
from deeptasks.storage.database import Database


class TestConfidenceThresholds:
    """Tests for ConfidenceThresholds schema validation."""

    def test_default_values(self) -> None:
        thresholds = ConfidenceThresholds()
        assert thresholds.clarification == 0.4
        assert thresholds.draft_plan == 0.55
        assert thresholds.formal_plan == 0.7
        assert thresholds.execution_ready == 0.85

    def test_custom_values(self) -> None:
        thresholds = ConfidenceThresholds(
            clarification=0.3,
            draft_plan=0.5,
            formal_plan=0.65,
            execution_ready=0.8,
        )
        assert thresholds.clarification == 0.3
        assert thresholds.draft_plan == 0.5
        assert thresholds.formal_plan == 0.65
        assert thresholds.execution_ready == 0.8

    def test_thresholds_are_ordered(self) -> None:
        thresholds = ConfidenceThresholds()
        assert thresholds.clarification < thresholds.draft_plan
        assert thresholds.draft_plan < thresholds.formal_plan
        assert thresholds.formal_plan < thresholds.execution_ready


class TestDetermineRecommendation:
    """Tests for the determine_recommendation function at threshold boundaries."""

    @pytest.fixture()
    def thresholds(self) -> ConfidenceThresholds:
        return ConfidenceThresholds()

    def test_below_clarification_returns_clarify(self, thresholds: ConfidenceThresholds) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.2, thresholds, risk)
        assert result == ExecutionRecommendation.CLARIFY

    def test_at_clarification_boundary_returns_clarify(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.4, thresholds, risk)
        assert result == ExecutionRecommendation.CLARIFY

    def test_between_clarification_and_draft_returns_clarify(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.5, thresholds, risk)
        assert result == ExecutionRecommendation.CLARIFY

    def test_at_draft_threshold_returns_draft_plan(self, thresholds: ConfidenceThresholds) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.55, thresholds, risk)
        assert result == ExecutionRecommendation.DRAFT_PLAN

    def test_between_draft_and_formal_returns_draft_plan(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.6, thresholds, risk)
        assert result == ExecutionRecommendation.DRAFT_PLAN

    def test_at_formal_threshold_returns_create_plan(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.7, thresholds, risk)
        assert result == ExecutionRecommendation.CREATE_PLAN

    def test_between_formal_and_execution_returns_create_plan(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.8, thresholds, risk)
        assert result == ExecutionRecommendation.CREATE_PLAN

    def test_at_execution_ready_returns_execution_ready(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.85, thresholds, risk)
        assert result == ExecutionRecommendation.EXECUTION_READY

    def test_high_confidence_returns_execution_ready(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.95, thresholds, risk)
        assert result == ExecutionRecommendation.EXECUTION_READY

    def test_zero_confidence_returns_clarify(self, thresholds: ConfidenceThresholds) -> None:
        risk = RiskMetadata(level=RiskLevel.NONE)
        result = determine_recommendation(0.0, thresholds, risk)
        assert result == ExecutionRecommendation.CLARIFY

    def test_high_risk_overrides_execution_ready(self, thresholds: ConfidenceThresholds) -> None:
        risk = RiskMetadata(level=RiskLevel.HIGH)
        result = determine_recommendation(0.95, thresholds, risk)
        assert result == ExecutionRecommendation.CREATE_PLAN

    def test_critical_risk_overrides_execution_ready(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(level=RiskLevel.CRITICAL)
        result = determine_recommendation(0.95, thresholds, risk)
        assert result == ExecutionRecommendation.CREATE_PLAN

    def test_approval_required_overrides_execution_ready(
        self, thresholds: ConfidenceThresholds
    ) -> None:
        risk = RiskMetadata(requires_approval=True)
        result = determine_recommendation(0.95, thresholds, risk)
        assert result == ExecutionRecommendation.CREATE_PLAN

    def test_medium_risk_allows_execution_ready(self, thresholds: ConfidenceThresholds) -> None:
        risk = RiskMetadata(level=RiskLevel.MEDIUM)
        result = determine_recommendation(0.95, thresholds, risk)
        assert result == ExecutionRecommendation.EXECUTION_READY


class TestRiskMetadata:
    """Tests for risk metadata detection and behavior."""

    def test_default_no_risk(self) -> None:
        risk = RiskMetadata()
        assert risk.level == RiskLevel.NONE
        assert risk.indicators == []
        assert risk.requires_approval is False

    def test_high_risk_requires_approval(self) -> None:
        risk = RiskMetadata(level=RiskLevel.HIGH)
        assert risk.requires_approval is True

    def test_critical_risk_requires_approval(self) -> None:
        risk = RiskMetadata(level=RiskLevel.CRITICAL)
        assert risk.requires_approval is True

    def test_risk_indicators(self) -> None:
        risk = RiskMetadata(
            level=RiskLevel.HIGH,
            indicators=[RiskIndicator.SHELL_EXECUTION, RiskIndicator.DESTRUCTIVE_OPERATION],
            details=["Requires rm command", "Potentially destructive"],
        )
        assert len(risk.indicators) == 2
        assert RiskIndicator.SHELL_EXECUTION in risk.indicators
        assert RiskIndicator.DESTRUCTIVE_OPERATION in risk.indicators
        assert len(risk.details) == 2


class TestIntentAnalysisResult:
    """Tests for IntentAnalysisResult schema and clarification handling."""

    def test_clarify_recommendation_includes_questions(self) -> None:
        result = IntentAnalysisResult(
            category=IntentCategory.AMBIGUOUS,
            goal="",
            confidence=0.3,
            recommendation=ExecutionRecommendation.CLARIFY,
            clarification_questions=["What do you mean?", "Can you be more specific?"],
            original_input="do something",
        )
        assert len(result.clarification_questions) == 2

    def test_taskable_category_with_high_confidence(self) -> None:
        result = IntentAnalysisResult(
            category=IntentCategory.TASKABLE,
            goal="Create a new Python project",
            confidence=0.9,
            recommendation=ExecutionRecommendation.EXECUTION_READY,
            expected_outputs=["Project directory structure", "README file"],
            original_input="create a new Python project",
        )
        assert result.category == IntentCategory.TASKABLE
        assert result.confidence == 0.9
        assert result.recommendation == ExecutionRecommendation.EXECUTION_READY

    def test_unsafe_category(self) -> None:
        result = IntentAnalysisResult(
            category=IntentCategory.UNSAFE,
            goal="",
            confidence=0.8,
            risk=RiskMetadata(level=RiskLevel.CRITICAL),
            recommendation=ExecutionRecommendation.CLARIFY,
            original_input="rm -rf /",
        )
        assert result.category == IntentCategory.UNSAFE


class TestIntentServiceThresholdConfiguration:
    """Tests for IntentAnalysisService threshold management."""

    async def test_default_thresholds(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = IntentAnalysisService(db)
            assert svc.thresholds.clarification == 0.4
            assert svc.thresholds.execution_ready == 0.85
        finally:
            await db.close()

    async def test_set_custom_thresholds(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = IntentAnalysisService(db)
            custom = ConfidenceThresholds(
                clarification=0.2,
                draft_plan=0.4,
                formal_plan=0.6,
                execution_ready=0.9,
            )
            svc.set_thresholds(custom)
            assert svc.thresholds.clarification == 0.2
            assert svc.thresholds.execution_ready == 0.9
        finally:
            await db.close()

    async def test_parse_response_adds_clarification_when_needed(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = IntentAnalysisService(db)
            result = svc._fallback_result("ambiguous input")
            assert result.recommendation == ExecutionRecommendation.CLARIFY
            assert len(result.clarification_questions) > 0
            assert result.confidence == 0.0
            assert result.category == IntentCategory.AMBIGUOUS
        finally:
            await db.close()
