"""Tests for DAG validation and cycle rejection.

Covers Task 4.2: DAG validation including cycle detection, invalid reference
rejection, empty plan handling, and complex graph topologies.
"""

import pytest

from deeptasks.core.planning_service import DAGValidationError, PlanningService, _has_cycle
from deeptasks.schemas.planning import DependencyEdge, GeneratedPlan, TaskNode
from deeptasks.storage.database import Database


def _make_node(node_id: str, deps: list[str] | None = None) -> TaskNode:
    """Helper to create a TaskNode with given ID and dependencies."""
    return TaskNode(
        id=node_id,
        title=f"Task {node_id}",
        description=f"Description for {node_id}",
        dependencies=deps or [],
    )


class TestCycleDetection:
    """Tests for the _has_cycle helper function."""

    def test_empty_graph_no_cycle(self) -> None:
        assert _has_cycle([], []) is False

    def test_single_node_no_cycle(self) -> None:
        nodes = [_make_node("a")]
        assert _has_cycle(nodes, []) is False

    def test_two_nodes_linear_no_cycle(self) -> None:
        nodes = [_make_node("a"), _make_node("b", ["a"])]
        edges = [DependencyEdge(from_task_id="a", to_task_id="b")]
        assert _has_cycle(nodes, edges) is False

    def test_simple_cycle_detected(self) -> None:
        nodes = [_make_node("a", ["b"]), _make_node("b", ["a"])]
        edges = [
            DependencyEdge(from_task_id="a", to_task_id="b"),
            DependencyEdge(from_task_id="b", to_task_id="a"),
        ]
        assert _has_cycle(nodes, edges) is True

    def test_three_node_cycle_detected(self) -> None:
        nodes = [
            _make_node("a", ["c"]),
            _make_node("b", ["a"]),
            _make_node("c", ["b"]),
        ]
        edges = [
            DependencyEdge(from_task_id="a", to_task_id="b"),
            DependencyEdge(from_task_id="b", to_task_id="c"),
            DependencyEdge(from_task_id="c", to_task_id="a"),
        ]
        assert _has_cycle(nodes, edges) is True

    def test_diamond_no_cycle(self) -> None:
        nodes = [
            _make_node("a"),
            _make_node("b", ["a"]),
            _make_node("c", ["a"]),
            _make_node("d", ["b", "c"]),
        ]
        edges = [
            DependencyEdge(from_task_id="a", to_task_id="b"),
            DependencyEdge(from_task_id="a", to_task_id="c"),
            DependencyEdge(from_task_id="b", to_task_id="d"),
            DependencyEdge(from_task_id="c", to_task_id="d"),
        ]
        assert _has_cycle(nodes, edges) is False

    def test_self_loop_detected(self) -> None:
        nodes = [_make_node("a", ["a"])]
        edges = [DependencyEdge(from_task_id="a", to_task_id="a")]
        assert _has_cycle(nodes, edges) is True

    def test_disconnected_graphs_no_cycle(self) -> None:
        nodes = [_make_node("a"), _make_node("b"), _make_node("c")]
        assert _has_cycle(nodes, []) is False

    def test_complex_dag_no_cycle(self) -> None:
        nodes = [
            _make_node("t1"),
            _make_node("t2", ["t1"]),
            _make_node("t3", ["t1"]),
            _make_node("t4", ["t2"]),
            _make_node("t5", ["t2", "t3"]),
            _make_node("t6", ["t4", "t5"]),
        ]
        edges = [
            DependencyEdge(from_task_id="t1", to_task_id="t2"),
            DependencyEdge(from_task_id="t1", to_task_id="t3"),
            DependencyEdge(from_task_id="t2", to_task_id="t4"),
            DependencyEdge(from_task_id="t2", to_task_id="t5"),
            DependencyEdge(from_task_id="t3", to_task_id="t5"),
            DependencyEdge(from_task_id="t4", to_task_id="t6"),
            DependencyEdge(from_task_id="t5", to_task_id="t6"),
        ]
        assert _has_cycle(nodes, edges) is False


class TestDAGValidation:
    """Tests for PlanningService.validate_dag method."""

    def test_valid_plan_passes(self) -> None:
        plan = GeneratedPlan(
            title="Test Plan",
            task_nodes=[_make_node("a"), _make_node("b", ["a"])],
            dependencies=[DependencyEdge(from_task_id="a", to_task_id="b")],
        )
        # Should not raise
        PlanningService.validate_dag(plan)

    def test_empty_plan_passes(self) -> None:
        plan = GeneratedPlan(title="Empty Plan", task_nodes=[])
        PlanningService.validate_dag(plan)

    def test_cycle_raises_error(self) -> None:
        plan = GeneratedPlan(
            title="Cyclic Plan",
            task_nodes=[_make_node("a", ["b"]), _make_node("b", ["a"])],
            dependencies=[
                DependencyEdge(from_task_id="a", to_task_id="b"),
                DependencyEdge(from_task_id="b", to_task_id="a"),
            ],
        )
        with pytest.raises(DAGValidationError, match="cycle"):
            PlanningService.validate_dag(plan)

    def test_unknown_task_in_edge_raises(self) -> None:
        plan = GeneratedPlan(
            title="Bad Edge",
            task_nodes=[_make_node("a")],
            dependencies=[DependencyEdge(from_task_id="a", to_task_id="nonexistent")],
        )
        with pytest.raises(DAGValidationError, match="unknown task"):
            PlanningService.validate_dag(plan)

    def test_unknown_task_in_dependencies_raises(self) -> None:
        plan = GeneratedPlan(
            title="Bad Dependency",
            task_nodes=[_make_node("a", ["nonexistent"])],
            dependencies=[],
        )
        with pytest.raises(DAGValidationError, match="unknown task"):
            PlanningService.validate_dag(plan)

    def test_valid_diamond_passes(self) -> None:
        plan = GeneratedPlan(
            title="Diamond Plan",
            task_nodes=[
                _make_node("a"),
                _make_node("b", ["a"]),
                _make_node("c", ["a"]),
                _make_node("d", ["b", "c"]),
            ],
            dependencies=[
                DependencyEdge(from_task_id="a", to_task_id="b"),
                DependencyEdge(from_task_id="a", to_task_id="c"),
                DependencyEdge(from_task_id="b", to_task_id="d"),
                DependencyEdge(from_task_id="c", to_task_id="d"),
            ],
        )
        PlanningService.validate_dag(plan)

    def test_self_loop_raises(self) -> None:
        plan = GeneratedPlan(
            title="Self Loop",
            task_nodes=[_make_node("a", ["a"])],
            dependencies=[DependencyEdge(from_task_id="a", to_task_id="a")],
        )
        with pytest.raises(DAGValidationError, match="cycle"):
            PlanningService.validate_dag(plan)


class TestPlanningServicePersistence:
    """Tests for plan persistence through the database."""

    async def test_persist_and_retrieve_plan(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = PlanningService(db)

            plan = GeneratedPlan(
                title="Test Plan",
                description="A test plan",
                task_nodes=[
                    _make_node("t1"),
                    _make_node("t2", ["t1"]),
                ],
                dependencies=[DependencyEdge(from_task_id="t1", to_task_id="t2")],
            )

            result = await svc.persist_plan(plan, original_input="test input")
            assert "plan_id" in result
            assert result["title"] == "Test Plan"
            assert result["status"] == "draft"

            retrieved = await svc.get_plan(result["plan_id"])
            assert retrieved is not None
            assert retrieved["title"] == "Test Plan"
            assert len(retrieved["tasks"]) == 2
        finally:
            await db.close()

    async def test_approve_plan(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = PlanningService(db)

            plan = GeneratedPlan(
                title="Approve Test",
                task_nodes=[_make_node("a")],
            )
            result = await svc.persist_plan(plan, original_input="test")
            plan_id = result["plan_id"]

            approved = await svc.approve_plan(plan_id, approved=True, notes="Looks good")
            assert approved is not None
            assert approved["status"] == "active"
            assert approved["approved"] is True
        finally:
            await db.close()

    async def test_reject_plan(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = PlanningService(db)

            plan = GeneratedPlan(
                title="Reject Test",
                task_nodes=[_make_node("a")],
            )
            result = await svc.persist_plan(plan, original_input="test")
            plan_id = result["plan_id"]

            rejected = await svc.approve_plan(plan_id, approved=False, notes="Too risky")
            assert rejected is not None
            assert rejected["status"] == "cancelled"
            assert rejected["approved"] is False
        finally:
            await db.close()

    async def test_approve_nonexistent_plan_returns_none(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = PlanningService(db)
            result = await svc.approve_plan("nonexistent", approved=True)
            assert result is None
        finally:
            await db.close()

    async def test_get_nonexistent_plan_returns_none(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = PlanningService(db)
            result = await svc.get_plan("nonexistent")
            assert result is None
        finally:
            await db.close()
