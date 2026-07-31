from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import StrEnum
import math
import time
from typing import Any

from nexus.runtime.kernel_v4 import StrategyMode, StrategyProfile


BUDGET_PROTOCOL = "NEXUS_MISSION_BUDGET_V1"


class BudgetMetric(StrEnum):
    CYCLES = "cycles"
    PROVIDER_CALLS = "provider_calls"
    TOOL_CALLS = "tool_calls"
    WORKSPACE_WRITES = "workspace_writes"
    SHELL_CALLS = "shell_calls"
    NETWORK_CALLS = "network_calls"
    ESTIMATED_TOKENS = "estimated_tokens"
    ELAPSED_SECONDS = "elapsed_seconds"


class BudgetExceeded(RuntimeError):
    def __init__(self, metric: BudgetMetric, used: int | float, limit: int | float) -> None:
        self.metric = metric
        self.used = used
        self.limit = limit
        super().__init__(f"Mission budget exceeded for {metric.value}: used={used}, limit={limit}")


@dataclass(frozen=True, slots=True)
class MissionBudgetLimits:
    cycles: int
    provider_calls: int
    tool_calls: int
    workspace_writes: int
    shell_calls: int
    network_calls: int
    estimated_tokens: int
    elapsed_seconds: int

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


@dataclass(slots=True)
class MissionBudgetUsage:
    cycles: int = 0
    provider_calls: int = 0
    tool_calls: int = 0
    workspace_writes: int = 0
    shell_calls: int = 0
    network_calls: int = 0
    estimated_tokens: int = 0

    def to_dict(self, *, elapsed_seconds: float = 0.0) -> dict[str, int | float]:
        value: dict[str, int | float] = asdict(self)
        value[BudgetMetric.ELAPSED_SECONDS.value] = round(max(0.0, elapsed_seconds), 3)
        return value


def limits_for_strategy(strategy: StrategyProfile) -> MissionBudgetLimits:
    """Create conservative defaults that scale with the cognitive profile.

    Budgets are guardrails, not provider quotas. They prevent accidental runaway
    loops and unbounded mutation while still allowing an operator to choose a
    deeper profile for broad work.
    """

    if strategy.mode is StrategyMode.FAST:
        return MissionBudgetLimits(
            cycles=max(6, strategy.max_cycles),
            provider_calls=max(6, strategy.max_cycles),
            tool_calls=12,
            workspace_writes=2,
            shell_calls=4,
            network_calls=3,
            estimated_tokens=max(40_000, strategy.context_budget * 5),
            elapsed_seconds=5 * 60,
        )
    if strategy.mode is StrategyMode.DEEP:
        return MissionBudgetLimits(
            cycles=max(32, strategy.max_cycles),
            provider_calls=max(32, strategy.max_cycles),
            tool_calls=128,
            workspace_writes=32,
            shell_calls=48,
            network_calls=24,
            estimated_tokens=max(800_000, strategy.context_budget * 16),
            elapsed_seconds=4 * 60 * 60,
        )
    return MissionBudgetLimits(
        cycles=max(16, strategy.max_cycles),
        provider_calls=max(16, strategy.max_cycles),
        tool_calls=48,
        workspace_writes=12,
        shell_calls=20,
        network_calls=10,
        estimated_tokens=max(240_000, strategy.context_budget * 10),
        elapsed_seconds=60 * 60,
    )


def estimate_tokens(value: str) -> int:
    # A deliberately conservative local estimate. Actual provider usage, when
    # exposed, replaces this estimate through consume_provider_response().
    return max(0, math.ceil(len(value.encode("utf-8")) / 4))


class MissionBudget:
    def __init__(self, limits: MissionBudgetLimits) -> None:
        self.limits = limits
        self.usage = MissionBudgetUsage()
        self.started_monotonic = time.monotonic()
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.last_violation: dict[str, Any] | None = None

    @property
    def elapsed_seconds(self) -> float:
        return max(0.0, time.monotonic() - self.started_monotonic)

    def _limit_for(self, metric: BudgetMetric) -> int | float:
        return getattr(self.limits, metric.value)

    def _used_for(self, metric: BudgetMetric) -> int | float:
        if metric is BudgetMetric.ELAPSED_SECONDS:
            return self.elapsed_seconds
        return getattr(self.usage, metric.value)

    def _check(self, metric: BudgetMetric) -> None:
        used = self._used_for(metric)
        limit = self._limit_for(metric)
        if used <= limit:
            return
        self.last_violation = {"metric": metric.value, "used": used, "limit": limit}
        raise BudgetExceeded(metric, used, limit)

    def check_time(self) -> None:
        self._check(BudgetMetric.ELAPSED_SECONDS)

    def consume_cycle(self) -> None:
        self.check_time()
        self.usage.cycles += 1
        self._check(BudgetMetric.CYCLES)

    def consume_provider_call(self, *, prompt: str = "", response: Any | None = None) -> None:
        self.check_time()
        self.usage.provider_calls += 1
        self._check(BudgetMetric.PROVIDER_CALLS)
        if prompt:
            self.usage.estimated_tokens += estimate_tokens(prompt)
        if response is not None:
            self.consume_provider_response(response)
        else:
            self._check(BudgetMetric.ESTIMATED_TOKENS)

    def consume_provider_response(self, response: Any) -> None:
        raw = dict(getattr(response, "raw", None) or {})
        response_usage = getattr(response, "usage", None)
        usage = response_usage if isinstance(response_usage, dict) and response_usage else (
            raw.get("usage") or raw.get("token_usage") or raw.get("tokenUsage") or {}
        )
        actual = 0
        if isinstance(usage, dict):
            for key in ("total_tokens", "totalTokens", "input_tokens", "output_tokens", "prompt_tokens", "completion_tokens"):
                value = usage.get(key)
                if isinstance(value, (int, float)) and value > 0:
                    actual += int(value)
            # When total_tokens is supplied, avoid adding input/output twice.
            total = usage.get("total_tokens", usage.get("totalTokens"))
            if isinstance(total, (int, float)) and total > 0:
                actual = int(total)
        if actual <= 0:
            actual = estimate_tokens(str(getattr(response, "content", "") or ""))
        self.usage.estimated_tokens += actual
        self._check(BudgetMetric.ESTIMATED_TOKENS)

    def consume_tool(self, descriptor: dict[str, Any]) -> None:
        self.check_time()
        self.usage.tool_calls += 1
        self._check(BudgetMetric.TOOL_CALLS)
        risk = str(descriptor.get("risk") or "read_only")
        name = str(descriptor.get("name") or "")
        if risk in {"workspace_write", "system_change", "destructive"}:
            self.usage.workspace_writes += 1
            self._check(BudgetMetric.WORKSPACE_WRITES)
        if name == "shell":
            self.usage.shell_calls += 1
            self._check(BudgetMetric.SHELL_CALLS)
        if name in {"http_get", "web_search"}:
            self.usage.network_calls += 1
            self._check(BudgetMetric.NETWORK_CALLS)

    def remaining(self) -> dict[str, int | float]:
        values: dict[str, int | float] = {}
        for metric in BudgetMetric:
            values[metric.value] = max(0, self._limit_for(metric) - self._used_for(metric))
        return values

    def utilisation(self) -> float:
        ratios: list[float] = []
        for metric in BudgetMetric:
            limit = float(self._limit_for(metric))
            if limit <= 0:
                continue
            ratios.append(min(1.0, float(self._used_for(metric)) / limit))
        return round(max(ratios, default=0.0), 4)

    def snapshot(self) -> dict[str, Any]:
        return {
            "protocol": BUDGET_PROTOCOL,
            "startedAt": self.started_at,
            "limits": self.limits.to_dict(),
            "usage": self.usage.to_dict(elapsed_seconds=self.elapsed_seconds),
            "remaining": self.remaining(),
            "utilisation": self.utilisation(),
            "violation": dict(self.last_violation or {}),
        }
