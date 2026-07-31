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
    consecutive_failures: int = 0
    successes: int = 0
    last_error: str = ""
    last_category: str = ""
    last_checked_at: str = ""
    cooldown_until: str = ""
    quota_reset_at: str = ""
    capabilities: dict[str, Any] = field(default_factory=dict)

    def available(self, now: datetime | None = None) -> bool:
        if self.state in {ProviderState.QUARANTINED, ProviderState.UNSUPPORTED, ProviderState.AUTHENTICATION_REQUIRED}:
            return False
        if not self.cooldown_until:
            return True
        now = now or datetime.now(timezone.utc)
        try:
            return now >= datetime.fromisoformat(self.cooldown_until)
        except ValueError:
            return True

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["state"] = self.state.value
        value["available"] = self.available()
        return value


class ProviderHealthRegistry:
    def __init__(self) -> None:
        self._records: dict[str, ProviderHealthRecord] = {}

    def get(self, provider: str) -> ProviderHealthRecord:
        return self._records.setdefault(provider, ProviderHealthRecord(provider))

    def success(self, provider: str, *, capabilities: dict[str, Any] | None = None) -> ProviderHealthRecord:
        record = self.get(provider)
        record.state = ProviderState.ACTIVE
        record.successes += 1
        record.consecutive_failures = 0
        record.last_error = ""
        record.last_category = ""
        record.cooldown_until = ""
        record.last_checked_at = datetime.now(timezone.utc).isoformat()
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
        record.consecutive_failures += 1
        record.last_error = message[:1000]
        record.last_category = category.value
        record.last_checked_at = datetime.now(timezone.utc).isoformat()
        if category is FailureCategory.AUTHENTICATION:
            record.state = ProviderState.AUTHENTICATION_REQUIRED
        elif category is FailureCategory.QUOTA:
            record.state = ProviderState.QUOTA_LIMITED
            record.quota_reset_at = quota_reset_at
        elif category in {FailureCategory.TIMEOUT, FailureCategory.NETWORK}:
            record.state = ProviderState.OFFLINE
        elif category is FailureCategory.UNSUPPORTED:
            record.state = ProviderState.UNSUPPORTED
        else:
            record.state = ProviderState.DEGRADED
        delay = min(300, 2 ** min(record.consecutive_failures, 8))
        record.cooldown_until = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()
        return record

    def quarantine(self, provider: str, reason: str) -> ProviderHealthRecord:
        record = self.get(provider)
        record.state = ProviderState.QUARANTINED
        record.last_error = reason[:1000]
        record.last_category = "quarantined"
        record.last_checked_at = datetime.now(timezone.utc).isoformat()
        return record

    def restore(self, provider: str) -> ProviderHealthRecord:
        record = self.get(provider)
        record.state = ProviderState.READY
        record.consecutive_failures = 0
        record.last_error = ""
        record.last_category = ""
        record.cooldown_until = ""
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
