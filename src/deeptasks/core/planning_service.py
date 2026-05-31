"""Task planning service — model-backed DAG generation and validation.

Uses a chat model to generate task plans as directed acyclic graphs, with
cycle detection, dependency validation, and persistence through repositories.
"""

import json
import logging
import uuid
from collections import defaultdict
from datetime import datetime

from deeptasks.integrations.factory import ModelProviderFactory
from deeptasks.integrations.providers import ChatMessage
from deeptasks.schemas.enums import PlanStatus, TaskStatus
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

_PLANNING_SYSTEM_PROMPT = """You are a task planning system. Given a user request, generate a task plan as a JSON object with:
- "title": a concise plan title
- "description": a brief plan overview
- "task_nodes": list of task objects, each with:
  - "id": a short unique identifier (e.g., "task_1", "task_2")
  - "title": human-readable task title
  - "description": detailed task description
  - "task_type": type classification (e.g., "research", "implementation", "testing", "review")
  - "dependencies": list of task IDs this depends on
  - "expected_outputs": list of expected output descriptions
  - "acceptance_criteria": list of objects with "description" and "validation_method"
- "dependencies": list of edges with "from_task_id" and "to_task_id"
- "assumptions": list of assumptions made
- "risk_level": one of "none", "low", "medium", "high", "critical"

Keep tasks small, focused, and independently verifiable. Return ONLY valid JSON."""


class DAGValidationError(Exception):
    """Raised when a generated DAG contains cycles or invalid references."""

    pass


class PlanningService:
    """Service for generating and validating task plan DAGs."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._plans = PlanRepository(db)
        self._tasks = TaskRepository(db)
        self._dependencies = TaskDependencyRepository(db)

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

        context_parts = [f"User request: {request.user_input}"]
        if request.intent_analysis:
            context_parts.append(f"Intent analysis: {json.dumps(request.intent_analysis)}")
        if request.context:
            context_parts.append(f"Additional context: {json.dumps(request.context)}")

        messages = [
            ChatMessage(role="system", content=_PLANNING_SYSTEM_PROMPT),
            ChatMessage(role="user", content="\n".join(context_parts)),
        ]
        response = await model.chat(messages, temperature=0.4, max_tokens=4096)

        plan = self._parse_response(response["content"])
        self.validate_dag(plan)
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
