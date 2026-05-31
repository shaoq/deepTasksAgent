"""Evaluation persistence store — ensures evaluations table and provides access."""

from deeptasks.storage.database import Database

_EVALUATION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS evaluations (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    plan_id TEXT NOT NULL DEFAULT '',
    evaluation_type TEXT NOT NULL DEFAULT 'deterministic',
    scores TEXT NOT NULL DEFAULT '{}',
    evidence TEXT NOT NULL DEFAULT '[]',
    missing_items TEXT NOT NULL DEFAULT '[]',
    risks TEXT NOT NULL DEFAULT '[]',
    recommendation TEXT NOT NULL DEFAULT 'needs_review',
    model_feedback TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id)
);

CREATE INDEX IF NOT EXISTS idx_evaluations_run_id ON evaluations(run_id);
"""


async def ensure_evaluation_table(db: Database) -> None:
    """Ensure the evaluations table exists. Safe to call multiple times."""
    await db.conn.executescript(_EVALUATION_SCHEMA_SQL)
    await db.conn.commit()
