"""Repositories for evaluation evidence and immutable records."""

import json
import uuid
from datetime import datetime

from deeptasks.schemas.evaluation import (
    EvaluationRecord,
    EvaluationResult,
    EvaluationScore,
    EvidenceItem,
    MissingItem,
    Recommendation,
    ResidualRisk,
)
from deeptasks.storage.database import Database


class EvaluationEvidenceRepository:
    """Read persisted evidence needed for deterministic evaluation."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def get_run(self, run_id: str) -> dict | None:
        cursor = await self._db.conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def get_task(self, task_id: str) -> dict | None:
        cursor = await self._db.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def get_steps(self, run_id: str) -> list[dict]:
        cursor = await self._db.conn.execute(
            "SELECT * FROM steps WHERE run_id = ? ORDER BY created_at ASC",
            (run_id,),
        )
        return [dict(row) for row in await cursor.fetchall()]

    async def get_facts(self, run_id: str) -> list[dict]:
        cursor = await self._db.conn.execute("SELECT * FROM facts WHERE run_id = ?", (run_id,))
        return [dict(row) for row in await cursor.fetchall()]

    async def get_artifacts(self, run_id: str) -> list[dict]:
        cursor = await self._db.conn.execute(
            "SELECT * FROM artifacts WHERE run_id = ?",
            (run_id,),
        )
        return [dict(row) for row in await cursor.fetchall()]

    async def get_events(self, run_id: str) -> list[dict]:
        cursor = await self._db.conn.execute(
            "SELECT * FROM events WHERE run_id = ? ORDER BY timestamp ASC",
            (run_id,),
        )
        return [self._parse_event_row(row) for row in await cursor.fetchall()]

    @staticmethod
    def _parse_event_row(row: object) -> dict:
        data = dict(row)
        if "payload" in data and isinstance(data["payload"], str):
            try:
                data["payload"] = json.loads(data["payload"])
            except (json.JSONDecodeError, TypeError):
                data["payload"] = {}
        return data


class EvaluationRecordRepository:
    """Persist and retrieve immutable evaluation records."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, result: EvaluationResult, plan_id: str = "") -> EvaluationRecord:
        record_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        await self._db.conn.execute(
            """INSERT INTO evaluations
               (id, run_id, plan_id, evaluation_type, scores, evidence,
                missing_items, risks, recommendation, model_feedback, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                record_id,
                result.run_id,
                plan_id,
                result.evaluation_type,
                json.dumps(result.scores.model_dump()),
                json.dumps([e.model_dump() for e in result.evidence]),
                json.dumps([m.model_dump() for m in result.missing_items]),
                json.dumps([r.model_dump() for r in result.risks]),
                result.recommendation.value,
                result.model_feedback,
                now,
            ),
        )
        await self._db.conn.commit()
        return EvaluationRecord(
            id=record_id,
            run_id=result.run_id,
            plan_id=plan_id,
            evaluation_type=result.evaluation_type,
            scores=result.scores,
            evidence=result.evidence,
            missing_items=result.missing_items,
            risks=result.risks,
            recommendation=result.recommendation,
            model_feedback=result.model_feedback,
            created_at=datetime.fromisoformat(now),
        )

    async def get_latest(self, run_id: str) -> EvaluationRecord | None:
        cursor = await self._db.conn.execute(
            "SELECT * FROM evaluations WHERE run_id = ? ORDER BY created_at DESC LIMIT 1",
            (run_id,),
        )
        row = await cursor.fetchone()
        return self._row_to_record(row) if row else None

    async def list_by_run(self, run_id: str) -> list[EvaluationRecord]:
        cursor = await self._db.conn.execute(
            "SELECT * FROM evaluations WHERE run_id = ? ORDER BY created_at ASC",
            (run_id,),
        )
        return [self._row_to_record(row) for row in await cursor.fetchall()]

    @staticmethod
    def _row_to_record(row: object) -> EvaluationRecord:
        data = dict(row)
        scores_data = data.get("scores", "{}")
        if isinstance(scores_data, str):
            scores_data = json.loads(scores_data)
        scores = EvaluationScore(**scores_data)

        evidence_data = data.get("evidence", "[]")
        if isinstance(evidence_data, str):
            evidence_data = json.loads(evidence_data)
        evidence = [EvidenceItem(**e) for e in evidence_data]

        missing_data = data.get("missing_items", "[]")
        if isinstance(missing_data, str):
            missing_data = json.loads(missing_data)
        missing_items = [MissingItem(**m) for m in missing_data]

        risks_data = data.get("risks", "[]")
        if isinstance(risks_data, str):
            risks_data = json.loads(risks_data)
        risks = [ResidualRisk(**r) for r in risks_data]

        return EvaluationRecord(
            id=data["id"],
            run_id=data["run_id"],
            plan_id=data.get("plan_id", ""),
            evaluation_type=data.get("evaluation_type", "deterministic"),
            scores=scores,
            evidence=evidence,
            missing_items=missing_items,
            risks=risks,
            recommendation=Recommendation(data.get("recommendation", "needs_review")),
            model_feedback=data.get("model_feedback"),
            created_at=datetime.fromisoformat(data["created_at"])
            if isinstance(data.get("created_at"), str)
            else data.get("created_at", datetime.now()),
        )
