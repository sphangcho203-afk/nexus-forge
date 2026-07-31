from __future__ import annotations

from dataclasses import dataclass

from nexus.exceptions import (
    AuthenticationError,
    ConfigurationError,
    PermissionDeniedError,
    ProviderError,
    RateLimitError,
    ToolError,
)


@dataclass(frozen=True, slots=True)
class ErrorCard:
    title: str
    summary: str
    action: str


def classify_error(exc: Exception) -> ErrorCard:
    if isinstance(exc, AuthenticationError):
        return ErrorCard("Authentication failed", str(exc), "Open /connect and replace the saved credential.")
    if isinstance(exc, RateLimitError):
        return ErrorCard("Quota or rate limit reached", str(exc), "Wait, add provider credit, or switch model/provider.")
    if isinstance(exc, PermissionDeniedError):
        return ErrorCard("Approval required", str(exc), "Change /permissions or retry after reviewing the operation.")
    if isinstance(exc, ConfigurationError):
        return ErrorCard("Configuration error", str(exc), "Open /settings or repair the configuration file.")
    if isinstance(exc, ToolError):
        return ErrorCard("Tool failed", str(exc), "Inspect the task panel, then retry with narrower instructions.")
    if isinstance(exc, ProviderError):
        return ErrorCard("Provider failed", str(exc), "Open /providers to inspect connections or switch provider.")
    return ErrorCard("NEXUS internal error", f"{type(exc).__name__}: {exc}", "Use /doctor. Technical details are kept out of the main screen.")
