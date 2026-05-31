"""Skill discovery, parsing, and management service.

Scans configured local directories for SKILL.md files, extracts
frontmatter metadata and markdown bodies, and provides reload,
list, and inspect operations.
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

from deeptasks.storage.database import Database


class SkillMetadata:
    """Parsed metadata from a SKILL.md file."""

    def __init__(
        self,
        name: str,
        description: str = "",
        tags: list[str] | None = None,
        allowed_tools: list[str] | None = None,
        requires_approval: bool = False,
        instructions: str = "",
        source_path: str = "",
        load_error: str | None = None,
    ) -> None:
        self.name = name
        self.description = description
        self.tags = tags or []
        self.allowed_tools = allowed_tools or []
        self.requires_approval = requires_approval
        self.instructions = instructions
        self.source_path = source_path
        self.load_error = load_error


def parse_skill_md(file_path: Path) -> SkillMetadata:
    """Parse a SKILL.md file, extracting frontmatter and markdown body.

    Supports optional YAML frontmatter delimited by ``---``. When no
    frontmatter is present, the parent directory name is used as the
    skill name and the full file content serves as instructions.

    Frontmatter keys (all optional):
        name, description, tags, allowed_tools, requires_approval
    """
    try:
        raw = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        return SkillMetadata(
            name=file_path.parent.name,
            source_path=str(file_path),
            load_error=f"Cannot read file: {exc}",
        )

    content = raw.strip()

    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            frontmatter_text = parts[1].strip()
            body = parts[2].strip()
            return _parse_with_frontmatter(file_path, frontmatter_text, body)

    # No frontmatter: use directory name and full content
    return SkillMetadata(
        name=file_path.parent.name,
        instructions=content,
        source_path=str(file_path),
    )


def _parse_with_frontmatter(file_path: Path, frontmatter_text: str, body: str) -> SkillMetadata:
    """Parse frontmatter key-value pairs and return structured metadata."""
    meta: dict[str, object] = {}
    for line in frontmatter_text.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        meta[key] = _parse_frontmatter_value(value)

    name = str(meta.get("name", file_path.parent.name))
    description = str(meta.get("description", ""))
    tags = _as_list(meta.get("tags", []))
    allowed_tools = _as_list(meta.get("allowed_tools", []))
    requires_approval = _as_bool(meta.get("requires_approval", False))

    return SkillMetadata(
        name=name,
        description=description,
        tags=tags,
        allowed_tools=allowed_tools,
        requires_approval=requires_approval,
        instructions=body,
        source_path=str(file_path),
    )


def _parse_frontmatter_value(value: str) -> object:
    """Parse a simple frontmatter value into a Python object."""
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip('"').strip("'") for item in inner.split(",")]
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    return value


def _as_list(value: object) -> list[str]:
    """Convert a value to a list of strings."""
    if isinstance(value, list):
        return [str(v) for v in value]
    return []


def _as_bool(value: object) -> bool:
    """Convert a value to a bool."""
    if isinstance(value, bool):
        return value
    return str(value).lower() == "true"


def scan_skill_directories(directories: list[str]) -> list[SkillMetadata]:
    """Scan configured directories for SKILL.md files.

    Returns a list of parsed skill metadata, one per discovered file.
    Errors during parsing are captured in the load_error field rather
    than raised.
    """
    results: list[SkillMetadata] = []
    for dir_path in directories:
        path = Path(dir_path)
        if not path.is_dir():
            continue
        for skill_file in sorted(path.rglob("SKILL.md")):
            parsed = parse_skill_md(skill_file)
            results.append(parsed)
    return results


class SkillService:
    """Service layer for skill management backed by the database."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def list_skills(self) -> list[dict]:
        """Return all registered skill records from the database."""
        cursor = await self._db.conn.execute("SELECT * FROM skill_records ORDER BY name")
        rows = await cursor.fetchall()
        return [self._row_to_dict(row) for row in rows]

    async def get_skill(self, skill_id: str) -> dict | None:
        """Retrieve a single skill record by ID."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM skill_records WHERE id = ?", (skill_id,)
        )
        row = await cursor.fetchone()
        return self._row_to_dict(row) if row else None

    async def get_skill_by_name(self, name: str) -> dict | None:
        """Retrieve a single skill record by name."""
        cursor = await self._db.conn.execute("SELECT * FROM skill_records WHERE name = ?", (name,))
        row = await cursor.fetchone()
        return self._row_to_dict(row) if row else None

    async def prepare_runtime_context(self, name: str) -> dict:
        """Return skill instructions and metadata for runtime use."""
        skill = await self.get_skill_by_name(name)
        if not skill:
            return {
                "available": False,
                "error": f"Skill '{name}' is not registered",
            }
        if skill.get("load_error"):
            return {
                "available": False,
                "error": skill["load_error"],
                "skill": skill,
            }
        return {
            "available": True,
            "instructions": skill.get("instructions", ""),
            "metadata": {
                "name": skill.get("name"),
                "description": skill.get("description", ""),
                "allowed_tools": skill.get("allowed_tools", []),
                "requires_approval": skill.get("requires_approval", False),
            },
        }

    async def reload_skills(self, directories: list[str]) -> list[dict]:
        """Clear existing skill records and reload from configured directories.

        Returns the list of newly registered skill records.
        """
        # Clear existing records
        await self._db.conn.execute("DELETE FROM skill_records")
        await self._db.conn.commit()

        # Scan and register
        discovered = scan_skill_directories(directories)
        results: list[dict] = []

        for skill in discovered:
            skill_id = str(uuid.uuid4())
            now = datetime.now().isoformat()

            await self._db.conn.execute(
                """INSERT INTO skill_records
                   (id, name, file_path, description, tags, instructions,
                    allowed_tools, requires_approval, load_error, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    skill_id,
                    skill.name,
                    skill.source_path,
                    skill.description,
                    json.dumps(skill.tags),
                    skill.instructions,
                    json.dumps(skill.allowed_tools),
                    1 if skill.requires_approval else 0,
                    skill.load_error,
                    now,
                ),
            )
            results.append(
                {
                    "id": skill_id,
                    "name": skill.name,
                    "file_path": skill.source_path,
                    "description": skill.description,
                    "tags": skill.tags,
                    "instructions": skill.instructions,
                    "allowed_tools": skill.allowed_tools,
                    "requires_approval": skill.requires_approval,
                    "load_error": skill.load_error,
                    "created_at": now,
                }
            )

        await self._db.conn.commit()
        return results

    @staticmethod
    def _row_to_dict(row: object) -> dict:
        """Convert a database row to a skill dictionary."""
        data = dict(row)
        return {
            "id": data["id"],
            "name": data["name"],
            "file_path": data["file_path"],
            "description": data.get("description", ""),
            "tags": json.loads(data.get("tags", "[]")),
            "instructions": data.get("instructions", ""),
            "allowed_tools": json.loads(data.get("allowed_tools", "[]")),
            "requires_approval": bool(data.get("requires_approval", 0)),
            "load_error": data.get("load_error"),
            "created_at": data["created_at"],
        }
