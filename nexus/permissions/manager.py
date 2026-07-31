from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable

from nexus.permissions.risk import RiskLevel
from nexus.permissions.policies import AUTO_ALLOWED
from nexus.exceptions import PermissionDeniedError

Approver = Callable[[str], bool | Awaitable[bool]]


class PermissionManager:
    def __init__(self, mode: str = "balanced", approver: Approver | None = None) -> None:
        self.mode, self.approver = mode, approver

    async def authorize(self, risk: RiskLevel, description: str, *, auto_approve: bool = False) -> None:
        if risk.value in AUTO_ALLOWED[self.mode] or auto_approve:
            return
        if self.approver:
            decision = self.approver(f"{description} [risk={risk.value}]")
            if inspect.isawaitable(decision):
                decision = await decision
            if decision:
                return
        raise PermissionDeniedError(f"Approval denied or required: {description} [{risk.value}]")
