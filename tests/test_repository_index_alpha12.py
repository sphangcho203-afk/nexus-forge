from pathlib import Path

import pytest

from nexus.tools.repository import RepositoryMapTool


@pytest.mark.asyncio
async def test_repository_map_ignores_generated_tooling_caches(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("project", encoding="utf-8")
    for directory in (".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox"):
        path = tmp_path / directory
        path.mkdir()
        (path / "README.md").write_text("cache", encoding="utf-8")

    result = await RepositoryMapTool(tmp_path).run()

    assert result.ok is True
    assert result.output.splitlines() == ["README.md"]
