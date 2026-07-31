from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable


@dataclass(frozen=True, slots=True)
class DeckItem:
    """One keyboard-selectable item in a NEXUS command deck."""

    value: str
    label: str
    description: str = ""
    badge: str = ""
    group: str = ""


@dataclass(slots=True)
class DeckState:
    """Focus-independent state machine for provider/model/settings overlays.

    The TUI owns all arrow/enter/escape handling, so Termux never depends on
    prompt_toolkit widget focus to navigate a list.
    """

    title: str
    items: list[DeckItem]
    on_select: Callable[[DeckItem], object]
    hint: str = "↑↓ select   ← back   →/Enter confirm   Esc close"
    intro: str = ""
    searchable: bool = False
    query: str = ""
    selected: int = 0
    page_size: int = 9
    empty_text: str = "No matching items"
    _filtered: list[DeckItem] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        self.refresh()

    @property
    def filtered(self) -> list[DeckItem]:
        return self._filtered

    @property
    def current(self) -> DeckItem | None:
        if not self._filtered:
            return None
        self.selected = max(0, min(self.selected, len(self._filtered) - 1))
        return self._filtered[self.selected]

    def refresh(self) -> None:
        previous = self.current.value if self.current else None
        query = self.query.casefold().strip()
        if query:
            self._filtered = [
                item
                for item in self.items
                if query in " ".join(
                    (item.value, item.label, item.description, item.badge, item.group)
                ).casefold()
            ]
        else:
            self._filtered = list(self.items)

        if not self._filtered:
            self.selected = 0
            return

        if previous:
            for index, item in enumerate(self._filtered):
                if item.value == previous:
                    self.selected = index
                    break
            else:
                self.selected = 0
        else:
            self.selected = 0

    def move(self, delta: int) -> None:
        if not self._filtered:
            return
        self.selected = (self.selected + delta) % len(self._filtered)

    def home(self) -> None:
        self.selected = 0

    def end(self) -> None:
        if self._filtered:
            self.selected = len(self._filtered) - 1

    def page(self, delta: int) -> None:
        if not self._filtered:
            return
        self.selected = max(0, min(len(self._filtered) - 1, self.selected + delta * self.page_size))

    def set_query(self, text: str) -> None:
        if not self.searchable:
            return
        self.query = text
        self.refresh()

    def type_text(self, text: str) -> None:
        if self.searchable and text and text.isprintable():
            self.query += text
            self.refresh()

    def backspace(self) -> bool:
        """Delete one query character; return False when caller should go back."""
        if self.searchable and self.query:
            self.query = self.query[:-1]
            self.refresh()
            return True
        return False

    @classmethod
    def from_rows(
        cls,
        *,
        title: str,
        rows: Iterable[tuple[str, str, str, str]],
        on_select: Callable[[DeckItem], object],
        searchable: bool = False,
        hint: str | None = None,
    ) -> "DeckState":
        return cls(
            title=title,
            items=[DeckItem(*row) for row in rows],
            on_select=on_select,
            searchable=searchable,
            hint=hint or "↑↓ select   ← back   →/Enter confirm   Esc close",
        )
