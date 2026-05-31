"""Tests for SKILL.md discovery with and without frontmatter."""

from pathlib import Path

import pytest

from deeptasks.core.skill_service import (
    SkillService,
    parse_skill_md,
    scan_skill_directories,
)
from deeptasks.storage.database import Database


@pytest.fixture
def skill_dir(tmp_path: Path) -> Path:
    """Create a temporary skill directory."""
    return tmp_path


class TestParseSkillMdWithoutFrontmatter:
    """Tests for parsing SKILL.md files without frontmatter."""

    def test_uses_directory_name_as_skill_name(self, skill_dir: Path):
        skill_subdir = skill_dir / "my-skill"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("# My Skill\n\nDo the thing.")
        result = parse_skill_md(skill_file)
        assert result.name == "my-skill"

    def test_uses_full_content_as_instructions(self, skill_dir: Path):
        skill_subdir = skill_dir / "greeter"
        skill_subdir.mkdir()
        content = "# Greeting Skill\n\nSay hello to the user.\n\nBe polite."
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text(content)
        result = parse_skill_md(skill_file)
        assert result.instructions == content.strip()

    def test_empty_file(self, skill_dir: Path):
        skill_subdir = skill_dir / "empty"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("")
        result = parse_skill_md(skill_file)
        assert result.name == "empty"
        assert result.instructions == ""

    def test_source_path_recorded(self, skill_dir: Path):
        skill_subdir = skill_dir / "tracker"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("Some content")
        result = parse_skill_md(skill_file)
        assert result.source_path == str(skill_file)


class TestParseSkillMdWithFrontmatter:
    """Tests for parsing SKILL.md files with YAML frontmatter."""

    def test_parses_name_from_frontmatter(self, skill_dir: Path):
        skill_subdir = skill_dir / "dir-name"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\nname: Custom Skill Name\n---\n\n# Instructions here")
        result = parse_skill_md(skill_file)
        assert result.name == "Custom Skill Name"

    def test_parses_description(self, skill_dir: Path):
        skill_subdir = skill_dir / "desc"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\ndescription: A helpful skill\n---\n\nBody text")
        result = parse_skill_md(skill_file)
        assert result.description == "A helpful skill"

    def test_parses_tags_as_list(self, skill_dir: Path):
        skill_subdir = skill_dir / "tags"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\ntags: [code, review]\n---\n\nBody text")
        result = parse_skill_md(skill_file)
        assert result.tags == ["code", "review"]

    def test_parses_allowed_tools(self, skill_dir: Path):
        skill_subdir = skill_dir / "tools"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\nallowed_tools: [bash, python]\n---\n\nBody text")
        result = parse_skill_md(skill_file)
        assert result.allowed_tools == ["bash", "python"]

    def test_parses_requires_approval_true(self, skill_dir: Path):
        skill_subdir = skill_dir / "approval"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\nrequires_approval: true\n---\n\nBody text")
        result = parse_skill_md(skill_file)
        assert result.requires_approval is True

    def test_parses_requires_approval_false(self, skill_dir: Path):
        skill_subdir = skill_dir / "no-approval"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\nrequires_approval: false\n---\n\nBody text")
        result = parse_skill_md(skill_file)
        assert result.requires_approval is False

    def test_body_excludes_frontmatter(self, skill_dir: Path):
        skill_subdir = skill_dir / "body"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\nname: Test\n---\n\n# Real Instructions\n\nDo the work.")
        result = parse_skill_md(skill_file)
        assert "---" not in result.instructions
        assert "# Real Instructions" in result.instructions

    def test_falls_back_to_dir_name_when_no_name_in_frontmatter(self, skill_dir: Path):
        skill_subdir = skill_dir / "fallback"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\ndescription: No name\n---\n\nBody")
        result = parse_skill_md(skill_file)
        assert result.name == "fallback"

    def test_empty_frontmatter_list(self, skill_dir: Path):
        skill_subdir = skill_dir / "empty-list"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("---\ntags: []\n---\n\nBody")
        result = parse_skill_md(skill_file)
        assert result.tags == []

    def test_multiple_frontmatter_fields(self, skill_dir: Path):
        skill_subdir = skill_dir / "multi"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text(
            "---\nname: Multi Skill\ndescription: Does many things\ntags: [a, b, c]\nrequires_approval: true\n---\n\nInstructions body"
        )
        result = parse_skill_md(skill_file)
        assert result.name == "Multi Skill"
        assert result.description == "Does many things"
        assert result.tags == ["a", "b", "c"]
        assert result.requires_approval is True
        assert result.instructions == "Instructions body"


class TestParseSkillMdErrors:
    """Tests for error handling during SKILL.md parsing."""

    def test_nonexistent_file(self, skill_dir: Path):
        skill_file = skill_dir / "nonexistent" / "SKILL.md"
        result = parse_skill_md(skill_file)
        assert result.load_error is not None
        assert "Cannot read file" in result.load_error

    def test_unreadable_file(self, skill_dir: Path):
        skill_subdir = skill_dir / "unreadable"
        skill_subdir.mkdir()
        skill_file = skill_subdir / "SKILL.md"
        skill_file.write_text("content")
        skill_file.chmod(0o000)
        result = parse_skill_md(skill_file)
        assert result.load_error is not None
        # Restore permissions for cleanup
        skill_file.chmod(0o644)


class TestScanSkillDirectories:
    """Tests for directory scanning."""

    def test_discovers_skill_files(self, skill_dir: Path):
        sub1 = skill_dir / "skill-a"
        sub1.mkdir()
        (sub1 / "SKILL.md").write_text("# A")
        sub2 = skill_dir / "skill-b"
        sub2.mkdir()
        (sub2 / "SKILL.md").write_text("# B")
        results = scan_skill_directories([str(skill_dir)])
        assert len(results) == 2
        names = {r.name for r in results}
        assert names == {"skill-a", "skill-b"}

    def test_skips_nonexistent_directory(self):
        results = scan_skill_directories(["/nonexistent/path"])
        assert results == []

    def test_discovers_nested_skills(self, skill_dir: Path):
        nested = skill_dir / "category" / "nested-skill"
        nested.mkdir(parents=True)
        (nested / "SKILL.md").write_text("# Nested")
        results = scan_skill_directories([str(skill_dir)])
        assert len(results) == 1
        assert results[0].name == "nested-skill"

    def test_empty_directory(self, skill_dir: Path):
        results = scan_skill_directories([str(skill_dir)])
        assert results == []

    def test_multiple_directories(self, skill_dir: Path):
        dir_a = skill_dir / "dir-a"
        dir_b = skill_dir / "dir-b"
        dir_a.mkdir()
        dir_b.mkdir()
        (dir_a / "SKILL.md").write_text("# A")
        sub_b = dir_b / "sub"
        sub_b.mkdir()
        (sub_b / "SKILL.md").write_text("# B")
        results = scan_skill_directories([str(dir_a), str(dir_b)])
        assert len(results) == 2


class TestSkillRuntimeContext:
    """Tests for preparing skill instructions for runtime execution."""

    async def test_prepare_runtime_context_returns_instructions_and_metadata(
        self, skill_dir: Path
    ) -> None:
        skill_subdir = skill_dir / "runtime-skill"
        skill_subdir.mkdir()
        (skill_subdir / "SKILL.md").write_text(
            "---\n"
            "name: runtime-skill\n"
            "description: Runtime helper\n"
            "allowed_tools: [bash]\n"
            "requires_approval: true\n"
            "---\n\n"
            "# Runtime Instructions\n\nDo the runtime work."
        )
        db = Database(":memory:")
        await db.initialize()
        try:
            service = SkillService(db)
            await service.reload_skills([str(skill_dir)])

            context = await service.prepare_runtime_context("runtime-skill")

            assert context["available"] is True
            assert "# Runtime Instructions" in context["instructions"]
            assert context["metadata"]["description"] == "Runtime helper"
            assert context["metadata"]["allowed_tools"] == ["bash"]
            assert context["metadata"]["requires_approval"] is True
        finally:
            await db.close()

    async def test_prepare_runtime_context_reports_missing_skill(self) -> None:
        db = Database(":memory:")
        await db.initialize()
        try:
            context = await SkillService(db).prepare_runtime_context("missing")
            assert context["available"] is False
            assert "not registered" in context["error"]
        finally:
            await db.close()
