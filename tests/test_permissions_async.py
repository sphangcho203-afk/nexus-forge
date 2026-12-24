import pytest

from nexus.exceptions import PermissionDeniedError
from nexus.permissions.manager import PermissionManager
from nexus.permissions.risk import RiskLevel


@pytest.mark.asyncio
async def test_async_approver_can_allow_write():
    async def approve(description: str) -> bool:
        return "write" in description

    manager = PermissionManager("strict", approve)
    await manager.authorize(RiskLevel.WORKSPACE_WRITE, "write file")


@pytest.mark.asyncio
async def test_auto_approve_allows_ordinary_workspace_write():
    manager = PermissionManager("strict")
    await manager.authorize(
        RiskLevel.WORKSPACE_WRITE, "write file", auto_approve=True
    )


@pytest.mark.parametrize(
    "risk",
    [RiskLevel.SYSTEM_CHANGE, RiskLevel.DESTRUCTIVE, RiskLevel.SENSITIVE],
)
@pytest.mark.asyncio
async def test_auto_approve_never_bypasses_critical_risks(risk):
    manager = PermissionManager("strict")
    with pytest.raises(PermissionDeniedError):
        await manager.authorize(risk, "critical operation", auto_approve=True)


@pytest.mark.asyncio
async def test_auto_approve_still_requires_explicit_approval_for_system_change():
    async def deny(_: str) -> bool:
        return False

    manager = PermissionManager("autonomous", deny)
    with pytest.raises(PermissionDeniedError):
        await manager.authorize(
            RiskLevel.SYSTEM_CHANGE, "run shell command", auto_approve=True
        )


def test_unknown_permission_mode_is_rejected():
    with pytest.raises(ValueError):
        PermissionManager("unrestricted")
