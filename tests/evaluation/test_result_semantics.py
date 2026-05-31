"""Tests for missing item detection, recommendation calculation, and residual risk reporting."""

import pytest

from deeptasks.core.evaluation_service import EvaluationService
from deeptasks.schemas.evaluation import (
    EvidenceItem,
    MissingItem,
    Recommendation,
    ResidualRisk,
)
from deeptasks.storage.database import Database
from deeptasks.storage.evaluation_store import ensure_evaluation_table


@pytest.fixture
async def db() -> Database:
    database = Database(":memory:")
    await database.initialize()
    await ensure_evaluation_table(database)
    yield database
    await database.close()


@pytest.fixture
def evaluation_service(db: Database) -> EvaluationService:
    return EvaluationService(db)


class TestMissingItemDetection:
    """Tests for missing item detection against acceptance criteria."""

    def test_no_criteria_no_missing(self, evaluation_service: EvaluationService) -> None:
        result = evaluation_service._detect_missing_items(
            criteria=[],
            evidence=[],
            facts=[],
            artifacts=[],
        )
        assert result == []

    def test_unmet_criterion_detected(self, evaluation_service: EvaluationService) -> None:
        criteria = [{"description": "Must produce a report file"}]
        result = evaluation_service._detect_missing_items(
            criteria=criteria,
            evidence=[],
            facts=[],
            artifacts=[],
        )
        assert len(result) == 1
        assert result[0].criterion == "Must produce a report file"
        assert result[0].category == "acceptance"

    def test_met_criterion_not_missing(self, evaluation_service: EvaluationService) -> None:
        criteria = [{"description": "Must produce a report file"}]
        artifacts = [{"name": "report file", "content": "data", "artifact_type": "text"}]
        result = evaluation_service._detect_missing_items(
            criteria=criteria,
            evidence=[],
            facts=[],
            artifacts=artifacts,
        )
        assert result == []

    def test_partially_met_criteria(self, evaluation_service: EvaluationService) -> None:
        criteria = [
            {"description": "Must produce a report"},
            {"description": "Must verify accuracy"},
        ]
        artifacts = [{"name": "report", "content": "data", "artifact_type": "text"}]
        result = evaluation_service._detect_missing_items(
            criteria=criteria,
            evidence=[],
            facts=[],
            artifacts=artifacts,
        )
        assert len(result) == 1
        assert result[0].criterion == "Must verify accuracy"

    def test_criterion_matched_by_fact(self, evaluation_service: EvaluationService) -> None:
        criteria = [{"description": "API endpoint returns 200"}]
        facts = [{"key": "status", "value": "API endpoint returns 200 OK"}]
        result = evaluation_service._detect_missing_items(
            criteria=criteria,
            evidence=[],
            facts=facts,
            artifacts=[],
        )
        assert result == []

    def test_criterion_matched_by_evidence(self, evaluation_service: EvaluationService) -> None:
        criteria = [{"description": "All tests pass"}]
        evidence = [EvidenceItem(source="task", description="All tests pass successfully")]
        result = evaluation_service._detect_missing_items(
            criteria=criteria,
            evidence=evidence,
            facts=[],
            artifacts=[],
        )
        assert result == []

    def test_missing_item_severity_preserved(self, evaluation_service: EvaluationService) -> None:
        criteria = [{"description": "Critical security check", "severity": "high"}]
        result = evaluation_service._detect_missing_items(
            criteria=criteria,
            evidence=[],
            facts=[],
            artifacts=[],
        )
        assert len(result) == 1
        assert result[0].severity == "high"

    def test_multiple_unmet_criteria(self, evaluation_service: EvaluationService) -> None:
        criteria = [
            {"description": "Output A"},
            {"description": "Output B"},
            {"description": "Output C"},
        ]
        result = evaluation_service._detect_missing_items(
            criteria=criteria,
            evidence=[],
            facts=[],
            artifacts=[],
        )
        assert len(result) == 3


class TestRecommendationCalculation:
    """Tests for recommendation determination."""

    def test_high_scores_complete(self, evaluation_service: EvaluationService) -> None:
        rec = evaluation_service._determine_recommendation(
            completion=1.0,
            quality=0.9,
            missing_items=[],
            risks=[],
        )
        assert rec == Recommendation.COMPLETE

    def test_partial_completion_continue(self, evaluation_service: EvaluationService) -> None:
        rec = evaluation_service._determine_recommendation(
            completion=0.6,
            quality=0.5,
            missing_items=[],
            risks=[],
        )
        assert rec == Recommendation.CONTINUE

    def test_high_missing_items_needs_review(self, evaluation_service: EvaluationService) -> None:
        missing = [MissingItem(criterion="Critical output", severity="high")]
        rec = evaluation_service._determine_recommendation(
            completion=0.8,
            quality=0.7,
            missing_items=missing,
            risks=[],
        )
        assert rec == Recommendation.NEEDS_REVIEW

    def test_high_risk_needs_review(self, evaluation_service: EvaluationService) -> None:
        risks = [ResidualRisk(description="System failure", severity="high")]
        rec = evaluation_service._determine_recommendation(
            completion=0.95,
            quality=0.8,
            missing_items=[],
            risks=risks,
        )
        assert rec == Recommendation.NEEDS_REVIEW

    def test_low_completion_needs_review(self, evaluation_service: EvaluationService) -> None:
        rec = evaluation_service._determine_recommendation(
            completion=0.3,
            quality=0.2,
            missing_items=[],
            risks=[],
        )
        assert rec == Recommendation.NEEDS_REVIEW

    def test_medium_severity_missing_continues(self, evaluation_service: EvaluationService) -> None:
        rec = evaluation_service._determine_recommendation(
            completion=0.6,
            quality=0.6,
            missing_items=[],
            risks=[],
        )
        assert rec == Recommendation.CONTINUE


class TestResidualRiskReporting:
    """Tests for residual risk assessment."""

    async def test_failed_run_produces_risk(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        from tests.evaluation.conftest import seed_failed_run

        await seed_failed_run(db)
        result = await evaluation_service.evaluate("run-fail")
        assert len(result.risks) > 0
        assert any(r.category == "execution" for r in result.risks)

    async def test_completed_run_minimal_risks(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        from tests.evaluation.conftest import seed_completed_run

        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        high_risks = [r for r in result.risks if r.severity == "high"]
        assert len(high_risks) == 0

    def test_risk_assessment_includes_mitigation(
        self,
        evaluation_service: EvaluationService,
    ) -> None:
        run = {"status": "failed"}
        steps = [{"status": "failed"}]
        missing = [MissingItem(criterion="Critical item", severity="high")]
        risks = evaluation_service._assess_risks(run, steps, missing)
        assert len(risks) > 0
        for risk in risks:
            assert risk.mitigation != ""

    def test_cancelled_run_has_risk(
        self,
        evaluation_service: EvaluationService,
    ) -> None:
        run = {"status": "cancelled"}
        risks = evaluation_service._assess_risks(run, [], [])
        assert any(r.category == "execution" for r in risks)

    def test_step_failure_generates_risk(
        self,
        evaluation_service: EvaluationService,
    ) -> None:
        run = {"status": "running"}
        steps = [
            {"status": "completed"},
            {"status": "failed"},
        ]
        risks = evaluation_service._assess_risks(run, steps, [])
        step_risks = [r for r in risks if r.category == "step_failure"]
        assert len(step_risks) == 1

    def test_high_missing_items_become_risks(
        self,
        evaluation_service: EvaluationService,
    ) -> None:
        run = {"status": "running"}
        missing = [
            MissingItem(criterion="Critical item", severity="high"),
            MissingItem(criterion="Low item", severity="low"),
        ]
        risks = evaluation_service._assess_risks(run, [], missing)
        incomplete_risks = [r for r in risks if r.category == "incomplete"]
        assert len(incomplete_risks) == 1  # Only high severity generates a risk


class TestCompletionScoreCalculation:
    """Tests for the completion score computation."""

    def test_all_steps_completed(self, evaluation_service: EvaluationService) -> None:
        run = {"status": "completed"}
        steps = [{"status": "completed"}, {"status": "completed"}]
        score = evaluation_service._calculate_completion_score(run, steps, [], [])
        assert score == 1.0

    def test_half_steps_completed(self, evaluation_service: EvaluationService) -> None:
        run = {"status": "completed"}
        steps = [{"status": "completed"}, {"status": "failed"}]
        score = evaluation_service._calculate_completion_score(run, steps, [], [])
        assert score == 0.5

    def test_criteria_based_scoring(self, evaluation_service: EvaluationService) -> None:
        run = {"status": "completed"}
        criteria = [{"description": "A"}, {"description": "B"}, {"description": "C"}]
        missing = [MissingItem(criterion="C")]
        score = evaluation_service._calculate_completion_score(run, [], criteria, missing)
        assert score == pytest.approx(2 / 3)

    def test_no_steps_no_criteria_completed(self, evaluation_service: EvaluationService) -> None:
        run = {"status": "completed"}
        score = evaluation_service._calculate_completion_score(run, [], [], [])
        assert score == 1.0

    def test_no_steps_no_criteria_running(self, evaluation_service: EvaluationService) -> None:
        run = {"status": "running"}
        score = evaluation_service._calculate_completion_score(run, [], [], [])
        assert score == 0.0


class TestQualityScoreCalculation:
    """Tests for quality score computation."""

    def test_all_steps_completed_with_artifacts(
        self,
        evaluation_service: EvaluationService,
    ) -> None:
        steps = [{"status": "completed"}]
        facts = [{"key": "k", "value": "v"}]
        artifacts = [{"name": "out", "type": "text"}]
        score = evaluation_service._calculate_quality_score(steps, facts, artifacts)
        assert score >= 0.9

    def test_mixed_step_quality(self, evaluation_service: EvaluationService) -> None:
        steps = [{"status": "completed"}, {"status": "failed"}]
        score = evaluation_service._calculate_quality_score(steps, [], [])
        assert 0.4 < score < 0.6

    def test_no_steps_zero_quality(self, evaluation_service: EvaluationService) -> None:
        score = evaluation_service._calculate_quality_score([], [], [])
        assert score == 0.0

    def test_skipped_step_quality(self, evaluation_service: EvaluationService) -> None:
        steps = [{"status": "skipped"}]
        score = evaluation_service._calculate_quality_score(steps, [], [])
        assert score == 0.5

    def test_quality_capped_at_one(self, evaluation_service: EvaluationService) -> None:
        steps = [{"status": "completed"}]
        artifacts = [{"name": f"art-{i}"} for i in range(10)]
        facts = [{"key": f"f-{i}", "value": "v"} for i in range(10)]
        score = evaluation_service._calculate_quality_score(steps, facts, artifacts)
        assert score <= 1.0
