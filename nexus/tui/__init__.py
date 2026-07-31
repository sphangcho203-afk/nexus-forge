"""NEXUS terminal UI public API.

Keep imports lazy so lightweight modules such as ``nexus.tui.commands`` can be
used by release verification, documentation tooling, and tests without loading
prompt_toolkit or constructing the interactive application.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from nexus.tui.application import NexusTUIApplication as NexusTUIApplication

__all__ = ["NexusTUIApplication", "run_tui"]


def __getattr__(name: str) -> Any:
    if name in __all__:
        from nexus.tui.application import NexusTUIApplication, run_tui

        globals().update(
            NexusTUIApplication=NexusTUIApplication,
            run_tui=run_tui,
        )
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
