"""Intent analysis service — model-backed structured intent classification.

Uses a chat model to produce structured intent analysis from free-form user
input, with configurable confidence thresholds and risk detection.
"""

import contextlib
import json
import logging

from deeptasks.integrations.factory import ModelProviderFactory
from deeptasks.integrations.providers import ChatMessage
from deeptasks.schemas.intent import (
    ConfidenceThresholds,
    ExecutionRecommendation,
    IntentAnalysisRequest,
    IntentAnalysisResult,
    IntentCategory,
    RiskIndicator,
    RiskLevel,
    RiskMetadata,
    determine_recommendation,
)
from deeptasks.schemas.provider import ProviderRole
from deeptasks.storage.database import Database

logger = logging.getLogger(__name__)

_INTENT_SYSTEM_PROMPT = """You are an intent analysis system. Analyze the user input and return a JSON object with these fields:
- "category": one of "taskable", "question", "config_request", "management_query", "ambiguous", "unsafe"
- "goal": a normalized goal statement describing what the user wants
- "confidence": a float between 0.0 and 1.0 indicating how clear the intent is
- "constraints": list of constraints or limitations mentioned
- "expected_outputs": list of expected outputs or deliverables
- "missing_information": list of information that would help clarify the request
- "risk_indicators": list of risk indicators from: "filesystem_write", "shell_execution", "external_write", "destructive_operation", "unclear_scope"
- "risk_level": one of "none", "low", "medium", "high", "critical"
- "risk_details": list of strings explaining each risk
- "clarification_questions": list of questions to ask if the intent is ambiguous

Return ONLY valid JSON, no other text."""


class IntentAnalysisService:
    """Service for analyzing user input into structured intent results."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._thresholds = ConfidenceThresholds()

    def set_thresholds(self, thresholds: ConfidenceThresholds) -> None:
        """Override the default confidence thresholds."""
        self._thresholds = thresholds

    @property
    def thresholds(self) -> ConfidenceThresholds:
        """Return current confidence thresholds."""
        return self._thresholds

    async def analyze(self, request: IntentAnalysisRequest) -> IntentAnalysisResult:
        """Analyze user input and produce a structured intent result.

        Args:
            request: The intent analysis request with user input.

        Returns:
            A structured IntentAnalysisResult with category, confidence, risk,
            and execution recommendation.

        Raises:
            RuntimeError: If no model provider is available.
        """
        factory = ModelProviderFactory(self._db)
        try:
            model = await factory.get_default_model(ProviderRole.INTENT)
        except RuntimeError as exc:
            raise RuntimeError("No enabled model provider available for intent analysis") from exc

        messages = [
            ChatMessage(role="system", content=_INTENT_SYSTEM_PROMPT),
            ChatMessage(role="user", content=request.user_input),
        ]
        response = await model.chat(messages, temperature=0.3, max_tokens=2048)

        return self._parse_response(response["content"], request.user_input)

    def _parse_response(self, raw_content: str, original_input: str) -> IntentAnalysisResult:
        """Parse model response into a structured IntentAnalysisResult.

        Falls back to conservative values if parsing fails.
        """
        try:
            data = json.loads(raw_content)
        except json.JSONDecodeError:
            logger.warning("Failed to parse intent analysis response as JSON")
            return self._fallback_result(original_input)

        try:
            category = IntentCategory(data.get("category", "ambiguous"))
        except ValueError:
            category = IntentCategory.AMBIGUOUS

        confidence = self._clamp_confidence(data.get("confidence", 0.3))
        risk = self._build_risk_metadata(data)

        result = IntentAnalysisResult(
            category=category,
            goal=data.get("goal", ""),
            confidence=confidence,
            constraints=data.get("constraints", []),
            expected_outputs=data.get("expected_outputs", []),
            missing_information=data.get("missing_information", []),
            risk=risk,
            recommendation=ExecutionRecommendation.CLARIFY,
            clarification_questions=data.get("clarification_questions", []),
            original_input=original_input,
        )

        result.recommendation = determine_recommendation(confidence, self._thresholds, risk)
        if (
            result.recommendation == ExecutionRecommendation.CLARIFY
            and not result.clarification_questions
        ):
            result.clarification_questions = [
                "Could you provide more detail about what you'd like to accomplish?"
            ]

        return result

    @staticmethod
    def _build_risk_metadata(data: dict) -> RiskMetadata:
        """Build RiskMetadata from parsed model output."""
        raw_indicators = data.get("risk_indicators", [])
        indicators: list[RiskIndicator] = []
        for ind in raw_indicators:
            with contextlib.suppress(ValueError):
                indicators.append(RiskIndicator(ind))

        try:
            level = RiskLevel(data.get("risk_level", "none"))
        except ValueError:
            level = RiskLevel.NONE

        requires_approval = level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
        return RiskMetadata(
            level=level,
            indicators=indicators,
            details=data.get("risk_details", []),
            requires_approval=requires_approval,
        )

    @staticmethod
    def _fallback_result(original_input: str) -> IntentAnalysisResult:
        """Return a conservative fallback when model output parsing fails."""
        return IntentAnalysisResult(
            category=IntentCategory.AMBIGUOUS,
            goal="",
            confidence=0.0,
            missing_information=["Unable to parse intent from model output"],
            risk=RiskMetadata(level=RiskLevel.NONE),
            recommendation=ExecutionRecommendation.CLARIFY,
            clarification_questions=[
                "Could you provide more detail about what you'd like to accomplish?"
            ],
            original_input=original_input,
        )

    @staticmethod
    def _clamp_confidence(value: float) -> float:
        """Clamp a confidence value to the valid [0.0, 1.0] range."""
        try:
            return max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return 0.0
