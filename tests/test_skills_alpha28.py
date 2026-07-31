import json

from nexus.skills import SkillRegistry


def test_builtin_skills_are_sorted_and_permission_declared():
    registry = SkillRegistry()
    rows = registry.list()
    assert [row.id for row in rows] == sorted(row.id for row in rows)
    assert registry.get("repository-audit").permissions == ("read_workspace",)


def test_custom_skill_loader(tmp_path):
    (tmp_path / "hello.json").write_text(json.dumps({
        "id": "hello-skill",
        "name": "Hello",
        "description": "Read a file",
        "steps": [{"tool": "read_file", "arguments": {"path": "README.md"}}],
        "permissions": ["read_workspace"],
    }), encoding="utf-8")
    registry = SkillRegistry(tmp_path)
    assert registry.get("hello-skill").steps[0].tool == "read_file"

import pytest
from nexus.permissions.manager import PermissionManager
from nexus.skills import SkillRunner
from nexus.tools.registry import ToolRegistry


@pytest.mark.asyncio
async def test_builtin_audit_skill_executes_registered_read_tools(tmp_path):
    (tmp_path / "README.md").write_text("hello", encoding="utf-8")
    registry = SkillRegistry()
    runner = SkillRunner(ToolRegistry(tmp_path, PermissionManager("autonomous")))
    result = await runner.run(registry.get("repository-audit"), auto_approve=True)
    assert result.steps
    assert result.steps[0]["tool"] == "repository_map"
