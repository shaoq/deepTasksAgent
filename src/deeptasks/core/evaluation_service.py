"""Deterministic evaluation service for run completion.

Evaluates run completion using task statuses, acceptance criteria,
facts, artifacts, and events. Produces scores, evidence, missing items,
risks, and a final recommendation.
"""

import json

from deeptasks.schemas.enums import EventType, RunStatus, StepStatus
from deeptasks.schemas.evaluation import (
    EvaluationRecord,
    EvaluationResult,
    EvaluationScore,
    EvidenceItem,
    MissingItem,
    Recommendation,
    ResidualRisk,
)
from deeptasks.storage.database import Database
from deeptasks.storage.repositories import EvaluationEvidenceRepository, EvaluationRecordRepository


class EvaluationService:
    """Service for deterministic run completion evaluation."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._evidence_repo = EvaluationEvidenceRepository(db)
        self._record_repo = EvaluationRecordRepository(db)

    async def evaluate(self, run_id: str) -> EvaluationResult:
        """Run deterministic evaluation for a single run.

        Args:
            run_id: The run to evaluate.

        Returns:
            EvaluationResult with scores, evidence, missing items, risks,
            and recommendation.
        """
        run = await self._evidence_repo.get_run(run_id)
        if not run:
            return self._unknown_run_result(run_id)

        task = await self._evidence_repo.get_task(run["task_id"])
        steps = await self._evidence_repo.get_steps(run_id)
        facts = await self._evidence_repo.get_facts(run_id)
        artifacts = await self._evidence_repo.get_artifacts(run_id)
        events = await self._evidence_repo.get_events(run_id)

        evidence = self._collect_evidence(run, task, steps, facts, artifacts, events)
        acceptance_criteria = self._extract_acceptance_criteria(task)
        missing_items = self._detect_missing_items(acceptance_criteria, evidence, facts, artifacts)
        completion_score = self._calculate_completion_score(
            run, steps, acceptance_criteria, missing_items
        )
        quality_score = self._calculate_quality_score(steps, facts, artifacts)
        risks = self._assess_risks(run, steps, missing_items)
        recommendation = self._determine_recommendation(
            completion_score, quality_score, missing_items, risks
        )

        return EvaluationResult(
            run_id=run_id,
            evaluation_type="deterministic",
            scores=EvaluationScore(completion=completion_score, quality=quality_score),
            evidence=evidence,
            missing_items=missing_items,
            risks=risks,
            recommendation=recommendation,
        )

    async def persist(self, result: EvaluationResult, plan_id: str = "") -> EvaluationRecord:
        """Persist an evaluation result as an immutable record.

        Args:
            result: The evaluation result to persist.
            plan_id: Optional plan reference.

        Returns:
            The persisted EvaluationRecord.
        """
        return await self._record_repo.create(result, plan_id=plan_id)

    async def evaluate_and_persist(self, run_id: str, plan_id: str = "") -> EvaluationRecord:
        """Evaluate a run and persist the result as a single operation.

        Args:
            run_id: The run to evaluate.
            plan_id: Optional plan reference.

        Returns:
            The persisted EvaluationRecord.
        """
        result = await self.evaluate(run_id)
        plan = plan_id
        if not plan:
            run = await self._evidence_repo.get_run(run_id)
            if run:
                task = await self._evidence_repo.get_task(run["task_id"])
                if task:
                    plan = task.get("plan_id", "")
        return await self.persist(result, plan_id=plan)

    async def get_evaluation(self, run_id: str) -> EvaluationRecord | None:
        """Retrieve the latest persisted evaluation for a run.

        Args:
            run_id: The run ID to look up.

        Returns:
            The most recent EvaluationRecord or None.
        """
        return await self._record_repo.get_latest(run_id)

    async def list_evaluations(self, run_id: str) -> list[EvaluationRecord]:
        """List all evaluation records for a run.

        Args:
            run_id: The run ID.

        Returns:
            List of EvaluationRecord instances ordered by creation time.
        """
        return await self._record_repo.list_by_run(run_id)

    # --- Core evaluation logic ---

    def _collect_evidence(
        self,
        run: dict,
        task: dict | None,
        steps: list[dict],
        facts: list[dict],
        artifacts: list[dict],
        events: list[dict],
    ) -> list[EvidenceItem]:
        """Gather evidence from all available sources."""
        evidence: list[EvidenceItem] = []

        run_status = run.get("status", "")
        evidence.append(
            EvidenceItem(
                source="run",
                source_id=run["id"],
                description=f"Run status: {run_status}",
                confidence=1.0
                if run_status in (RunStatus.COMPLETED.value, RunStatus.FAILED.value)
                else 0.5,
            )
        )

        for step in steps:
            step_status = step.get("status", "")
            evidence.append(
                EvidenceItem(
                    source="step",
                    source_id=step["id"],
                    description=f"Step '{step.get('executor_type', 'unknown')}' status: {step_status}",
                    confidence=1.0 if step_status == StepStatus.COMPLETED.value else 0.3,
                )
            )
            step_output = self._parse_json_field(step.get("output"), {})
            if step_output:
                evidence.append(
                    EvidenceItem(
                        source="step_output",
                        source_id=step["id"],
                        description=f"Step output: {str(step_output)[:160]}",
                        confidence=step_output.get("metadata", {}).get("confidence", 0.8)
                        if isinstance(step_output, dict)
                        else 0.8,
                    )
                )

        for fact in facts:
            evidence.append(
                EvidenceItem(
                    source="fact",
                    source_id=fact["id"],
                    description=f"Fact '{fact['key']}': {str(fact.get('value', ''))[:100]}",
                    confidence=0.8,
                )
            )

        for artifact in artifacts:
            evidence.append(
                EvidenceItem(
                    source="artifact",
                    source_id=artifact["id"],
                    description=f"Artifact '{artifact['name']}' (type: {artifact.get('artifact_type', 'unknown')})",
                    confidence=0.9,
                )
            )

        completed_events = [e for e in events if e.get("event_type") == EventType.COMPLETED.value]
        failed_events = [e for e in events if e.get("event_type") == EventType.FAILED.value]
        if completed_events:
            evidence.append(
                EvidenceItem(
                    source="event",
                    description=f"{len(completed_events)} completion event(s) recorded",
                    confidence=0.9,
                )
            )
        if failed_events:
            evidence.append(
                EvidenceItem(
                    source="event",
                    description=f"{len(failed_events)} failure event(s) recorded",
                    confidence=0.7,
                )
            )

        return evidence

    def _extract_acceptance_criteria(self, task: dict | None) -> list[dict]:
        """Extract acceptance criteria from task metadata.

        Task descriptions or planning data may include acceptance criteria
        stored as structured metadata.
        """
        if not task:
            return []
        criteria_json = task.get("acceptance_criteria")
        if criteria_json:
            if isinstance(criteria_json, str):
                try:
                    return json.loads(criteria_json)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(criteria_json, list):
                return criteria_json
        return []

    @staticmethod
    def _parse_json_field(value: object, default: object) -> object:
        """Parse JSON storage fields used as evaluation evidence."""
        if value in (None, ""):
            return default
        if not isinstance(value, str):
            return value
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return default

    def _detect_missing_items(
        self,
        criteria: list[dict],
        evidence: list[EvidenceItem],
        facts: list[dict],
        artifacts: list[dict],
    ) -> list[MissingItem]:
        """Identify acceptance criteria lacking supporting evidence."""
        if not criteria:
            return []

        missing: list[MissingItem] = []
        for criterion in criteria:
            description = criterion.get("description", str(criterion))
            if not self._criterion_supported(description, evidence, facts, artifacts):
                missing.append(
                    MissingItem(
                        criterion=description,
                        category=criterion.get("category", "acceptance"),
                        severity=criterion.get("severity", "medium"),
                    )
                )
        return missing

    def _criterion_supported(
        self,
        criterion: str,
        evidence: list[EvidenceItem],
        facts: list[dict],
        artifacts: list[dict],
    ) -> bool:
        """Check if a criterion has supporting evidence.

        Uses bidirectional substring matching: the criterion text or
        the source text can contain the other as a substring.
        """
        criterion_lower = criterion.lower()
        # Extract key terms from the criterion (skip common words)
        key_terms = self._extract_key_terms(criterion_lower)

        for item in evidence:
            desc_lower = item.description.lower()
            if criterion_lower in desc_lower or desc_lower in criterion_lower:
                return True
            if any(term in desc_lower for term in key_terms):
                return True

        for fact in facts:
            val_lower = str(fact.get("value", "")).lower()
            if criterion_lower in val_lower or val_lower in criterion_lower:
                return True
            if any(term in val_lower for term in key_terms):
                return True

        for artifact in artifacts:
            name_lower = artifact.get("name", "").lower()
            content_lower = artifact.get("content", "").lower()
            if criterion_lower in name_lower or name_lower in criterion_lower:
                return True
            if criterion_lower in content_lower or content_lower in criterion_lower:
                return True
            if any(term in name_lower for term in key_terms):
                return True
            if any(term in content_lower for term in key_terms):
                return True

        return False

    @staticmethod
    def _extract_key_terms(text: str) -> list[str]:
        """Extract meaningful key terms from criterion text."""
        stop_words = {
            "must",
            "a",
            "an",
            "the",
            "be",
            "is",
            "are",
            "was",
            "were",
            "to",
            "of",
            "and",
            "or",
            "in",
            "for",
            "with",
            "has",
            "have",
            "it",
            "that",
            "this",
            "all",
            "its",
            "by",
            "on",
            "at",
            "do",
            "should",
            "can",
            "will",
            "shall",
            "may",
            "from",
            "as",
        }
        words = text.split()
        return [w for w in words if w not in stop_words and len(w) > 2]

    def _calculate_completion_score(
        self,
        run: dict,
        steps: list[dict],
        criteria: list[dict],
        missing_items: list[MissingItem],
    ) -> float:
        """Calculate completion score based on criteria met and step results."""
        if not steps and not criteria:
            run_status = run.get("status", "")
            return 1.0 if run_status == RunStatus.COMPLETED.value else 0.0

        if criteria:
            total = len(criteria)
            met = total - len(missing_items)
            return met / total if total > 0 else 0.0

        completed_steps = sum(1 for s in steps if s.get("status") == StepStatus.COMPLETED.value)
        total_steps = len(steps)
        return completed_steps / total_steps if total_steps > 0 else 0.0

    def _calculate_quality_score(
        self,
        steps: list[dict],
        facts: list[dict],
        artifacts: list[dict],
    ) -> float:
        """Calculate quality score from step outcomes and output richness."""
        if not steps:
            return 0.0

        step_quality_scores: list[float] = []
        for step in steps:
            status = step.get("status", "")
            if status == StepStatus.COMPLETED.value:
                step_quality_scores.append(1.0)
            elif status == StepStatus.FAILED.value:
                step_quality_scores.append(0.0)
            elif status == StepStatus.SKIPPED.value:
                step_quality_scores.append(0.5)
            else:
                step_quality_scores.append(0.2)

        base_quality = (
            sum(step_quality_scores) / len(step_quality_scores) if step_quality_scores else 0.0
        )

        richness_bonus = 0.0
        if artifacts:
            richness_bonus = min(len(artifacts) * 0.05, 0.15)
        if facts:
            richness_bonus += min(len(facts) * 0.03, 0.1)

        return min(base_quality + richness_bonus, 1.0)

    def _assess_risks(
        self,
        run: dict,
        steps: list[dict],
        missing_items: list[MissingItem],
    ) -> list[ResidualRisk]:
        """Identify residual risks from run state."""
        risks: list[ResidualRisk] = []

        run_status = run.get("status", "")
        if run_status == RunStatus.FAILED.value:
            risks.append(
                ResidualRisk(
                    description="Run finished with failure status",
                    severity="high",
                    category="execution",
                    mitigation="Investigate failure events and retry if appropriate.",
                )
            )
        elif run_status == RunStatus.CANCELLED.value:
            risks.append(
                ResidualRisk(
                    description="Run was cancelled before completion",
                    severity="medium",
                    category="execution",
                    mitigation="Review cancellation reason and restart if needed.",
                )
            )

        failed_steps = [s for s in steps if s.get("status") == StepStatus.FAILED.value]
        if failed_steps:
            risks.append(
                ResidualRisk(
                    description=f"{len(failed_steps)} step(s) failed during execution",
                    severity="high",
                    category="step_failure",
                    mitigation="Review failed step outputs and correct underlying issues.",
                )
            )

        for item in missing_items:
            if item.severity == "high":
                risks.append(
                    ResidualRisk(
                        description=f"Unmet high-severity criterion: {item.criterion}",
                        severity="high",
                        category="incomplete",
                        mitigation=f"Address the missing item: {item.criterion}",
                    )
                )

        return risks

    def _determine_recommendation(
        self,
        completion: float,
        quality: float,
        missing_items: list[MissingItem],
        risks: list[ResidualRisk],
    ) -> Recommendation:
        """Determine the recommended next action.

        Returns:
            - COMPLETE: high completion, high quality, no high-severity risks.
            - CONTINUE: partially complete with actionable path forward.
            - NEEDS_REVIEW: ambiguous state or unresolved risks.
        """
        high_risks = [r for r in risks if r.severity == "high"]
        high_missing = [m for m in missing_items if m.severity == "high"]

        if high_risks or high_missing:
            return Recommendation.NEEDS_REVIEW

        if completion >= 0.9 and quality >= 0.7:
            return Recommendation.COMPLETE

        if completion >= 0.5:
            return Recommendation.CONTINUE

        return Recommendation.NEEDS_REVIEW

    @staticmethod
    def _unknown_run_result(run_id: str) -> EvaluationResult:
        """Return a minimal result for an unknown run."""
        return EvaluationResult(
            run_id=run_id,
            evaluation_type="deterministic",
            scores=EvaluationScore(completion=0.0, quality=0.0),
            evidence=[],
            missing_items=[],
            risks=[
                ResidualRisk(
                    description="Run not found",
                    severity="high",
                    category="data",
                )
            ],
            recommendation=Recommendation.NEEDS_REVIEW,
        )
