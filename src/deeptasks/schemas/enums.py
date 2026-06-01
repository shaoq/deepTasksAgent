"""Shared status enums used across all modules."""

from enum import StrEnum


class PlanStatus(StrEnum):
    """Lifecycle statuses for a plan."""

    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskStatus(StrEnum):
    """Lifecycle statuses for a task node."""

    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class RunStatus(StrEnum):
    """Lifecycle statuses for a task run."""

    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatus(StrEnum):
    """Lifecycle statuses for a run step."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    PAUSED = "paused"


class EventType(StrEnum):
    """Types of events that can be recorded."""

    PROGRESS = "progress"
    APPROVAL_REQUESTED = "approval_requested"
    APPROVAL_GRANTED = "approval_granted"
    APPROVAL_DENIED = "approval_denied"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ARTIFACT_CREATED = "artifact_created"
    FACT_RECORDED = "fact_recorded"
    RECOVERY_DECISION = "recovery_decision"
    STEP_EVALUATED = "step_evaluated"
