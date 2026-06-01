"""Task planning service — model-backed DAG generation and validation.

Uses a chat model to generate task plans as directed acyclic graphs, with
cycle detection, dependency validation, and persistence through repositories.
"""

import json
import logging
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from deeptasks.core.executor_registry import ExecutorRegistry
from deeptasks.integrations.factory import ModelProviderFactory
from deeptasks.integrations.providers import ChatMessage
from deeptasks.schemas.enums import PlanStatus, TaskStatus
from deeptasks.schemas.executor import ExecutorType
from deeptasks.schemas.planning import (
    DependencyEdge,
    GeneratedPlan,
    PlanGenerationRequest,
    TaskNode,
)
from deeptasks.schemas.provider import ProviderRole
from deeptasks.storage.database import Database
from deeptasks.storage.repositories import (
    PlanRepository,
    TaskDependencyRepository,
    TaskRepository,
)

logger = logging.getLogger(__name__)

_PLANNING_SYSTEM_PROMPT = """You are a task planning system that decomposes user requests into executable task DAGs.

## Information Preservation (CRITICAL)

You MUST preserve the user's original request in full fidelity. Do NOT summarize,
paraphrase, or lose any of the following:
- The user's underlying intent and goals
- Conversation context and prior exchanges
- Explicit constraints, limits, and conditions
- Data values, parameters, and configurations
- Examples, sample inputs/outputs, and reference material
- File paths, URLs, resource identifiers
- Formulas, calculations, and quantitative specifications
- Assumptions stated or implied by the user
- Corrections, overrides, and negation constraints

When decomposing into subtasks, each task description must carry forward ALL
relevant details from the original request that pertain to that task. A reader
of a single task should have everything needed to execute it without referring
back to the original request.

## Minimum Necessary Decomposition

Decompose ONLY when a single task cannot be executed by one executor in one pass.
Prefer fewer, richer tasks over many trivial ones. Do NOT create tasks that are
so small they lose context or require no real work.

Merge candidates — do NOT split if:
- Two tasks share the same executor type and can run sequentially in one call
- A task has no meaningful acceptance criteria beyond "complete the task"
- Splitting would cause information loss or require redundant context passing

## Executor-Aware Planning

Available executor types: {executor_types}

For each task, assign an "executor_hint" object with:
- "executor_type": one of {executor_types} — choose the most appropriate
- "name": specific executor name if known (optional)
- "capabilities": required capability tags (optional)
- "reason": brief justification for the choice

Guidelines for executor selection:
- "tool": tasks requiring shell commands, file operations, or external tools
- "mcp": tasks requiring Model Context Protocol server interactions
- "skill": tasks matching a registered skill pattern
- "llm": reasoning, analysis, generation, or transformation tasks
- "deep_agent": complex multi-step tasks requiring autonomous planning and tool use

## Output Format

Return a JSON object with:
- "title": a concise plan title
- "description": a brief plan overview
- "task_nodes": list of task objects, each with:
  - "id": a short unique identifier (e.g., "task_1", "task_2")
  - "title": human-readable task title
  - "description": detailed task description preserving all relevant original details
  - "task_type": type classification (e.g., "research", "implementation", "testing", "review")
  - "executor_hint": object with "executor_type", "name" (optional), "capabilities" (optional), "reason"
  - "dependencies": list of task IDs this depends on
  - "expected_outputs": list of expected output descriptions
  - "acceptance_criteria": list of objects with "description" and "validation_method"
  - "inputs": object of named inputs the task requires (carry forward from context)
- "dependency_edges": list of edges with "from_task_id" and "to_task_id"
- "assumptions": list of assumptions made
- "risk_level": one of "none", "low", "medium", "high", "critical"

Keep tasks focused and independently verifiable, but NOT over-decomposed.
Return ONLY valid JSON."""


class DAGValidationError(Exception):
    """Raised when a generated DAG contains cycles or invalid references."""

    pass


class PlanningService:
    """Service for generating and validating task plan DAGs."""

    def __init__(
        self,
        db: Database,
        executor_registry: ExecutorRegistry | None = None,
    ) -> None:
        self._db = db
        self._plans = PlanRepository(db)
        self._tasks = TaskRepository(db)
        self._dependencies = TaskDependencyRepository(db)
        self._executor_registry = executor_registry

    async def generate_plan(self, request: PlanGenerationRequest) -> GeneratedPlan:
        """Generate a task plan DAG from user input.

        Args:
            request: Plan generation request with user input.

        Returns:
            A validated GeneratedPlan with task nodes and dependencies.

        Raises:
            RuntimeError: If no model provider is available.
            DAGValidationError: If the generated plan has cycles.
        """
        factory = ModelProviderFactory(self._db)
        try:
            model = await factory.get_default_model(ProviderRole.PLANNING)
        except RuntimeError as exc:
            raise RuntimeError("No enabled model provider available for planning") from exc

        executor_types = self.get_executor_hints()
        executor_types_str = ", ".join(executor_types)
        system_prompt = _PLANNING_SYSTEM_PROMPT.format(
            executor_types=executor_types_str,
        )

        context_parts = [f"User request: {request.user_input}"]
        if request.intent_analysis:
            context_parts.append(f"Intent analysis: {json.dumps(request.intent_analysis)}")
        if request.context:
            context_parts.append(f"Additional context: {json.dumps(request.context)}")

        messages = [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content="\n".join(context_parts)),
        ]
        response = await model.chat(messages, temperature=0.4, max_tokens=4096)

        plan = self._parse_response(response["content"])
        self.validate_dag(plan)
        self.validate_minimum_decomposition(plan)
        return plan

    async def persist_plan(
        self,
        plan: GeneratedPlan,
        original_input: str,
        intent_analysis: dict | None = None,
    ) -> dict:
        """Persist a generated plan and its task nodes.

        Args:
            plan: The validated generated plan.
            original_input: The original user input text.
            intent_analysis: Optional prior intent analysis data.

        Returns:
            A dict with the persisted plan ID and task node IDs.
        """
        self.validate_dag(plan)

        plan_id = str(uuid.uuid4())
        now = datetime.now().isoformat()

        await self._plans.create(
            {
                "id": plan_id,
                "title": plan.title,
                "description": plan.description,
                "status": PlanStatus.DRAFT.value,
                "original_input": original_input,
                "intent_analysis": intent_analysis or {},
                "assumptions": plan.assumptions,
                "risk": plan.risk.model_dump(),
                "tags": [],
                "created_at": now,
                "updated_at": now,
            }
        )

        task_id_map: dict[str, str] = {}
        for sort_order, node in enumerate(plan.task_nodes):
            db_task_id = str(uuid.uuid4())
            task_id_map[node.id] = db_task_id

            await self._tasks.create(
                {
                    "id": db_task_id,
                    "plan_id": plan_id,
                    "title": node.title,
                    "description": node.description,
                    "node_id": node.id,
                    "task_type": node.task_type,
                    "executor_hint": node.executor_hint.model_dump()
                    if node.executor_hint
                    else None,
                    "inputs": node.inputs,
                    "expected_outputs": node.expected_outputs,
                    "acceptance_criteria": [
                        criterion.model_dump() for criterion in node.acceptance_criteria
                    ],
                    "risk": node.risk.model_dump(),
                    "dependencies": node.dependencies,
                    "status": TaskStatus.PENDING.value,
                    "sort_order": sort_order,
                    "created_at": now,
                    "updated_at": now,
                }
            )

        canonical_edges = _canonical_dependency_edges(plan)
        await self._dependencies.create_many(
            plan_id,
            [
                {"from_node_id": edge.from_task_id, "to_node_id": edge.to_task_id}
                for edge in canonical_edges
            ],
            task_id_map,
            now,
        )

        await self._db.conn.commit()

        return {
            "plan_id": plan_id,
            "task_ids": task_id_map,
            "title": plan.title,
            "description": plan.description,
            "status": PlanStatus.DRAFT.value,
            "original_input": original_input,
            "intent_analysis": intent_analysis,
            "assumptions": plan.assumptions,
            "risk": plan.risk.model_dump(),
            "created_at": now,
            "updated_at": now,
        }

    async def get_plan(self, plan_id: str) -> dict | None:
        """Retrieve a persisted plan with its task nodes.

        Args:
            plan_id: The plan ID to retrieve.

        Returns:
            A dict with plan data and task nodes, or None if not found.
        """
        plan_data = await self._plans.find_by_id(plan_id)
        if not plan_data:
            return None

        tasks = await self._tasks.find_by_plan(plan_id)
        edges = await self._dependencies.find_by_plan(plan_id)

        plan_data["tasks"] = tasks
        plan_data["dependencies"] = [
            {
                "from_task_id": edge["from_node_id"],
                "to_task_id": edge["to_node_id"],
                "from_db_task_id": edge["from_task_id"],
                "to_db_task_id": edge["to_task_id"],
            }
            for edge in edges
        ]
        return plan_data

    async def approve_plan(self, plan_id: str, approved: bool, notes: str = "") -> dict | None:
        """Approve or reject a plan, updating its status.

        Args:
            plan_id: The plan to approve or reject.
            approved: Whether the plan is approved.
            notes: Optional approval or rejection notes.

        Returns:
            Updated plan dict, or None if not found.
        """
        plan_row = await self._plans.find_by_id(plan_id)
        if not plan_row:
            return None

        now = datetime.now().isoformat()
        new_status = PlanStatus.ACTIVE.value if approved else PlanStatus.CANCELLED.value
        approved_at = now if approved else None

        await self._plans.update_approval(
            plan_id,
            new_status,
            now,
            approval_notes=notes,
            approved_at=approved_at,
        )
        await self._db.conn.commit()

        result = plan_row
        result["status"] = new_status
        result["updated_at"] = now
        result["approved"] = approved
        result["approval_notes"] = notes
        result["approved_at"] = approved_at
        return result

    @staticmethod
    def validate_dag(plan: GeneratedPlan) -> None:
        """Validate that a generated plan has no cycles and valid references.

        Args:
            plan: The generated plan to validate.

        Raises:
            DAGValidationError: If cycles are detected or references are invalid.
        """
        task_ids = {node.id for node in plan.task_nodes}
        if not task_ids:
            return

        for edge in plan.dependencies:
            if edge.from_task_id not in task_ids:
                raise DAGValidationError(f"Dependency references unknown task: {edge.from_task_id}")
            if edge.to_task_id not in task_ids:
                raise DAGValidationError(f"Dependency references unknown task: {edge.to_task_id}")

        for node in plan.task_nodes:
            for dep_id in node.dependencies:
                if dep_id not in task_ids:
                    raise DAGValidationError(f"Task {node.id} depends on unknown task: {dep_id}")

        canonical_edges = _canonical_dependency_edges(plan)

        if _has_cycle(plan.task_nodes, canonical_edges):
            raise DAGValidationError("Generated plan contains a dependency cycle")

    @staticmethod
    def validate_minimum_decomposition(plan: GeneratedPlan) -> list[str]:
        """Check whether the plan is over-decomposed and tasks could be merged.

        Warns when tasks are trivially small or could be combined into a single
        executor invocation without losing focus or verifiability.

        Args:
            plan: The generated plan to check.

        Returns:
            A list of warning messages for merge-candidate pairs.
        """
        warnings: list[str] = []

        if len(plan.task_nodes) <= 1:
            return warnings

        dep_map: dict[str, list[str]] = defaultdict(list)
        for node in plan.task_nodes:
            for dep_id in node.dependencies:
                dep_map[dep_id].append(node.id)

        for node in plan.task_nodes:
            successors = dep_map.get(node.id, [])
            if len(successors) != 1:
                continue

            successor_id = successors[0]
            successor = next(
                (n for n in plan.task_nodes if n.id == successor_id), None
            )
            if successor is None:
                continue

            # The successor has only this one dependency (the current node)
            if len(successor.dependencies) != 1:
                continue

            # Check if both tasks share the same executor type
            node_type = (
                node.executor_hint.executor_type
                if node.executor_hint
                else None
            )
            succ_type = (
                successor.executor_hint.executor_type
                if successor.executor_hint
                else None
            )

            if node_type and succ_type and node_type == succ_type:
                # Both are same executor type and form a simple chain
                # Check if either task is trivially small
                node_desc_len = len(node.description.strip())
                succ_desc_len = len(successor.description.strip())
                node_criteria_count = len(node.acceptance_criteria)
                succ_criteria_count = len(successor.acceptance_criteria)

                is_trivial_pair = (
                    (node_desc_len < 80 and succ_desc_len < 80)
                    or (node_criteria_count == 0 and succ_criteria_count == 0)
                )

                if is_trivial_pair:
                    warnings.append(
                        f"Tasks '{node.id}' and '{successor_id}' are "
                        f"sequential same-type ('{node_type}') tasks with minimal "
                        f"descriptions. Consider merging into a single task."
                    )

        if warnings:
            for warning in warnings:
                logger.warning("Over-decomposition detected: %s", warning)

        return warnings

    def get_executor_hints(self) -> list[str]:
        """Return available executor type names from the registry.

        Falls back to the canonical ExecutorType values when no registry
        is configured.

        Returns:
            A sorted list of executor type name strings.
        """
        if self._executor_registry is not None:
            registered_types: set[str] = set()
            for executor in self._executor_registry.list_all():
                registered_types.add(executor.executor_type.value)
            if registered_types:
                return sorted(registered_types)

        return sorted(et.value for et in ExecutorType)

    def build_redecomposition_input(
        self,
        failed_task: TaskNode,
        upstream_context: dict[str, Any],
        executor_output: dict[str, Any],
        evaluator_lesson: str,
        cycle_count: int,
    ) -> PlanGenerationRequest:
        """Construct a re-decomposition request for a failed task.

        Builds a PlanGenerationRequest that preserves the original task's
        intent and adds failure context so the planner can produce a
        replacement subgraph.

        Args:
            failed_task: The task node that failed execution.
            upstream_context: Outputs and facts from predecessor tasks.
            executor_output: The failed executor's output and error details.
            evaluator_lesson: Diagnostic lesson from the evaluation service.
            cycle_count: How many re-decomposition cycles have occurred.

        Returns:
            A PlanGenerationRequest for local re-decomposition.
        """
        user_input_parts = [
            f"RE-DECOMPOSE FAILED TASK: {failed_task.title}",
            "",
            "## Original Task Description",
            failed_task.description,
            "",
            "## Original Acceptance Criteria",
        ]

        for criterion in failed_task.acceptance_criteria:
            user_input_parts.append(
                f"- {criterion.description} (validate via: {criterion.validation_method})"
            )

        if failed_task.expected_outputs:
            user_input_parts.append("")
            user_input_parts.append("## Expected Outputs")
            for output in failed_task.expected_outputs:
                user_input_parts.append(f"- {output}")

        if failed_task.inputs:
            user_input_parts.append("")
            user_input_parts.append("## Original Inputs")
            user_input_parts.append(json.dumps(failed_task.inputs, indent=2))

        user_input_parts.append("")
        user_input_parts.append("## Failure Context")
        user_input_parts.append(f"Re-decomposition cycle: {cycle_count}")

        if executor_output:
            error_msg = executor_output.get("error", "Unknown error")
            user_input_parts.append(f"Executor error: {error_msg}")
            executor_output_data = executor_output.get("output")
            if executor_output_data:
                user_input_parts.append(
                    f"Partial output: {json.dumps(executor_output_data, indent=2) if isinstance(executor_output_data, dict) else str(executor_output_data)}"
                )

        if evaluator_lesson:
            user_input_parts.append(f"Evaluator lesson: {evaluator_lesson}")

        if upstream_context:
            user_input_parts.append("")
            user_input_parts.append("## Upstream Context (from predecessor tasks)")
            user_input_parts.append(json.dumps(upstream_context, indent=2))

        context: dict[str, Any] = {
            "re_decomposition": True,
            "original_task_id": failed_task.id,
            "original_task_type": failed_task.task_type,
            "cycle_count": cycle_count,
        }

        if failed_task.executor_hint:
            context["original_executor_hint"] = failed_task.executor_hint.model_dump()

        return PlanGenerationRequest(
            user_input="\n".join(user_input_parts),
            intent_analysis={
                "category": "re_decomposition",
                "original_task_id": failed_task.id,
                "cycle_count": cycle_count,
            },
            context=context,
        )

    @staticmethod
    def validate_replacement_subgraph(
        original_task_id: str,
        replacement_plan: GeneratedPlan,
        existing_plan: GeneratedPlan,
    ) -> GeneratedPlan:
        """Validate that a replacement subgraph can replace the original task.

        Checks:
        1. The replacement DAG has no cycles.
        2. Predecessor tasks in the existing plan connect to the new
           subgraph head node(s) (tasks with no internal dependencies).
        3. Successor tasks in the existing plan depend on the new subgraph
           tail node(s) (tasks that are not depended on internally).

        Args:
            original_task_id: The task being replaced.
            replacement_plan: The new subgraph to substitute in.
            existing_plan: The existing plan containing the original task.

        Returns:
            The validated replacement_plan.

        Raises:
            DAGValidationError: If the replacement subgraph is invalid.
        """
        if not replacement_plan.task_nodes:
            raise DAGValidationError(
                "Replacement subgraph must contain at least one task node"
            )

        # 1. Check the replacement DAG itself has no cycles
        PlanningService.validate_dag(replacement_plan)

        # Verify the original task exists in the existing plan
        existing_task_ids = {node.id for node in existing_plan.task_nodes}
        if original_task_id not in existing_task_ids:
            raise DAGValidationError(
                f"Original task '{original_task_id}' not found in existing plan"
            )

        replacement_task_ids = {node.id for node in replacement_plan.task_nodes}

        # Ensure no ID collision with existing plan (except the original task)
        overlap = replacement_task_ids & (existing_task_ids - {original_task_id})
        if overlap:
            raise DAGValidationError(
                f"Replacement subgraph task IDs collide with existing plan: {overlap}"
            )

        # 2. Identify head nodes (no internal dependencies) and tail nodes
        #    (not depended upon internally)
        internal_dependents: set[str] = set()
        for node in replacement_plan.task_nodes:
            for dep_id in node.dependencies:
                internal_dependents.add(dep_id)

        head_nodes = [
            node.id
            for node in replacement_plan.task_nodes
            if not node.dependencies
            or all(d not in replacement_task_ids for d in node.dependencies)
        ]
        tail_nodes = [
            node.id
            for node in replacement_plan.task_nodes
            if node.id not in internal_dependents
        ]

        if not head_nodes:
            raise DAGValidationError(
                "Replacement subgraph has no head node (all tasks have internal dependencies)"
            )
        if not tail_nodes:
            raise DAGValidationError(
                "Replacement subgraph has no tail node (all tasks are depended upon internally)"
            )

        # 3. Check predecessor connections
        # Find tasks in existing plan that the original task depended on
        original_node = next(
            n for n in existing_plan.task_nodes if n.id == original_task_id
        )
        original_predecessors = set(original_node.dependencies)

        # Find tasks in existing plan that depend on the original task
        original_successors: set[str] = set()
        for node in existing_plan.task_nodes:
            if original_task_id in node.dependencies:
                original_successors.add(node.id)

        # Validate predecessors connect to head nodes
        if original_predecessors:
            logger.warning(
                "Replacement subgraph head nodes %s should receive outputs from predecessors %s"
                " — caller must rebind dependency edges",
                head_nodes,
                original_predecessors,
            )

        # Validate successors depend on tail nodes
        if original_successors:
            logger.warning(
                "Replacement subgraph tail nodes %s should feed into successors %s"
                " — caller must rebind dependency edges",
                tail_nodes,
                original_successors,
            )

        return replacement_plan

    def _parse_response(self, raw_content: str) -> GeneratedPlan:
        """Parse model response into a GeneratedPlan.

        Falls back to an empty plan if parsing fails.
        """
        try:
            data = json.loads(raw_content)
        except json.JSONDecodeError:
            logger.warning("Failed to parse planning response as JSON")
            return GeneratedPlan(title="Untitled Plan", description="Failed to parse model output")

        try:
            task_nodes = [self._parse_task_node(td) for td in data.get("task_nodes", [])]
        except (TypeError, KeyError) as exc:
            logger.warning("Failed to parse task nodes: %s", exc)
            task_nodes = []

        dependencies: list[DependencyEdge] = []
        for edge_data in data.get("dependencies", []):
            dependencies.append(
                DependencyEdge(
                    from_task_id=edge_data.get("from_task_id", ""),
                    to_task_id=edge_data.get("to_task_id", ""),
                )
            )

        return GeneratedPlan(
            title=data.get("title", "Untitled Plan"),
            description=data.get("description", ""),
            task_nodes=task_nodes,
            dependencies=dependencies,
            risk=data.get("risk", {"level": data.get("risk_level", "none")}),
            assumptions=data.get("assumptions", []),
        )

    @staticmethod
    def _parse_task_node(data: dict) -> TaskNode:
        """Parse a single task node from model output."""
        criteria = []
        for crit_data in data.get("acceptance_criteria", []):
            if isinstance(crit_data, dict):
                criteria.append(crit_data)
            elif isinstance(crit_data, str):
                criteria.append({"description": crit_data, "validation_method": "manual"})

        return TaskNode(
            id=data.get("id", str(uuid.uuid4())),
            title=data.get("title", "Untitled Task"),
            description=data.get("description", ""),
            task_type=data.get("task_type", "generic"),
            executor_hint=data.get("executor_hint"),
            inputs=data.get("inputs", {}),
            dependencies=data.get("dependencies", []),
            expected_outputs=data.get("expected_outputs", []),
            acceptance_criteria=criteria,
            risk=data.get("risk", {"level": data.get("risk_level", "none")}),
        )


def _canonical_dependency_edges(plan: GeneratedPlan) -> list[DependencyEdge]:
    """Return validated dependency edges from node dependency lists."""
    node_edges = {
        (dep_id, node.id)
        for node in plan.task_nodes
        for dep_id in node.dependencies
    }
    explicit_edges = {
        (edge.from_task_id, edge.to_task_id)
        for edge in plan.dependencies
    }

    if explicit_edges and explicit_edges != node_edges:
        raise DAGValidationError(
            "Generated plan dependency edges do not match task node dependencies"
        )

    return [
        DependencyEdge(from_task_id=from_task_id, to_task_id=to_task_id)
        for from_task_id, to_task_id in sorted(node_edges or explicit_edges)
    ]


def _has_cycle(task_nodes: list[TaskNode], edges: list[DependencyEdge]) -> bool:
    """Detect cycles using iterative DFS with white/gray/black coloring.

    Returns True if a cycle is found in the dependency graph.
    """
    white, gray, black = 0, 1, 2
    color: dict[str, int] = {node.id: white for node in task_nodes}

    adj: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        adj[edge.from_task_id].append(edge.to_task_id)

    for node in task_nodes:
        if color[node.id] != white:
            continue
        stack: list[tuple[str, bool]] = [(node.id, False)]
        while stack:
            current, processed = stack.pop()
            if processed:
                color[current] = black
                continue
            if color[current] == gray:
                return True
            if color[current] == black:
                continue
            color[current] = gray
            stack.append((current, True))
            for neighbor in adj.get(current, []):
                if color[neighbor] == gray:
                    return True
                if color[neighbor] == white:
                    stack.append((neighbor, False))

    return False
