import pytest

from nexus.permissions.manager import PermissionManager
from nexus.permissions.risk import RiskLevel


@pytest.mark.asyncio
async def test_async_approver_can_allow_write():
    async def approve(description: str) -> bool:
        return "write" in description

    manager = PermissionManager("strict", approve)
    await manager.authorize(RiskLevel.WORKSPACE_WRITE, "write file")
