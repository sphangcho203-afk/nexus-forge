"""NEXUS fallback terminal interface.

The package intentionally avoids importing Prompt Toolkit at module import time.
Lightweight modules such as :mod:`nexus.tui.commands` are used by release
verification and documentation checks in minimal environments where optional
runtime dependencies may not be installed yet.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from nexus.tui.application import NexusTUIApplication, run_tui

__all__ = ["NexusTUIApplication", "run_tui"]


def __getattr__(name: str) -> Any:
    """Load the Prompt Toolkit application only when its public API is used."""
    if name in __all__:
        from nexus.tui.application import NexusTUIApplication, run_tui

        exports = {
            "NexusTUIApplication": NexusTUIApplication,
            "run_tui": run_tui,
        }
        value = exports[name]
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
