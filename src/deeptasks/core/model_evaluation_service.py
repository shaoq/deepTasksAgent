"""Model-backed evaluation service for optional LLM review.

Enhances deterministic evaluation with LLM-based quality assessment.
The deterministic evidence is always the primary signal; the model
provides an additional perspective.
"""

from typing import Any

from deeptasks.core.evaluation_service import EvaluationService
from deeptasks.integrations.factory import ModelProviderFactory
from deeptasks.integrations.providers import ChatMessage
from deeptasks.schemas.evaluation import (
    EvaluationResult,
)
from deeptasks.schemas.provider import ProviderRole


class ModelEvaluationService:
    """Service for combining deterministic and model-backed evaluation."""

    def __init__(
        self, evaluation_service: EvaluationService, factory: ModelProviderFactory
    ) -> None:
        self._evaluation_service = evaluation_service
        self._factory = factory

    async def evaluate_with_model(
        self,
        run_id: str,
        provider_id: str | None = None,
    ) -> EvaluationResult:
        """Evaluate a run with deterministic analysis plus optional LLM review.

        Args:
            run_id: The run to evaluate.
            provider_id: Optional specific provider ID. If None, uses the
                default evaluation provider.

        Returns:
            EvaluationResult enriched with model feedback.
        """
        deterministic = await self._evaluation_service.evaluate(run_id)

        try:
            model = await self._get_model(provider_id)
            feedback = await self._request_model_review(model, run_id, deterministic)
            return self._merge_model_feedback(deterministic, feedback)
        except Exception:
            return deterministic

    async def _get_model(self, provider_id: str | None) -> Any:
        """Get a chat model adapter."""
        if provider_id:
            return await self._factory.get_model(provider_id)
        return await self._factory.get_default_model(ProviderRole.EVALUATION)

    async def _request_model_review(
        self,
        model: Any,
        run_id: str,
        deterministic: EvaluationResult,
    ) -> str:
        """Request LLM review of the deterministic evaluation.

        Args:
            model: The chat model adapter.
            run_id: The run being evaluated.
            deterministic: The deterministic evaluation result.

        Returns:
            The model's review text.
        """
        summary = self._build_review_prompt(run_id, deterministic)
        messages = [
            ChatMessage(
                role="system",
                content=(
                    "You are a task completion evaluator. Review the deterministic "
                    "evaluation below and provide concise feedback on completeness, "
                    "quality, and any concerns. Be specific and evidence-based."
                ),
            ),
            ChatMessage(role="user", content=summary),
        ]
        response = await model.chat(messages, temperature=0.3, max_tokens=1024)
        return response["content"]

    def _build_review_prompt(self, run_id: str, result: EvaluationResult) -> str:
        """Build the prompt for model review."""
        parts = [
            f"Run ID: {run_id}",
            f"Completion Score: {result.scores.completion:.2f}",
            f"Quality Score: {result.scores.quality:.2f}",
            f"Recommendation: {result.recommendation.value}",
            "",
            "Evidence:",
        ]
        for e in result.evidence:
            parts.append(f"  - [{e.source}] {e.description}")
        if result.missing_items:
            parts.append("")
            parts.append("Missing Items:")
            for m in result.missing_items:
                parts.append(f"  - [{m.severity}] {m.criterion}")
        if result.risks:
            parts.append("")
            parts.append("Risks:")
            for r in result.risks:
                parts.append(f"  - [{r.severity}] {r.description}")
        return "\n".join(parts)

    @staticmethod
    def _merge_model_feedback(
        deterministic: EvaluationResult,
        feedback: str,
    ) -> EvaluationResult:
        """Merge model feedback into the deterministic result.

        The deterministic scores and recommendation are preserved as the
        primary signal. Model feedback is attached as supplementary data.
        """
        return EvaluationResult(
            run_id=deterministic.run_id,
            evaluation_type="model_backed",
            scores=deterministic.scores,
            evidence=deterministic.evidence,
            missing_items=deterministic.missing_items,
            risks=deterministic.risks,
            recommendation=deterministic.recommendation,
            model_feedback=feedback,
        )
