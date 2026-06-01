"""Unit tests for planner enhancements: information preservation, executor-aware hints,
minimum decomposition, and replacement subgraph validation."""

import pytest
from deeptasks.core.planning_service import PlanningService, DAGValidationError, _PLANNING_SYSTEM_PROMPT
from deeptasks.schemas.planning import (
    GeneratedPlan,
    TaskNode,
    DependencyEdge,
    ExecutorHint,
    PlanGenerationRequest,
)
from deeptasks.schemas.executor import ExecutorMetadata, ExecutorType
from deeptasks.core.executor_registry import ExecutorRegistry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_node(
    node_id: str,
    title: str = "",
    description: str = "",
    dependencies: list[str] | None = None,
    executor_hint: ExecutorHint | None = None,
    acceptance_criteria: list | None = None,
    expected_outputs: list[str] | None = None,
) -> TaskNode:
    """Build a TaskNode with sensible defaults for tests."""
    return TaskNode(
        id=node_id,
        title=title or f"Task {node_id}",
        description=description,
        dependencies=dependencies or [],
        executor_hint=executor_hint,
        acceptance_criteria=acceptance_criteria or [],
        expected_outputs=expected_outputs or [],
    )


def _make_plan(
    nodes: list[TaskNode],
    edges: list[DependencyEdge] | None = None,
) -> GeneratedPlan:
    """Build a GeneratedPlan from nodes and optional explicit edges."""
    if edges is None:
        edges = []
        for node in nodes:
            for dep_id in node.dependencies:
                edges.append(DependencyEdge(from_task_id=dep_id, to_task_id=node.id))
    return GeneratedPlan(title="Test Plan", task_nodes=nodes, dependencies=edges)


# ---------------------------------------------------------------------------
# 1. Information-preserving decomposition
# ---------------------------------------------------------------------------

class TestInformationPreservationInPrompt:
    """Verify that the planning system prompt contains information-preservation
    instructions so the model is instructed to carry forward all user context."""

    def test_prompt_contains_preservation_section_header(self) -> None:
        assert "Information Preservation" in _PLANNING_SYSTEM_PROMPT

    def test_prompt_instructs_full_fidelity(self) -> None:
        assert "full fidelity" in _PLANNING_SYSTEM_PROMPT

    def test_prompt_mentions_intent_and_goals(self) -> None:
        assert "intent and goals" in _PLANNING_SYSTEM_PROMPT

    def test_prompt_mentions_data_values(self) -> None:
        assert "data values" in _PLANNING_SYSTEM_PROMPT.lower()

    def test_prompt_mentions_formulas(self) -> None:
        assert "formulas" in _PLANNING_SYSTEM_PROMPT.lower()

    def test_prompt_warns_against_summarizing(self) -> None:
        assert "Do NOT summarize" in _PLANNING_SYSTEM_PROMPT

    def test_prompt_warns_against_paraphrasing(self) -> None:
        assert "Do NOT summarize" in _PLANNING_SYSTEM_PROMPT
        assert "paraphrase" in _PLANNING_SYSTEM_PROMPT

    def test_prompt_requires_self_contained_tasks(self) -> None:
        assert "without referring" in _PLANNING_SYSTEM_PROMPT
        assert "back to the original request" in _PLANNING_SYSTEM_PROMPT


class TestReDecompositionPreservesOriginalTask:
    """Verify build_redecomposition_input carries forward the original task details."""

    def setup_method(self) -> None:
        self.service = PlanningService(db=None)

    def test_redecomposition_input_contains_original_title(self) -> None:
        failed_task = _make_node("t1", title="Build Data Pipeline")
        request = self.service.build_redecomposition_input(
            failed_task=failed_task,
            upstream_context={},
            executor_output={},
            evaluator_lesson="timeout",
            cycle_count=1,
        )
        assert "Build Data Pipeline" in request.user_input

    def test_redecomposition_input_contains_original_description(self) -> None:
        failed_task = _make_node(
            "t1", description="Ingest CSV files from /data/raw and normalize schemas."
        )
        request = self.service.build_redecomposition_input(
            failed_task=failed_task,
            upstream_context={},
            executor_output={},
            evaluator_lesson="",
            cycle_count=1,
        )
        assert "Ingest CSV files from /data/raw" in request.user_input

    def test_redecomposition_input_contains_acceptance_criteria(self) -> None:
        from deeptasks.schemas.planning import AcceptanceCriteria

        failed_task = _make_node(
            "t1",
            acceptance_criteria=[
                AcceptanceCriteria(
                    description="All rows ingested", validation_method="automated"
                )
            ],
        )
        request = self.service.build_redecomposition_input(
            failed_task=failed_task,
            upstream_context={},
            executor_output={},
            evaluator_lesson="",
            cycle_count=1,
        )
        assert "All rows ingested" in request.user_input
        assert "automated" in request.user_input

    def test_redecomposition_input_includes_upstream_context(self) -> None:
        failed_task = _make_node("t1")
        upstream = {"step_a": {"output": "42 rows processed"}}
        request = self.service.build_redecomposition_input(
            failed_task=failed_task,
            upstream_context=upstream,
            executor_output={},
            evaluator_lesson="",
            cycle_count=1,
        )
        assert "Upstream Context" in request.user_input
        assert "42 rows processed" in request.user_input

    def test_redecomposition_input_includes_executor_error(self) -> None:
        failed_task = _make_node("t1")
        executor_output = {"error": "Memory limit exceeded", "output": "partial data"}
        request = self.service.build_redecomposition_input(
            failed_task=failed_task,
            upstream_context={},
            executor_output=executor_output,
            evaluator_lesson="Task too large",
            cycle_count=2,
        )
        assert "Memory limit exceeded" in request.user_input
        assert "partial data" in request.user_input

    def test_redecomposition_input_includes_evaluator_lesson(self) -> None:
        failed_task = _make_node("t1")
        request = self.service.build_redecomposition_input(
            failed_task=failed_task,
            upstream_context={},
            executor_output={},
            evaluator_lesson="Dataset exceeds 1M rows; split into batches",
            cycle_count=1,
        )
        assert "Dataset exceeds 1M rows" in request.user_input

    def test_redecomposition_context_marks_re_decomposition(self) -> None:
        failed_task = _make_node("t1")
        request = self.service.build_redecomposition_input(
            failed_task=failed_task,
            upstream_context={},
            executor_output={},
            evaluator_lesson="",
            cycle_count=3,
        )
        assert request.context.get("re_decomposition") is True
        assert request.context.get("original_task_id") == "t1"
        assert request.context.get("cycle_count") == 3

    def test_redecomposition_context_preserves_executor_hint(self) -> None:
        hint = ExecutorHint(executor_type="deep_agent", reason="Multi-step")
        failed_task = _make_node("t1", executor_hint=hint)
        request = self.service.build_redecomposition_input(
            failed_task=failed_task,
            upstream_context={},
            executor_output={},
            evaluator_lesson="",
            cycle_count=1,
        )
        assert request.context["original_executor_hint"]["executor_type"] == "deep_agent"


# ---------------------------------------------------------------------------
# 2. Executor-aware hints
# ---------------------------------------------------------------------------

class TestExecutorAwareHints:
    """Verify that get_executor_hints reflects the registered executor types
    and that those hints appear in the planning system prompt."""

    def test_default_hints_include_all_executor_types(self) -> None:
        service = PlanningService(db=None, executor_registry=None)
        hints = service.get_executor_hints()
        assert "tool" in hints
        assert "mcp" in hints
        assert "skill" in hints
        assert "llm" in hints
        assert "deep_agent" in hints

    def test_default_hints_are_sorted(self) -> None:
        service = PlanningService(db=None, executor_registry=None)
        hints = service.get_executor_hints()
        assert hints == sorted(hints)

    def test_registry_overrides_default_types(self) -> None:
        registry = ExecutorRegistry()
        registry.register(ExecutorMetadata(
            executor_type=ExecutorType.LLM, name="gpt-4o"
        ))
        registry.register(ExecutorMetadata(
            executor_type=ExecutorType.TOOL, name="shell"
        ))
        service = PlanningService(db=None, executor_registry=registry)
        hints = service.get_executor_hints()
        assert hints == ["llm", "tool"]

    def test_prompt_template_accepts_executor_types(self) -> None:
        service = PlanningService(db=None, executor_registry=None)
        hints = service.get_executor_hints()
        formatted = _PLANNING_SYSTEM_PROMPT.format(
            executor_types=", ".join(hints)
        )
        for hint in hints:
            assert hint in formatted

    def test_prompt_includes_executor_hint_guidelines(self) -> None:
        assert "executor_hint" in _PLANNING_SYSTEM_PROMPT
        assert "deep_agent" in _PLANNING_SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# 3. Minimum necessary task count (validate_minimum_decomposition)
# ---------------------------------------------------------------------------

class TestValidateMinimumDecomposition:
    """Verify over-decomposition warnings for trivial same-type sequential tasks."""

    def test_single_task_plan_produces_no_warnings(self) -> None:
        plan = _make_plan([_make_node("t1")])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert warnings == []

    def test_independent_tasks_no_warnings(self) -> None:
        plan = _make_plan([
            _make_node("t1", executor_hint=ExecutorHint(executor_type="llm")),
            _make_node("t2", executor_hint=ExecutorHint(executor_type="llm")),
        ])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert warnings == []

    def test_sequential_same_type_trivial_pair_warns(self) -> None:
        """Two sequential same-type tasks with short descriptions should warn."""
        plan = _make_plan([
            _make_node(
                "t1",
                description="Read file",
                executor_hint=ExecutorHint(executor_type="tool"),
            ),
            _make_node(
                "t2",
                description="Write output",
                dependencies=["t1"],
                executor_hint=ExecutorHint(executor_type="tool"),
            ),
        ])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert len(warnings) == 1
        assert "t1" in warnings[0]
        assert "t2" in warnings[0]
        assert "tool" in warnings[0]

    def test_sequential_same_type_no_criteria_warns(self) -> None:
        """Tasks with no acceptance criteria and same executor type should warn."""
        plan = _make_plan([
            _make_node(
                "t1",
                description="A" * 100,  # long enough to not trigger description check
                executor_hint=ExecutorHint(executor_type="llm"),
            ),
            _make_node(
                "t2",
                description="B" * 100,
                dependencies=["t1"],
                executor_hint=ExecutorHint(executor_type="llm"),
            ),
        ])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert len(warnings) == 1
        assert "Consider merging" in warnings[0]

    def test_different_executor_types_no_warning(self) -> None:
        """Sequential tasks with different executor types should not warn."""
        plan = _make_plan([
            _make_node(
                "t1",
                description="Do thing",
                executor_hint=ExecutorHint(executor_type="tool"),
            ),
            _make_node(
                "t2",
                description="Analyze result",
                dependencies=["t1"],
                executor_hint=ExecutorHint(executor_type="llm"),
            ),
        ])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert warnings == []

    def test_fan_out_no_warning(self) -> None:
        """A task with multiple successors should not be flagged."""
        plan = _make_plan([
            _make_node(
                "t1",
                description="Short",
                executor_hint=ExecutorHint(executor_type="llm"),
            ),
            _make_node(
                "t2",
                description="Short",
                dependencies=["t1"],
                executor_hint=ExecutorHint(executor_type="llm"),
            ),
            _make_node(
                "t3",
                description="Short",
                dependencies=["t1"],
                executor_hint=ExecutorHint(executor_type="llm"),
            ),
        ])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert warnings == []

    def test_multi_dependency_successor_no_warning(self) -> None:
        """A successor with more than one dependency should not be flagged."""
        plan = _make_plan([
            _make_node("t1", executor_hint=ExecutorHint(executor_type="llm")),
            _make_node("t2", executor_hint=ExecutorHint(executor_type="llm")),
            _make_node(
                "t3",
                dependencies=["t1", "t2"],
                description="Short",
                executor_hint=ExecutorHint(executor_type="llm"),
            ),
        ])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert warnings == []

    def test_rich_descriptions_and_criteria_no_warning(self) -> None:
        """Sequential same-type tasks with rich descriptions and criteria should not warn."""
        long_desc = "This is a sufficiently detailed task description " * 5
        from deeptasks.schemas.planning import AcceptanceCriteria
        criteria = [AcceptanceCriteria(description="Output is valid", validation_method="automated")]
        plan = _make_plan([
            _make_node(
                "t1",
                description=long_desc,
                executor_hint=ExecutorHint(executor_type="llm"),
                acceptance_criteria=criteria,
            ),
            _make_node(
                "t2",
                description=long_desc,
                dependencies=["t1"],
                executor_hint=ExecutorHint(executor_type="llm"),
                acceptance_criteria=criteria,
            ),
        ])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert warnings == []

    def test_no_executor_hint_no_warning(self) -> None:
        """Tasks without executor hints should not be flagged for same-type merge."""
        plan = _make_plan([
            _make_node("t1", description="Short"),
            _make_node("t2", description="Short", dependencies=["t1"]),
        ])
        warnings = PlanningService.validate_minimum_decomposition(plan)
        assert warnings == []


# ---------------------------------------------------------------------------
# 4. Invalid replacement DAG rejection (validate_replacement_subgraph)
# ---------------------------------------------------------------------------

class TestValidateReplacementSubgraph:
    """Verify that validate_replacement_subgraph rejects invalid replacement DAGs."""

    def _existing_plan(self) -> GeneratedPlan:
        """Build a linear existing plan: A -> B -> C."""
        return _make_plan([
            _make_node("A", description="First task"),
            _make_node("B", description="Middle task", dependencies=["A"]),
            _make_node("C", description="Last task", dependencies=["B"]),
        ])

    def test_valid_single_node_replacement(self) -> None:
        """Replacing B with a single node should succeed."""
        existing = self._existing_plan()
        replacement = _make_plan([
            _make_node("B1", description="Replacement for B"),
        ])
        result = PlanningService.validate_replacement_subgraph(
            "B", replacement, existing
        )
        assert result is replacement

    def test_valid_chain_replacement(self) -> None:
        """Replacing B with B1 -> B2 chain should succeed."""
        existing = self._existing_plan()
        replacement = _make_plan([
            _make_node("B1", description="Part 1"),
            _make_node("B2", description="Part 2", dependencies=["B1"]),
        ])
        result = PlanningService.validate_replacement_subgraph(
            "B", replacement, existing
        )
        assert result is replacement

    def test_empty_replacement_raises(self) -> None:
        """An empty replacement plan must be rejected."""
        existing = self._existing_plan()
        replacement = _make_plan([])
        with pytest.raises(DAGValidationError, match="at least one task node"):
            PlanningService.validate_replacement_subgraph(
                "B", replacement, existing
            )

    def test_cyclic_replacement_raises(self) -> None:
        """A replacement DAG with a cycle must be rejected."""
        existing = self._existing_plan()
        replacement = _make_plan(
            [
                _make_node("B1", dependencies=["B2"]),
                _make_node("B2", dependencies=["B1"]),
            ],
            edges=[
                DependencyEdge(from_task_id="B1", to_task_id="B2"),
                DependencyEdge(from_task_id="B2", to_task_id="B1"),
            ],
        )
        with pytest.raises(DAGValidationError, match="cycle"):
            PlanningService.validate_replacement_subgraph(
                "B", replacement, existing
            )

    def test_unknown_original_task_raises(self) -> None:
        """Referencing a task not in the existing plan must be rejected."""
        existing = self._existing_plan()
        replacement = _make_plan([_make_node("X1")])
        with pytest.raises(DAGValidationError, match="not found in existing plan"):
            PlanningService.validate_replacement_subgraph(
                "Z_missing", replacement, existing
            )

    def test_id_collision_with_existing_raises(self) -> None:
        """Replacement nodes colliding with other existing tasks must be rejected."""
        existing = self._existing_plan()
        replacement = _make_plan([_make_node("A")])  # collides with existing task A
        with pytest.raises(DAGValidationError, match="collide"):
            PlanningService.validate_replacement_subgraph(
                "B", replacement, existing
            )

    def test_replacement_keeps_original_id(self) -> None:
        """Replacement node can reuse the original task ID without collision error."""
        existing = self._existing_plan()
        replacement = _make_plan([_make_node("B", description="New B")])
        result = PlanningService.validate_replacement_subgraph(
            "B", replacement, existing
        )
        assert result.task_nodes[0].id == "B"

    def test_diamond_replacement_succeeds(self) -> None:
        """Replacing B with B1 -> (B2, B3) -> B4 diamond is valid."""
        existing = self._existing_plan()
        replacement = _make_plan([
            _make_node("B1"),
            _make_node("B2", dependencies=["B1"]),
            _make_node("B3", dependencies=["B1"]),
            _make_node("B4", dependencies=["B2", "B3"]),
        ])
        result = PlanningService.validate_replacement_subgraph(
            "B", replacement, existing
        )
        assert result is replacement
        assert len(result.task_nodes) == 4

    def test_replacement_with_unknown_dep_raises(self) -> None:
        """A replacement node depending on a non-existent node raises DAGValidationError."""
        existing = self._existing_plan()
        replacement = _make_plan([
            _make_node("B1", dependencies=["nonexistent"]),
        ])
        with pytest.raises(DAGValidationError):
            PlanningService.validate_replacement_subgraph(
                "B", replacement, existing
            )
