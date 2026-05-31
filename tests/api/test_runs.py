"""API tests for run lifecycle endpoints.

Covers Task 5.4: Run creation, detail, cancellation, approval, retry,
and event retrieval through the HTTP API.
"""

import uuid
from datetime import datetime

from httpx import AsyncClient


async def _seed_active_plan_with_tasks(client: AsyncClient, task_count: int = 1) -> dict:
    """Create an active plan with tasks directly via DB, return plan info."""

    # Access the database through the app state
    db = client._transport.app.state.db

    plan_id = str(uuid.uuid4())
    now = datetime.now().isoformat()

    await db.conn.execute(
        """INSERT INTO plans (id, title, description, status, tags, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (plan_id, "Test Plan", "Plan for testing", "active", "[]", now, now),
    )

    task_ids: list[str] = []
    for i in range(task_count):
        task_id = str(uuid.uuid4())
        task_ids.append(task_id)
        await db.conn.execute(
            """INSERT INTO tasks (id, plan_id, title, description, dependencies, status, sort_order, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                task_id,
                plan_id,
                f"Task {i + 1}",
                f"Description for task {i + 1}",
                "[]",
                "pending",
                i,
                now,
                now,
            ),
        )

    await db.conn.commit()
    return {"plan_id": plan_id, "task_ids": task_ids}


class TestRunCreation:
    """Tests for POST /runs/."""

    async def test_create_run_success(self, client: AsyncClient) -> None:
        """Creating a run from an active plan should create one plan-level run."""
        plan = await _seed_active_plan_with_tasks(client)

        response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        assert response.status_code == 201

        body = response.json()
        assert "runs" in body
        assert len(body["runs"]) == 1
        assert body["runs"][0]["status"] == "queued"
        assert body["run_id"] == body["primary_run_id"]
        assert len(body["steps"]) == 1
        assert body["plan_id"] == plan["plan_id"]

    async def test_create_run_nonexistent_plan(self, client: AsyncClient) -> None:
        """Creating a run from a nonexistent plan should return 422."""
        response = await client.post("/runs/", json={"plan_id": "nonexistent"})
        assert response.status_code == 422

    async def test_create_run_multiple_tasks(self, client: AsyncClient) -> None:
        """Creating a run from a multi-task plan should initialize multiple steps."""
        plan = await _seed_active_plan_with_tasks(client, task_count=3)

        response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        assert response.status_code == 201
        body = response.json()
        assert len(body["runs"]) == 1
        assert len(body["steps"]) == 3

    async def test_create_run_draft_plan(self, client: AsyncClient) -> None:
        """Creating a run from a draft plan should return 422."""
        db = client._transport.app.state.db
        plan_id = str(uuid.uuid4())
        now = datetime.now().isoformat()

        await db.conn.execute(
            """INSERT INTO plans (id, title, description, status, tags, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (plan_id, "Draft", "Draft plan", "draft", "[]", now, now),
        )
        await db.conn.execute(
            """INSERT INTO tasks (id, plan_id, title, description, dependencies, status, sort_order, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), plan_id, "Task", "T", "[]", "pending", 0, now, now),
        )
        await db.conn.commit()

        response = await client.post("/runs/", json={"plan_id": plan_id})
        assert response.status_code == 422


class TestRunDetail:
    """Tests for GET /runs/{run_id}."""

    async def test_get_run_detail(self, client: AsyncClient) -> None:
        """Retrieving a run should return its details with steps and progress."""
        plan = await _seed_active_plan_with_tasks(client)

        create_response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        run_id = create_response.json()["runs"][0]["run_id"]

        response = await client.get(f"/runs/{run_id}")
        assert response.status_code == 200

        body = response.json()
        assert body["id"] == run_id
        assert body["status"] in ("queued", "running")
        assert "progress" in body
        assert body["progress"]["total_steps"] == 1

    async def test_get_run_not_found(self, client: AsyncClient) -> None:
        """Retrieving a nonexistent run should return 404."""
        response = await client.get("/runs/nonexistent")
        assert response.status_code == 404


class TestRunCancellation:
    """Tests for POST /runs/{run_id}/cancel."""

    async def test_cancel_queued_run(self, client: AsyncClient) -> None:
        """Cancelling a queued run should succeed."""
        plan = await _seed_active_plan_with_tasks(client)
        create_response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        run_id = create_response.json()["runs"][0]["run_id"]

        response = await client.post(f"/runs/{run_id}/cancel")
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "cancelled"
        assert body["finished_at"] is not None

    async def test_cancel_nonexistent_run(self, client: AsyncClient) -> None:
        """Cancelling a nonexistent run should return 404."""
        response = await client.post("/runs/nonexistent/cancel")
        assert response.status_code == 404


class TestRunApproval:
    """Tests for POST /runs/{run_id}/approve."""

    async def test_approve_run(self, client: AsyncClient) -> None:
        """Approving a run should succeed."""
        plan = await _seed_active_plan_with_tasks(client)
        create_response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        run_id = create_response.json()["runs"][0]["run_id"]

        response = await client.post(
            f"/runs/{run_id}/approve",
            json={"approved": True, "reason": "Looks good"},
        )
        assert response.status_code == 200

    async def test_deny_run(self, client: AsyncClient) -> None:
        """Denying a run should mark it as failed."""
        plan = await _seed_active_plan_with_tasks(client)
        create_response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        run_id = create_response.json()["runs"][0]["run_id"]

        response = await client.post(
            f"/runs/{run_id}/approve",
            json={"approved": False, "reason": "Too risky"},
        )
        assert response.status_code == 200

    async def test_approve_nonexistent_run(self, client: AsyncClient) -> None:
        """Approving a nonexistent run should return 404."""
        response = await client.post(
            "/runs/nonexistent/approve",
            json={"approved": True},
        )
        assert response.status_code == 404


class TestRunRetry:
    """Tests for POST /runs/{run_id}/retry."""

    async def test_retry_failed_run(self, client: AsyncClient) -> None:
        """Retrying a failed run should transition it to queued."""
        db = client._transport.app.state.db
        plan = await _seed_active_plan_with_tasks(client)
        create_response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        run_id = create_response.json()["runs"][0]["run_id"]

        # Set the run to failed state
        now = datetime.now().isoformat()
        await db.conn.execute(
            "UPDATE runs SET status = ?, finished_at = ? WHERE id = ?",
            ("failed", now, run_id),
        )
        await db.conn.commit()

        response = await client.post(
            f"/runs/{run_id}/retry",
            json={"executor_name": "default"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "queued"

    async def test_retry_nonexistent_run(self, client: AsyncClient) -> None:
        """Retrying a nonexistent run should return 404."""
        response = await client.post(
            "/runs/nonexistent/retry",
            json={"executor_name": "default"},
        )
        assert response.status_code == 404


class TestRunEvents:
    """Tests for GET /runs/{run_id}/events."""

    async def test_get_run_events(self, client: AsyncClient) -> None:
        """Retrieving events for a run should return the event list."""
        plan = await _seed_active_plan_with_tasks(client)
        create_response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        run_id = create_response.json()["runs"][0]["run_id"]

        response = await client.get(f"/runs/{run_id}/events")
        assert response.status_code == 200

        body = response.json()
        assert body["run_id"] == run_id
        assert isinstance(body["events"], list)
        # At least the progress event from run creation
        assert len(body["events"]) >= 1

    async def test_get_run_events_not_found(self, client: AsyncClient) -> None:
        """Retrieving events for a nonexistent run should return 404."""
        response = await client.get("/runs/nonexistent/events")
        assert response.status_code == 404

    async def test_get_run_events_with_after_param(self, client: AsyncClient) -> None:
        """Events endpoint should support the after query parameter."""
        plan = await _seed_active_plan_with_tasks(client)
        create_response = await client.post("/runs/", json={"plan_id": plan["plan_id"]})
        run_id = create_response.json()["runs"][0]["run_id"]

        response = await client.get(f"/runs/{run_id}/events?after=2000-01-01T00:00:00")
        assert response.status_code == 200
        body = response.json()
        assert len(body["events"]) >= 1
