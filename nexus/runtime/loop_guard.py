from __future__ import annotations

import hashlib
import json
from typing import Any

from nexus.exceptions import NexusError


class LoopGuard:
    """Bound cycles, repeated actions, and semantic no-progress behaviour."""

    def __init__(self, max_iterations: int = 12, max_repeats: int = 3, max_no_progress: int = 4):
        self.max_iterations = max(1, int(max_iterations))
        self.max_repeats = max(1, int(max_repeats))
        self.max_no_progress = max(2, int(max_no_progress))
        self.counts: dict[str, int] = {}
        self.no_progress = 0
        self.last_progress_signature: str | None = None

    @staticmethod
    def _normalise(value: Any) -> Any:
        if isinstance(value, dict):
            return {str(key): LoopGuard._normalise(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
        if isinstance(value, list):
            return [LoopGuard._normalise(item) for item in value]
        if isinstance(value, str):
            return " ".join(value.split())[:4000]
        return value

    def fingerprint(self, tool: str, args: dict[str, Any]) -> str:
        payload = [str(tool).strip().lower(), self._normalise(args)]
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()

    def check(self, iteration: int, tool: str, args: dict) -> None:
        if iteration >= self.max_iterations:
            raise NexusError(f"Maximum iterations reached ({self.max_iterations})")
        key = self.fingerprint(tool, args)
        self.counts[key] = self.counts.get(key, 0) + 1
        if self.counts[key] > self.max_repeats:
            raise NexusError(f"Repeated tool call blocked: {tool}")
        if self.no_progress >= self.max_no_progress:
            raise NexusError(
                f"No-progress loop blocked after {self.no_progress} cycles. Inspect evidence and materially change strategy."
            )

    def observe(self, signature: str, *, progress: bool) -> None:
        signature = str(signature)
        if progress and signature != self.last_progress_signature:
            self.no_progress = 0
            self.last_progress_signature = signature
            return
        self.no_progress += 1
