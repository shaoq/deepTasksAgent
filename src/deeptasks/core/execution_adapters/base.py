"""Common executor adapter protocol."""

from typing import Any, Protocol

from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import ExecutionPolicy


class ExecutorAdapter(Protocol):
    """Protocol for executor backend adapters."""

    async def execute(
        self, input_data: dict[str, Any], policy: ExecutionPolicy
    ) -> ExecutorResult: ...
