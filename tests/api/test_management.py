"""Tests for management API endpoints.

Covers listing, progress, facts, artifacts, summaries, and evaluations.
"""

from httpx import AsyncClient


async def _seed_test_data(client: AsyncClient) -> dict:
    """Seed comprehensive test data via the management test client's DB."""
    db = client._transport.app.state.db
    now = "2025-01-01T00:00:00"

    await db.conn.execute(
        "INSERT INTO plans (id, title, description, status, tags, created_at, updated_at) "
        "VALUES ('plan-1', 'Test Plan', 'desc', 'active', '[]', ?, ?)",
        (now, now),
    )
    await db.conn.execute(
        "INSERT INTO tasks (id, plan_id, title, description, status, sort_order, dependencies, created_at, updated_at) "
        "VALUES ('task-1', 'plan-1', 'Task One', 'do stuff', 'completed', 0, '[]', ?, ?)",
        (now, now),
    )
    await db.conn.execute(
        "INSERT INTO runs (id, task_id, status, started_at, finished_at, created_at) "
        "VALUES ('run-1', 'task-1', 'completed', ?, ?, ?)",
        (now, now, now),
    )
    await db.conn.execute(
        "INSERT INTO steps (id, run_id, executor_type, description, status, started_at, finished_at, created_at) "
        "VALUES ('step-1', 'run-1', 'llm', 'do step', 'completed', ?, ?, ?)",
        (now, now, now),
    )
    await db.conn.execute(
        "INSERT INTO facts (id, run_id, key, value, source, created_at) "
        "VALUES ('fact-1', 'run-1', 'key1', 'value1', 'agent', ?)",
        (now,),
    )
    await db.conn.execute(
        "INSERT INTO artifacts (id, run_id, name, artifact_type, content, metadata, created_at) "
        "VALUES ('art-1', 'run-1', 'output.txt', 'text/plain', 'hello', '{}', ?)",
        (now,),
    )
    await db.conn.execute(
        "INSERT INTO events (id, run_id, step_id, event_type, payload, timestamp) "
        "VALUES ('evt-1', 'run-1', 'step-1', 'completed', '{}', ?)",
        (now,),
    )
    await db.conn.commit()

    return {
        "plan_id": "plan-1",
        "task_id": "task-1",
        "run_id": "run-1",
    }


class TestListEndpoints:
    """Tests for task, plan, run, and step listing endpoints."""

    async def test_list_plans_empty(self, management_client: AsyncClient) -> None:
        response = await management_client.get("/management/plans")
        assert response.status_code == 200
        assert response.json() == []

    async def test_list_plans_with_data(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/plans")
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["id"] == "plan-1"

    async def test_list_tasks_by_plan(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/plans/plan-1/tasks")
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["id"] == "task-1"

    async def test_list_all_tasks(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/tasks")
        assert response.status_code == 200
        body = response.json()
        assert len(body) >= 1

    async def test_list_runs(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs")
        assert response.status_code == 200
        body = response.json()
        assert len(body) >= 1

    async def test_list_runs_filtered_by_status(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs?status=completed")
        assert response.status_code == 200
        body = response.json()
        assert all(r["status"] == "completed" for r in body)

    async def test_list_steps(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/steps")
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["id"] == "step-1"


class TestProgressEndpoint:
    """Tests for run progress summary endpoint."""

    async def test_progress_for_existing_run(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/progress")
        assert response.status_code == 200
        body = response.json()
        assert body["run_id"] == "run-1"
        assert body["status"] == "completed"
        assert body["total_steps"] == 1
        assert body["completed_steps"] == 1
        assert body["failed_steps"] == 0
        assert body["progress_ratio"] == 1.0

    async def test_progress_for_nonexistent_run(self, management_client: AsyncClient) -> None:
        response = await management_client.get("/management/runs/nonexistent/progress")
        assert response.status_code == 404

    async def test_progress_includes_latest_event(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/progress")
        body = response.json()
        assert body["latest_event"] is not None


class TestFactEndpoints:
    """Tests for fact retrieval endpoints."""

    async def test_get_run_facts(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/facts")
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["key"] == "key1"

    async def test_get_fact_by_id(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/facts/fact-1")
        assert response.status_code == 200
        body = response.json()
        assert body["id"] == "fact-1"
        assert body["key"] == "key1"
        assert body["value"] == "value1"

    async def test_get_nonexistent_fact(self, management_client: AsyncClient) -> None:
        response = await management_client.get("/management/facts/nonexistent")
        assert response.status_code == 404


class TestArtifactEndpoints:
    """Tests for artifact retrieval endpoints."""

    async def test_get_run_artifacts(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/artifacts")
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["name"] == "output.txt"

    async def test_artifact_list_excludes_content(self, management_client: AsyncClient) -> None:
        """Artifact listing should return metadata, not full content."""
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/artifacts")
        body = response.json()
        assert "content" not in body[0]

    async def test_get_artifact_by_id_includes_content(
        self, management_client: AsyncClient
    ) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/artifacts/art-1")
        assert response.status_code == 200
        body = response.json()
        assert body["content"] == "hello"

    async def test_get_nonexistent_artifact(self, management_client: AsyncClient) -> None:
        response = await management_client.get("/management/artifacts/nonexistent")
        assert response.status_code == 404


class TestSummaryEndpoint:
    """Tests for run result summary endpoint."""

    async def test_summary_for_completed_run(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/summary")
        assert response.status_code == 200
        body = response.json()
        assert body["run_id"] == "run-1"
        assert body["status"] == "completed"
        assert len(body["artifacts"]) >= 1
        assert len(body["key_facts"]) >= 1

    async def test_summary_for_nonexistent_run(self, management_client: AsyncClient) -> None:
        response = await management_client.get("/management/runs/nonexistent/summary")
        assert response.status_code == 404

    async def test_summary_without_evaluation(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/summary")
        body = response.json()
        assert body["evaluation"] is None


class TestEvaluationEndpoints:
    """Tests for evaluation retrieval and trigger endpoints."""

    async def test_trigger_evaluation(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        response = await management_client.post("/management/runs/run-1/evaluate")
        assert response.status_code == 200
        body = response.json()
        assert body["run_id"] == "run-1"
        assert body["scores"]["completion"] > 0
        assert body["recommendation"] in ("complete", "continue", "needs_review")

    async def test_get_evaluation_after_trigger(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        await management_client.post("/management/runs/run-1/evaluate")
        response = await management_client.get("/management/runs/run-1/evaluation")
        assert response.status_code == 200
        body = response.json()
        assert body["run_id"] == "run-1"

    async def test_get_evaluation_auto_computes(self, management_client: AsyncClient) -> None:
        """GET evaluation should auto-compute if none exists."""
        await _seed_test_data(management_client)
        response = await management_client.get("/management/runs/run-1/evaluation")
        assert response.status_code == 200
        body = response.json()
        assert body["run_id"] == "run-1"

    async def test_get_evaluation_by_id(self, management_client: AsyncClient) -> None:
        await _seed_test_data(management_client)
        eval_response = await management_client.post("/management/runs/run-1/evaluate")
        eval_id = eval_response.json()["id"]
        response = await management_client.get(f"/management/evaluations/{eval_id}")
        assert response.status_code == 200
        assert response.json()["id"] == eval_id

    async def test_get_nonexistent_evaluation(self, management_client: AsyncClient) -> None:
        response = await management_client.get("/management/evaluations/nonexistent")
        assert response.status_code == 404
