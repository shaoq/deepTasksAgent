"""SQLite implementation of the append-only event store."""

import json
import uuid
from datetime import datetime

from deeptasks.storage.database import Database


class SQLiteEventStore:
    """Append-only event storage backed by SQLite."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def append(
        self,
        run_id: str,
        event_type: str,
        payload: dict | None = None,
        step_id: str | None = None,
    ) -> dict:
        """Append a new event and return the persisted record.

        Args:
            run_id: The run this event belongs to.
            event_type: One of the EventType enum values.
            payload: Optional structured payload.
            step_id: Optional step reference.

        Returns:
            The persisted event as a dict.
        """
        event_id = str(uuid.uuid4())
        timestamp = datetime.now().isoformat()
        payload_json = json.dumps(payload or {})

        await self._db.conn.execute(
            """INSERT INTO events (id, run_id, step_id, event_type, payload, timestamp)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (event_id, run_id, step_id, event_type, payload_json, timestamp),
        )
        await self._db.conn.commit()

        return {
            "id": event_id,
            "run_id": run_id,
            "step_id": step_id,
            "event_type": event_type,
            "payload": payload or {},
            "timestamp": timestamp,
        }

    async def find_by_run(self, run_id: str) -> list[dict]:
        """Return all events for a run, ordered by timestamp."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM events WHERE run_id = ? ORDER BY timestamp ASC",
            (run_id,),
        )
        rows = await cursor.fetchall()
        return [self._row_to_dict(row) for row in rows]

    async def find_by_run_since(self, run_id: str, after_timestamp: str) -> list[dict]:
        """Return events for a run after the given timestamp."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM events WHERE run_id = ? AND timestamp > ? ORDER BY timestamp ASC",
            (run_id, after_timestamp),
        )
        rows = await cursor.fetchall()
        return [self._row_to_dict(row) for row in rows]

    @staticmethod
    def _row_to_dict(row: object) -> dict:
        """Convert a database row to a dict with parsed JSON fields."""
        data = dict(row)
        if "payload" in data and isinstance(data["payload"], str):
            data["payload"] = json.loads(data["payload"])
        return data
