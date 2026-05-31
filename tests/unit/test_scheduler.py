"""Tests for DAG scheduler dependency ordering and parallelism limits.

Covers Task 5.1: Scheduler tests for dependency ordering, ready task
resolution, parallelism limits, and task completion flows.
"""

import json

from deeptasks.core.scheduler import DAGScheduler
from deeptasks.schemas.enums import TaskStatus
from deeptasks.schemas.planning import TaskNode
from deeptasks.storage.database import Database


def _make_node(node_id: str, deps: list[str] | None = None) -> TaskNode:
    """Helper to create a TaskNode."""
    return TaskNode(
        id=node_id,
        title=f"Task {node_id}",
        description=f"Description for {node_id}",
        dependencies=deps or [],
    )


async def _seed_plan_with_tasks(db: Database, tasks: list[dict]) -> str:
    """Insert a plan and its tasks directly into the database.

    Args:
        db: The database instance.
        tasks: List of dicts with keys: id, title, dependencies, status.

    Returns:
        The created plan ID.
    """
    import uuid
    from datetime import datetime

    plan_id = str(uuid.uuid4())
    now = datetime.now().isoformat()

    await db.conn.execute(
        """INSERT INTO plans (id, title, description, status, tags, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (plan_id, "Test Plan", "Test", "active", "[]", now, now),
    )

    for i, task in enumerate(tasks):
        await db.conn.execute(
            """INSERT INTO tasks
               (id, plan_id, title, description, parent_task_id, dependencies, status, sort_order, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                task["id"],
                plan_id,
                task.get("title", f"Task {task['id']}"),
                task.get("description", ""),
                None,
                json.dumps(task.get("dependencies", [])),
                task.get("status", TaskStatus.PENDING.value),
                i,
                now,
                now,
            ),
        )

    await db.conn.commit()
    return plan_id


class TestDependencyOrdering:
    """Tests for dependency-aware task ordering."""

    async def test_no_deps_all_ready(self) -> None:
        """Tasks with no dependencies should all be ready."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                    {"id": "t2", "dependencies": []},
                    {"id": "t3", "dependencies": []},
                ],
            )

            scheduler = DAGScheduler(db)
            ready = await scheduler.get_ready_tasks(plan_id)
            assert len(ready) == 3
        finally:
            await db.close()

    async def test_linear_deps_only_first_ready(self) -> None:
        """In a linear chain, only the first task should be ready."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                    {"id": "t2", "dependencies": ["t1"]},
                    {"id": "t3", "dependencies": ["t2"]},
                ],
            )

            scheduler = DAGScheduler(db)
            ready = await scheduler.get_ready_tasks(plan_id)
            ready_ids = [t["id"] for t in ready]
            assert len(ready) == 1
            assert "t1" in ready_ids
        finally:
            await db.close()

    async def test_completed_deps_unblock_next(self) -> None:
        """Completed dependencies should allow dependents to become ready."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": [], "status": TaskStatus.COMPLETED.value},
                    {"id": "t2", "dependencies": ["t1"]},
                ],
            )

            scheduler = DAGScheduler(db)
            ready = await scheduler.get_ready_tasks(plan_id)
            ready_ids = [t["id"] for t in ready]
            assert "t2" in ready_ids
        finally:
            await db.close()

    async def test_partial_deps_block_task(self) -> None:
        """Task with partially completed deps should not be ready."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": [], "status": TaskStatus.COMPLETED.value},
                    {"id": "t2", "dependencies": [], "status": TaskStatus.PENDING.value},
                    {"id": "t3", "dependencies": ["t1", "t2"]},
                ],
            )

            scheduler = DAGScheduler(db)
            ready = await scheduler.get_ready_tasks(plan_id)
            ready_ids = [t["id"] for t in ready]
            assert "t3" not in ready_ids
            assert "t2" in ready_ids
        finally:
            await db.close()

    async def test_diamond_dependency(self) -> None:
        """Diamond-shaped DAG should resolve correctly."""
        db = Database(":memory:")
        await db.initialize()
        try:
            # A -> B, A -> C, B -> D, C -> D
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "a", "dependencies": []},
                    {"id": "b", "dependencies": ["a"]},
                    {"id": "c", "dependencies": ["a"]},
                    {"id": "d", "dependencies": ["b", "c"]},
                ],
            )

            scheduler = DAGScheduler(db)
            ready = await scheduler.get_ready_tasks(plan_id)
            ready_ids = [t["id"] for t in ready]
            assert ready_ids == ["a"]
        finally:
            await db.close()


class TestParallelismLimits:
    """Tests for configurable parallelism."""

    async def test_parallelism_1_schedules_one(self) -> None:
        """With parallelism=1, only one task should be scheduled."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                    {"id": "t2", "dependencies": []},
                    {"id": "t3", "dependencies": []},
                ],
            )

            scheduler = DAGScheduler(db, max_parallelism=1)
            scheduled = await scheduler.schedule_next(plan_id)
            assert len(scheduled) == 1
        finally:
            await db.close()


class TestStepScheduling:
    """Tests for run step dependency scheduling."""

    async def test_ready_steps_no_dependencies(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                    {"id": "t2", "dependencies": []},
                ],
            )
            now = "2026-05-31T00:00:00"
            await db.conn.execute(
                """INSERT INTO runs (id, plan_id, task_id, status, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                ("run-1", plan_id, "t1", "queued", now),
            )
            for task_id in ("t1", "t2"):
                await db.conn.execute(
                    """INSERT INTO steps
                       (id, run_id, task_id, executor_type, description, status, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (f"step-{task_id}", "run-1", task_id, "default", task_id, "pending", now),
                )
            await db.conn.commit()

            scheduler = DAGScheduler(db)
            ready = await scheduler.get_ready_steps("run-1")
            assert {step["task_id"] for step in ready} == {"t1", "t2"}
        finally:
            await db.close()

    async def test_dependent_step_waits_for_completed_dependency(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                    {"id": "t2", "dependencies": ["t1"]},
                ],
            )
            now = "2026-05-31T00:00:00"
            await db.conn.execute(
                """INSERT INTO task_dependencies
                   (id, plan_id, from_task_id, to_task_id, from_node_id, to_node_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                ("dep-1", plan_id, "t1", "t2", "t1", "t2", now),
            )
            await db.conn.execute(
                """INSERT INTO runs (id, plan_id, task_id, status, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                ("run-1", plan_id, "t1", "running", now),
            )
            await db.conn.execute(
                """INSERT INTO steps
                   (id, run_id, task_id, executor_type, description, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                ("step-t1", "run-1", "t1", "default", "t1", "running", now),
            )
            await db.conn.execute(
                """INSERT INTO steps
                   (id, run_id, task_id, executor_type, description, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                ("step-t2", "run-1", "t2", "default", "t2", "pending", now),
            )
            await db.conn.commit()

            scheduler = DAGScheduler(db)
            ready = await scheduler.get_ready_steps("run-1")
            assert [step["task_id"] for step in ready] == []

            await scheduler.complete_step("run-1", "step-t1", success=True)
            ready = await scheduler.get_ready_steps("run-1")
            assert [step["task_id"] for step in ready] == ["t2"]
        finally:
            await db.close()

    async def test_parallelism_2_schedules_two(self) -> None:
        """With parallelism=2, up to two tasks should be scheduled."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                    {"id": "t2", "dependencies": []},
                    {"id": "t3", "dependencies": []},
                ],
            )

            scheduler = DAGScheduler(db, max_parallelism=2)
            scheduled = await scheduler.schedule_next(plan_id)
            assert len(scheduled) == 2
        finally:
            await db.close()

    async def test_parallelism_respects_running_count(self) -> None:
        """Scheduling should account for already running tasks."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": [], "status": TaskStatus.RUNNING.value},
                    {"id": "t2", "dependencies": []},
                    {"id": "t3", "dependencies": []},
                ],
            )

            scheduler = DAGScheduler(db, max_parallelism=2)
            scheduled = await scheduler.schedule_next(plan_id)
            # 1 running + max 2 = only 1 more slot available
            assert len(scheduled) == 1
        finally:
            await db.close()

    async def test_no_scheduling_when_all_slots_used(self) -> None:
        """No tasks should be scheduled when all slots are used."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": [], "status": TaskStatus.RUNNING.value},
                    {"id": "t2", "dependencies": [], "status": TaskStatus.RUNNING.value},
                    {"id": "t3", "dependencies": []},
                ],
            )

            scheduler = DAGScheduler(db, max_parallelism=2)
            scheduled = await scheduler.schedule_next(plan_id)
            assert len(scheduled) == 0
        finally:
            await db.close()

    async def test_schedule_creates_run_and_step(self) -> None:
        """Scheduling a task should create corresponding run and step records."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                ],
            )

            scheduler = DAGScheduler(db, max_parallelism=4)
            scheduled = await scheduler.schedule_next(plan_id)
            assert len(scheduled) == 1

            item = scheduled[0]
            assert "task_id" in item
            assert "run_id" in item
            assert "step_id" in item

            cursor = await db.conn.execute("SELECT * FROM runs WHERE id = ?", (item["run_id"],))
            run_row = await cursor.fetchone()
            assert run_row is not None

            cursor = await db.conn.execute("SELECT * FROM steps WHERE id = ?", (item["step_id"],))
            step_row = await cursor.fetchone()
            assert step_row is not None
        finally:
            await db.close()


class TestTaskCompletion:
    """Tests for task completion and plan completion checks."""

    async def test_complete_task_marks_success(self) -> None:
        """Completing a task should mark it and its run as completed."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                ],
            )

            scheduler = DAGScheduler(db)
            scheduled = await scheduler.schedule_next(plan_id)
            item = scheduled[0]

            result = await scheduler.complete_task(
                task_id=item["task_id"],
                run_id=item["run_id"],
                success=True,
            )
            assert result is not None
            assert result["status"] == TaskStatus.COMPLETED.value
        finally:
            await db.close()

    async def test_complete_task_marks_failure(self) -> None:
        """Failing a task should mark it and its run as failed."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "dependencies": []},
                ],
            )

            scheduler = DAGScheduler(db)
            scheduled = await scheduler.schedule_next(plan_id)
            item = scheduled[0]

            result = await scheduler.complete_task(
                task_id=item["task_id"],
                run_id=item["run_id"],
                success=False,
                error="Something went wrong",
            )
            assert result is not None
            assert result["status"] == TaskStatus.FAILED.value
        finally:
            await db.close()

    async def test_is_plan_complete_all_done(self) -> None:
        """Plan with all completed tasks should be complete."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "status": TaskStatus.COMPLETED.value},
                    {"id": "t2", "status": TaskStatus.COMPLETED.value},
                ],
            )

            scheduler = DAGScheduler(db)
            assert await scheduler.is_plan_complete(plan_id) is True
        finally:
            await db.close()

    async def test_is_plan_complete_not_done(self) -> None:
        """Plan with pending tasks should not be complete."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(
                db,
                [
                    {"id": "t1", "status": TaskStatus.COMPLETED.value},
                    {"id": "t2", "status": TaskStatus.PENDING.value},
                ],
            )

            scheduler = DAGScheduler(db)
            assert await scheduler.is_plan_complete(plan_id) is False
        finally:
            await db.close()

    async def test_get_ready_tasks_empty_plan(self) -> None:
        """An empty plan should have no ready tasks."""
        db = Database(":memory:")
        await db.initialize()
        try:
            plan_id = await _seed_plan_with_tasks(db, [])

            scheduler = DAGScheduler(db)
            ready = await scheduler.get_ready_tasks(plan_id)
            assert ready == []
        finally:
            await db.close()
