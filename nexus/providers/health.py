from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from enum import StrEnum
import re
from typing import Any


class ProviderState(StrEnum):
    UNCONFIGURED = "unconfigured"
    READY = "ready"
    ACTIVE = "active"
    DEGRADED = "degraded"
    AUTHENTICATION_REQUIRED = "authentication_required"
    QUOTA_LIMITED = "quota_limited"
    OFFLINE = "offline"
    QUARANTINED = "quarantined"
    UNSUPPORTED = "unsupported"


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class FailureCategory(StrEnum):
    AUTHENTICATION = "authentication"
    QUOTA = "quota"
    TIMEOUT = "timeout"
    NETWORK = "network"
    MALFORMED = "malformed_response"
    UNSUPPORTED = "unsupported"
    PROVIDER = "provider"


@dataclass(slots=True)
class ProviderHealthRecord:
    provider: str
    state: ProviderState = ProviderState.READY
    circuit_state: CircuitState = CircuitState.CLOSED
    consecutive_failures: int = 0
    total_failures: int = 0
    successes: int = 0
    last_error: str = ""
    last_category: str = ""
    last_checked_at: str = ""
    cooldown_until: str = ""
    quota_reset_at: str = ""
    opened_at: str = ""
    probe_in_flight: bool = False
    mean_latency_ms: float = 0.0
    capabilities: dict[str, Any] = field(default_factory=dict)

    def cooldown_expired(self, now: datetime | None = None) -> bool:
        if not self.cooldown_until:
            return True
        now = now or datetime.now(timezone.utc)
        try:
            return now >= datetime.fromisoformat(self.cooldown_until)
        except ValueError:
            return True

    def available(self, now: datetime | None = None) -> bool:
        if self.state in {
            ProviderState.QUARANTINED,
            ProviderState.UNSUPPORTED,
            ProviderState.AUTHENTICATION_REQUIRED,
            ProviderState.QUOTA_LIMITED,
        }:
            return False
        if self.circuit_state is CircuitState.HALF_OPEN and self.probe_in_flight:
            return False
        if self.circuit_state is CircuitState.OPEN:
            return self.cooldown_expired(now)
        return self.cooldown_expired(now)

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["state"] = self.state.value
        value["circuit_state"] = self.circuit_state.value
        value["available"] = self.available()
        return value


class ProviderHealthRegistry:
    def __init__(self, *, circuit_threshold: int = 3) -> None:
        self._records: dict[str, ProviderHealthRecord] = {}
        self.circuit_threshold = max(1, int(circuit_threshold))

    def get(self, provider: str) -> ProviderHealthRecord:
        return self._records.setdefault(provider, ProviderHealthRecord(provider))

    def begin_attempt(self, provider: str, *, now: datetime | None = None) -> bool:
        """Reserve an attempt, including a single half-open recovery probe."""

        record = self.get(provider)
        now = now or datetime.now(timezone.utc)
        if record.state in {
            ProviderState.QUARANTINED,
            ProviderState.UNSUPPORTED,
            ProviderState.AUTHENTICATION_REQUIRED,
            ProviderState.QUOTA_LIMITED,
        }:
            return False
        if record.circuit_state is CircuitState.OPEN:
            if not record.cooldown_expired(now):
                return False
            record.circuit_state = CircuitState.HALF_OPEN
            record.probe_in_flight = True
            record.last_checked_at = now.isoformat()
            return True
        if record.circuit_state is CircuitState.HALF_OPEN:
            if record.probe_in_flight:
                return False
            record.probe_in_flight = True
            record.last_checked_at = now.isoformat()
            return True
        if not record.cooldown_expired(now):
            return False
        record.last_checked_at = now.isoformat()
        return True

    def success(
        self,
        provider: str,
        *,
        capabilities: dict[str, Any] | None = None,
        latency_ms: float | None = None,
    ) -> ProviderHealthRecord:
        record = self.get(provider)
        record.state = ProviderState.ACTIVE
        record.circuit_state = CircuitState.CLOSED
        record.successes += 1
        record.consecutive_failures = 0
        record.last_error = ""
        record.last_category = ""
        record.cooldown_until = ""
        record.opened_at = ""
        record.probe_in_flight = False
        record.last_checked_at = datetime.now(timezone.utc).isoformat()
        if latency_ms is not None and latency_ms >= 0:
            if record.mean_latency_ms <= 0:
                record.mean_latency_ms = round(float(latency_ms), 3)
            else:
                # Exponential moving average avoids a large history buffer.
                record.mean_latency_ms = round(record.mean_latency_ms * 0.8 + float(latency_ms) * 0.2, 3)
        if capabilities:
            record.capabilities.update(capabilities)
        return record

    def failure(
        self,
        provider: str,
        error: Exception | str,
        *,
        category: FailureCategory | None = None,
        quota_reset_at: str = "",
    ) -> ProviderHealthRecord:
        message = str(error)
        category = category or classify_failure(message)
        record = self.get(provider)
        now = datetime.now(timezone.utc)
        record.consecutive_failures += 1
        record.total_failures += 1
        record.last_error = message[:1000]
        record.last_category = category.value
        record.last_checked_at = now.isoformat()
        record.probe_in_flight = False

        if category is FailureCategory.AUTHENTICATION:
            record.state = ProviderState.AUTHENTICATION_REQUIRED
            record.circuit_state = CircuitState.OPEN
        elif category is FailureCategory.QUOTA:
            record.state = ProviderState.QUOTA_LIMITED
            record.quota_reset_at = quota_reset_at
            record.circuit_state = CircuitState.OPEN
        elif category in {FailureCategory.TIMEOUT, FailureCategory.NETWORK}:
            record.state = ProviderState.OFFLINE
        elif category is FailureCategory.UNSUPPORTED:
            record.state = ProviderState.UNSUPPORTED
            record.circuit_state = CircuitState.OPEN
        else:
            record.state = ProviderState.DEGRADED

        transient = category in {
            FailureCategory.TIMEOUT,
            FailureCategory.NETWORK,
            FailureCategory.MALFORMED,
            FailureCategory.PROVIDER,
        }
        if transient and record.consecutive_failures >= self.circuit_threshold:
            record.circuit_state = CircuitState.OPEN
        elif record.circuit_state is CircuitState.HALF_OPEN:
            record.circuit_state = CircuitState.OPEN

        delay = min(900, 2 ** min(record.consecutive_failures + 1, 9))
        if category is FailureCategory.QUOTA and quota_reset_at:
            record.cooldown_until = quota_reset_at
        else:
            record.cooldown_until = (now + timedelta(seconds=delay)).isoformat()
        if record.circuit_state is CircuitState.OPEN and not record.opened_at:
            record.opened_at = now.isoformat()
        return record

    def quarantine(self, provider: str, reason: str) -> ProviderHealthRecord:
        record = self.get(provider)
        record.state = ProviderState.QUARANTINED
        record.circuit_state = CircuitState.OPEN
        record.probe_in_flight = False
        record.last_error = reason[:1000]
        record.last_category = "quarantined"
        record.opened_at = datetime.now(timezone.utc).isoformat()
        record.last_checked_at = record.opened_at
        return record

    def restore(self, provider: str) -> ProviderHealthRecord:
        record = self.get(provider)
        record.state = ProviderState.READY
        record.circuit_state = CircuitState.CLOSED
        record.consecutive_failures = 0
        record.last_error = ""
        record.last_category = ""
        record.cooldown_until = ""
        record.quota_reset_at = ""
        record.opened_at = ""
        record.probe_in_flight = False
        return record

    def snapshot(self) -> list[dict[str, Any]]:
        return [self._records[key].to_dict() for key in sorted(self._records)]


def classify_failure(message: str) -> FailureCategory:
    text = message.lower()
    if any(value in text for value in ("unauthorized", "forbidden", "invalid api key", "not logged in", "authentication")):
        return FailureCategory.AUTHENTICATION
    if any(value in text for value in ("quota", "usage limit", "rate limit", "credits", "429")):
        return FailureCategory.QUOTA
    if any(value in text for value in ("timeout", "timed out", "deadline exceeded")):
        return FailureCategory.TIMEOUT
    if any(value in text for value in ("network", "connection refused", "dns", "name resolution", "offline")):
        return FailureCategory.NETWORK
    if any(value in text for value in ("unsupported", "not implemented", "platform")):
        return FailureCategory.UNSUPPORTED
    if re.search(r"json|malformed|decode|schema", text):
        return FailureCategory.MALFORMED
    return FailureCategory.PROVIDER
