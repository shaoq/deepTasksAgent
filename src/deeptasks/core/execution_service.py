"""Execution service: policy-aware executor invocation and approval flow.

Integrates the executor registry, execution policy, and executor adapters
to provide policy-checked task execution with approval pause/resume support.
"""

from datetime import datetime

from deeptasks.core.executor_registry import ExecutorRegistry
from deeptasks.core.progress import LifecycleEventEmitter
from deeptasks.schemas.enums import RunStatus, StepStatus
from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import ExecutionPolicy
from deeptasks.storage.database import Database


class ExecutionBlockedError(Exception):
    """Raised when execution is blocked by policy."""


class ApprovalRequiredError(Exception):
    """Raised when execution requires user approval before proceeding."""

    def __init__(self, run_id: str, step_id: str, reasons: list[str]) -> None:
        self.run_id = run_id
        self.step_id = step_id
        self.reasons = reasons
        super().__init__(f"Execution requires approval for: {', '.join(reasons)}")


class ExecutionService:
    """Orchestrates policy-aware execution through registered executors."""

    def __init__(
        self,
        db: Database,
        registry: ExecutorRegistry,
        policy: ExecutionPolicy | None = None,
    ) -> None:
        self._db = db
        self._registry = registry
        self._policy = policy or ExecutionPolicy()
        self._emitter = LifecycleEventEmitter(db)

    async def execute_step(
        self,
        run_id: str,
        step_id: str,
        executor_name: str,
        input_data: dict,
    ) -> ExecutorResult:
        """Execute a step through a registered executor with policy checks.

        Args:
            run_id: The run this step belongs to.
            step_id: The step to execute.
            executor_name: Name of the registered executor to use.
            input_data: Input data for the executor.

        Returns:
            ExecutorResult from the executor.

        Raises:
            ExecutionBlockedError: If policy blocks execution.
            ApprovalRequiredError: If policy requires approval.
        """
        availability = self._registry.check_availability(executor_name)
        if not availability.available:
            raise ExecutionBlockedError(
                f"Executor '{executor_name}' is blocked: {', '.join(availability.blocked_reasons)}"
            )

        if availability.requires_approval:
            await self._emitter.emit_approval_requested(
                run_id, step_id, availability.approval_reasons
            )
            raise ApprovalRequiredError(run_id, step_id, availability.approval_reasons)

        executor_meta = availability.metadata
        result = await self._invoke_executor(
            executor_meta.executor_type.value, executor_name, input_data
        )
        return result

    async def approve_and_execute(
        self,
        run_id: str,
        step_id: str,
        executor_name: str,
        input_data: dict,
    ) -> ExecutorResult:
        """Grant approval and proceed with executor invocation.

        Records the approval event and then executes the step.

        Args:
            run_id: The run this step belongs to.
            step_id: The step to execute.
            executor_name: Name of the registered executor.
            input_data: Input data for the executor.

        Returns:
            ExecutorResult from the executor.
        """
        await self._emitter.emit_approval_granted(run_id, step_id)

        executor_meta = self._registry.get(executor_name)
        executor_type = executor_meta.executor_type.value if executor_meta else "unknown"

        return await self._invoke_executor(executor_type, executor_name, input_data)

    async def deny_approval(
        self,
        run_id: str,
        step_id: str,
        reason: str = "",
    ) -> None:
        """Deny approval and mark the step as failed.

        Args:
            run_id: The run this step belongs to.
            step_id: The step to deny.
            reason: Reason for denial.
        """
        now = datetime.now().isoformat()

        await self._emitter.emit_approval_denied(run_id, step_id, reason)

        await self._db.conn.execute(
            "UPDATE steps SET status = ?, finished_at = ? WHERE id = ?",
            (StepStatus.FAILED.value, now, step_id),
        )
        await self._db.conn.execute(
            "UPDATE runs SET status = ?, finished_at = ? WHERE id = ?",
            (RunStatus.FAILED.value, now, run_id),
        )
        await self._db.conn.commit()

    async def _invoke_executor(
        self,
        executor_type: str,
        executor_name: str,
        input_data: dict,
    ) -> ExecutorResult:
        """Invoke an executor adapter based on its type.

        For known types (tool, mcp, skill, llm, deep_agent), creates
        and invokes the appropriate adapter.
        """
        if executor_type == "llm":
            from deeptasks.core.executors import LLMExecutorAdapter
            from deeptasks.integrations.factory import ModelProviderFactory

            factory = ModelProviderFactory(self._db)
            adapter = LLMExecutorAdapter(factory)
            return await adapter.execute(input_data, self._policy)

        if executor_type == "deep_agent":
            from deeptasks.core.deep_agent_adapter import DeepAgentAdapter

            adapter = DeepAgentAdapter(self._db)
            return await adapter.execute(input_data, self._policy)

        # For tool, mcp, skill, or unknown types, return a placeholder result
        return ExecutorResult(
            executor_name=executor_name,
            success=False,
            error=f"Executor type '{executor_type}' not yet fully implemented",
            metadata={"executor_type": executor_type},
        )
