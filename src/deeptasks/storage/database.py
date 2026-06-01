"""SQLite database bootstrap and connection management."""

import aiosqlite

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS plans (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft',
    original_input TEXT NOT NULL DEFAULT '',
    intent_analysis TEXT NOT NULL DEFAULT '{}',
    assumptions TEXT NOT NULL DEFAULT '[]',
    risk TEXT NOT NULL DEFAULT '{}',
    approval_notes TEXT NOT NULL DEFAULT '',
    approved_at TEXT,
    tags TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES plans(id),
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    parent_task_id TEXT,
    node_id TEXT,
    task_type TEXT NOT NULL DEFAULT 'generic',
    executor_hint TEXT NOT NULL DEFAULT 'null',
    inputs TEXT NOT NULL DEFAULT '{}',
    expected_outputs TEXT NOT NULL DEFAULT '[]',
    acceptance_criteria TEXT NOT NULL DEFAULT '[]',
    risk TEXT NOT NULL DEFAULT '{}',
    dependencies TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'pending',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (plan_id) REFERENCES plans(id)
);

CREATE TABLE IF NOT EXISTS task_dependencies (
    id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES plans(id),
    from_task_id TEXT NOT NULL REFERENCES tasks(id),
    to_task_id TEXT NOT NULL REFERENCES tasks(id),
    from_node_id TEXT NOT NULL,
    to_node_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (plan_id) REFERENCES plans(id)
);

CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    plan_id TEXT REFERENCES plans(id),
    task_id TEXT REFERENCES tasks(id),
    status TEXT NOT NULL DEFAULT 'queued',
    started_at TEXT,
    finished_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (plan_id) REFERENCES plans(id),
    FOREIGN KEY (task_id) REFERENCES tasks(id)
);

CREATE TABLE IF NOT EXISTS steps (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    task_id TEXT REFERENCES tasks(id),
    executor_type TEXT NOT NULL,
    executor_name TEXT NOT NULL DEFAULT 'default',
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    attempt INTEGER NOT NULL DEFAULT 0,
    approval_status TEXT NOT NULL DEFAULT '',
    input TEXT NOT NULL DEFAULT '{}',
    output TEXT NOT NULL DEFAULT '{}',
    error TEXT,
    started_at TEXT,
    finished_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id),
    FOREIGN KEY (task_id) REFERENCES tasks(id)
);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    step_id TEXT,
    event_type TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    timestamp TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id)
);

CREATE TABLE IF NOT EXISTS facts (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    step_id TEXT,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'agent',
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id)
);

CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    step_id TEXT,
    name TEXT NOT NULL,
    artifact_type TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    metadata TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id)
);

CREATE TABLE IF NOT EXISTS model_configs (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    api_key_ref TEXT NOT NULL,
    base_url TEXT,
    extra_params TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_role_assignments (
    role TEXT PRIMARY KEY,
    provider_id TEXT NOT NULL REFERENCES model_configs(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (provider_id) REFERENCES model_configs(id)
);

CREATE TABLE IF NOT EXISTS tool_configs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tool_type TEXT NOT NULL,
    command TEXT,
    args TEXT NOT NULL DEFAULT '[]',
    env TEXT NOT NULL DEFAULT '{}',
    enabled INTEGER NOT NULL DEFAULT 1,
    capabilities TEXT NOT NULL DEFAULT '[]',
    permissions TEXT NOT NULL DEFAULT '[]',
    config TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mcp_server_configs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    command TEXT NOT NULL,
    args TEXT NOT NULL DEFAULT '[]',
    env TEXT NOT NULL DEFAULT '{}',
    enabled INTEGER NOT NULL DEFAULT 1,
    capabilities TEXT NOT NULL DEFAULT '[]',
    permissions TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skill_records (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    instructions TEXT NOT NULL DEFAULT '',
    allowed_tools TEXT NOT NULL DEFAULT '[]',
    requires_approval INTEGER NOT NULL DEFAULT 0,
    load_error TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS step_evaluations (
    id TEXT PRIMARY KEY,
    step_id TEXT NOT NULL REFERENCES steps(id),
    run_id TEXT NOT NULL REFERENCES runs(id),
    workflow_status TEXT NOT NULL,
    evaluation_text TEXT NOT NULL DEFAULT '',
    lesson_summary TEXT NOT NULL DEFAULT '',
    lesson_details TEXT NOT NULL DEFAULT '',
    lesson_suggested_fix TEXT NOT NULL DEFAULT '',
    recommended_action TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 1.0,
    evidence_references TEXT NOT NULL DEFAULT '[]',
    evaluator_skipped INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (step_id) REFERENCES steps(id),
    FOREIGN KEY (run_id) REFERENCES runs(id)
);

CREATE INDEX IF NOT EXISTS idx_tasks_plan_id ON tasks(plan_id);
CREATE INDEX IF NOT EXISTS idx_tasks_node_id ON tasks(plan_id, node_id);
CREATE INDEX IF NOT EXISTS idx_task_dependencies_plan_id ON task_dependencies(plan_id);
CREATE INDEX IF NOT EXISTS idx_task_dependencies_to_task_id ON task_dependencies(to_task_id);
CREATE INDEX IF NOT EXISTS idx_runs_plan_id ON runs(plan_id);
CREATE INDEX IF NOT EXISTS idx_runs_task_id ON runs(task_id);
CREATE INDEX IF NOT EXISTS idx_steps_run_id ON steps(run_id);
CREATE INDEX IF NOT EXISTS idx_steps_task_id ON steps(task_id);
CREATE INDEX IF NOT EXISTS idx_events_run_id ON events(run_id);
CREATE INDEX IF NOT EXISTS idx_facts_run_id ON facts(run_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_run_id ON artifacts(run_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_step_id ON artifacts(step_id);
CREATE INDEX IF NOT EXISTS idx_step_evaluations_step_id ON step_evaluations(step_id);
CREATE INDEX IF NOT EXISTS idx_step_evaluations_run_id ON step_evaluations(run_id);
"""


class Database:
    """Async SQLite database wrapper with auto-migration."""

    def __init__(self, db_path: str = "deeptasks.db") -> None:
        self._db_path = db_path
        self._connection: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        """Open connection and run schema bootstrap."""
        self._connection = await aiosqlite.connect(self._db_path)
        self._connection.row_factory = aiosqlite.Row
        await self._connection.executescript(_SCHEMA_SQL)
        await self._run_migrations()
        await self._connection.commit()

    async def close(self) -> None:
        """Close the database connection."""
        if self._connection:
            await self._connection.close()
            self._connection = None

    @property
    def conn(self) -> aiosqlite.Connection:
        """Return the active connection. Must call ``initialize`` first."""
        if self._connection is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")
        return self._connection

    async def _run_migrations(self) -> None:
        """Apply idempotent lightweight migrations for local SQLite databases."""
        await self._ensure_columns(
            "plans",
            {
                "original_input": "TEXT NOT NULL DEFAULT ''",
                "intent_analysis": "TEXT NOT NULL DEFAULT '{}'",
                "assumptions": "TEXT NOT NULL DEFAULT '[]'",
                "risk": "TEXT NOT NULL DEFAULT '{}'",
                "approval_notes": "TEXT NOT NULL DEFAULT ''",
                "approved_at": "TEXT",
                "approved": "INTEGER NOT NULL DEFAULT 0",
            },
        )
        await self._ensure_columns(
            "tasks",
            {
                "node_id": "TEXT",
                "task_type": "TEXT NOT NULL DEFAULT 'generic'",
                "executor_hint": "TEXT NOT NULL DEFAULT 'null'",
                "inputs": "TEXT NOT NULL DEFAULT '{}'",
                "expected_outputs": "TEXT NOT NULL DEFAULT '[]'",
                "acceptance_criteria": "TEXT NOT NULL DEFAULT '[]'",
                "risk": "TEXT NOT NULL DEFAULT '{}'",
            },
        )
        await self._connection.execute(
            "UPDATE tasks SET node_id = id WHERE node_id IS NULL OR node_id = ''"
        )
        await self._ensure_columns(
            "runs",
            {
                "plan_id": "TEXT REFERENCES plans(id)",
            },
        )
        await self._ensure_columns(
            "steps",
            {
                "task_id": "TEXT REFERENCES tasks(id)",
                "executor_name": "TEXT NOT NULL DEFAULT 'default'",
                "attempt": "INTEGER NOT NULL DEFAULT 0",
                "approval_status": "TEXT NOT NULL DEFAULT ''",
                "input": "TEXT NOT NULL DEFAULT '{}'",
                "output": "TEXT NOT NULL DEFAULT '{}'",
                "error": "TEXT",
            },
        )
        await self._ensure_columns(
            "steps",
            {
                "recovery_metadata": "TEXT NOT NULL DEFAULT '{}'",
                "task_lineage": "TEXT NOT NULL DEFAULT '[]'",
            },
        )
        await self._connection.execute(
            """UPDATE runs
               SET plan_id = (
                   SELECT tasks.plan_id FROM tasks WHERE tasks.id = runs.task_id
               )
               WHERE plan_id IS NULL AND task_id IS NOT NULL"""
        )
        await self._ensure_columns(
            "facts",
            {
                "step_id": "TEXT",
            },
        )
        await self._ensure_columns(
            "artifacts",
            {
                "step_id": "TEXT",
            },
        )

    async def _ensure_columns(self, table: str, columns: dict[str, str]) -> None:
        """Add missing columns to an existing table."""
        if self._connection is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")

        cursor = await self._connection.execute(f"PRAGMA table_info({table})")
        existing = {row["name"] for row in await cursor.fetchall()}
        for name, definition in columns.items():
            if name not in existing:
                await self._connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
