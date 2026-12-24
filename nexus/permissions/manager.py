from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable

from nexus.permissions.risk import RiskLevel
from nexus.permissions.policies import AUTO_ALLOWED
from nexus.exceptions import PermissionDeniedError

Approver = Callable[[str], bool | Awaitable[bool]]

# These risks must always pass through an explicit approval decision.
# A mission-level auto-approve flag is not a substitute for operator consent.
AUTO_APPROVE_NEVER = {
    RiskLevel.SYSTEM_CHANGE,
    RiskLevel.DESTRUCTIVE,
    RiskLevel.SENSITIVE,
}


class PermissionManager:
    def __init__(self, mode: str = "balanced", approver: Approver | None = None) -> None:
        if mode not in AUTO_ALLOWED:
            raise ValueError(f"Unknown permission mode: {mode}")
        self.mode, self.approver = mode, approver

    async def authorize(self, risk: RiskLevel, description: str, *, auto_approve: bool = False) -> None:
        if risk.value in AUTO_ALLOWED[self.mode]:
            return
        if auto_approve and risk not in AUTO_APPROVE_NEVER:
            return
        if self.approver:
            decision = self.approver(f"{description} [risk={risk.value}]")
            if inspect.isawaitable(decision):
                decision = await decision
            if decision:
                return
        raise PermissionDeniedError(f"Approval denied or required: {description} [{risk.value}]")
