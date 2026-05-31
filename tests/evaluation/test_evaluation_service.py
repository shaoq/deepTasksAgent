"""Tests for deterministic evaluation service.

Covers completed, failed, partial, and needs-review run evaluations,
as well as persistence and retrieval of evaluation records.
"""

from deeptasks.core.evaluation_service import EvaluationService
from deeptasks.schemas.evaluation import Recommendation
from tests.evaluation.conftest import seed_completed_run, seed_failed_run, seed_partial_run


class TestCompletedRunEvaluation:
    """Tests for evaluating a fully completed run."""

    async def test_completed_run_has_high_completion_score(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        assert result.scores.completion == 1.0

    async def test_completed_run_has_high_quality_score(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        assert result.scores.quality >= 0.7

    async def test_completed_run_recommended_complete(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        assert result.recommendation == Recommendation.COMPLETE

    async def test_completed_run_has_evidence(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        assert len(result.evidence) > 0
        sources = {e.source for e in result.evidence}
        assert "run" in sources
        assert "step" in sources
        assert "fact" in sources
        assert "artifact" in sources

    async def test_completed_run_no_missing_items(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        assert result.missing_items == []

    async def test_completed_run_no_high_risks(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        high_risks = [r for r in result.risks if r.severity == "high"]
        assert high_risks == []


class TestFailedRunEvaluation:
    """Tests for evaluating a failed run."""

    async def test_failed_run_has_low_completion_score(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_failed_run(db)
        result = await evaluation_service.evaluate("run-fail")
        assert result.scores.completion < 0.5

    async def test_failed_run_has_low_quality_score(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_failed_run(db)
        result = await evaluation_service.evaluate("run-fail")
        assert result.scores.quality < 0.5

    async def test_failed_run_recommended_needs_review(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_failed_run(db)
        result = await evaluation_service.evaluate("run-fail")
        assert result.recommendation == Recommendation.NEEDS_REVIEW

    async def test_failed_run_has_failure_risk(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_failed_run(db)
        result = await evaluation_service.evaluate("run-fail")
        risk_descriptions = [r.description for r in result.risks]
        assert any("failure" in d.lower() for d in risk_descriptions)


class TestPartialRunEvaluation:
    """Tests for evaluating a partially completed run."""

    async def test_partial_run_has_intermediate_completion(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_partial_run(db)
        result = await evaluation_service.evaluate("run-partial")
        assert 0.0 < result.scores.completion < 1.0

    async def test_partial_run_has_intermediate_quality(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_partial_run(db)
        result = await evaluation_service.evaluate("run-partial")
        assert 0.0 < result.scores.quality < 1.0

    async def test_partial_run_recommended_continue(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_partial_run(db)
        result = await evaluation_service.evaluate("run-partial")
        assert result.recommendation in (Recommendation.CONTINUE, Recommendation.NEEDS_REVIEW)

    async def test_partial_run_has_step_failure_risk(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_partial_run(db)
        result = await evaluation_service.evaluate("run-partial")
        risk_descs = [r.description for r in result.risks]
        assert any("step" in d.lower() or "fail" in d.lower() for d in risk_descs)


class TestNeedsReviewEvaluation:
    """Tests for scenarios that should result in needs_review recommendation."""

    async def test_unknown_run_needs_review(
        self,
        evaluation_service: EvaluationService,
    ) -> None:
        result = await evaluation_service.evaluate("nonexistent-run")
        assert result.recommendation == Recommendation.NEEDS_REVIEW
        assert result.scores.completion == 0.0

    async def test_unknown_run_has_data_risk(
        self,
        evaluation_service: EvaluationService,
    ) -> None:
        result = await evaluation_service.evaluate("nonexistent-run")
        assert any(r.category == "data" for r in result.risks)


class TestEvaluationPersistence:
    """Tests for persisting and retrieving evaluation records."""

    async def test_persist_and_retrieve(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        record = await evaluation_service.persist(result, plan_id="plan-1")

        assert record.id
        assert record.run_id == "run-1"
        assert record.plan_id == "plan-1"

        retrieved = await evaluation_service.get_evaluation("run-1")
        assert retrieved is not None
        assert retrieved.id == record.id
        assert retrieved.recommendation == Recommendation.COMPLETE

    async def test_list_evaluations(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result1 = await evaluation_service.evaluate("run-1")
        await evaluation_service.persist(result1)
        result2 = await evaluation_service.evaluate("run-1")
        await evaluation_service.persist(result2)

        records = await evaluation_service.list_evaluations("run-1")
        assert len(records) == 2

    async def test_evaluate_and_persist_convenience(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        record = await evaluation_service.evaluate_and_persist("run-1")
        assert record.id
        assert record.run_id == "run-1"
        assert record.plan_id == "plan-1"

    async def test_immutable_records(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        record1 = await evaluation_service.evaluate_and_persist("run-1")
        record2 = await evaluation_service.evaluate_and_persist("run-1")
        assert record1.id != record2.id
        both = await evaluation_service.list_evaluations("run-1")
        assert len(both) == 2


class TestEvidenceCollection:
    """Tests for evidence collection from various sources."""

    async def test_evidence_includes_run_status(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        run_evidence = [e for e in result.evidence if e.source == "run"]
        assert len(run_evidence) == 1
        assert "completed" in run_evidence[0].description.lower()

    async def test_evidence_includes_step_outcomes(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        step_evidence = [e for e in result.evidence if e.source == "step"]
        assert len(step_evidence) >= 1

    async def test_evidence_includes_step_output(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        await db.conn.execute(
            "UPDATE steps SET output = ? WHERE id = ?",
            (
                '{"output": "acceptance criteria met", "metadata": {"confidence": 0.95}}',
                "step-1",
            ),
        )
        await db.conn.commit()

        result = await evaluation_service.evaluate("run-1")

        step_output = [e for e in result.evidence if e.source == "step_output"]
        assert len(step_output) == 1
        assert "acceptance criteria met" in step_output[0].description
        assert step_output[0].confidence == 0.95

    async def test_evidence_includes_facts(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        fact_evidence = [e for e in result.evidence if e.source == "fact"]
        assert len(fact_evidence) >= 1

    async def test_evidence_includes_artifacts(
        self,
        db,
        evaluation_service: EvaluationService,
    ) -> None:
        await seed_completed_run(db)
        result = await evaluation_service.evaluate("run-1")
        artifact_evidence = [e for e in result.evidence if e.source == "artifact"]
        assert len(artifact_evidence) >= 1
