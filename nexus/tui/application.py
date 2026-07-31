from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
import inspect
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import textwrap
import time
from typing import Awaitable, Callable

from prompt_toolkit.application import Application
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout
from prompt_toolkit.layout.containers import (
    ConditionalContainer,
    DynamicContainer,
    Float,
    FloatContainer,
    HSplit,
    VSplit,
    Window,
)
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.dimension import D
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import Button, Dialog, Label, TextArea

from nexus import __version__
from nexus.agents import AGENTS
from nexus.app import build_runtime
from nexus.auth.store import CredentialStore
from nexus.config.loader import ensure_default_config, load_config, save_config
from nexus.config.models import ProviderConfig
from nexus.constants import DEFAULT_AUTH_PATH, DEFAULT_CONFIG_PATH, DEFAULT_SESSION_DIR
from nexus.memory.database import MemoryDatabase
from nexus.memory.manager import MemoryManager
from nexus.providers.base import Message
from nexus.providers.catalogue import ModelCatalogue, ModelInfo
from nexus.providers.registry import ProviderRegistry
from nexus.runtime.planner import Planner
from nexus.sessions.manager import SessionManager
from nexus.sessions.models import Session
from nexus.tui.commands import SlashMenuState, command_help
from nexus.tui.deck import DeckItem, DeckState
from nexus.tui.errors import classify_error
from nexus.utils.redaction import redact


SYSTEM_PROMPT = """You are NEXUS, a precise terminal engineering assistant.
Be concise, honest, and repository-aware. Never claim a file was read, a command ran,
or a test passed unless tool evidence confirms it. For ordinary chat, answer directly.
For repository changes, tell the user to use /run so the controlled agent loop can act."""

_SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


@dataclass(slots=True)
class UIState:
    provider: str
    model: str
    mode: str
    phase: str = "READY"
    busy: bool = False
    session_id: str = "new"
    started_at: float | None = None


@dataclass(slots=True)
class TimelineEntry:
    role: str
    text: str
    status: str
    created_at: str


class NexusTUIApplication:
    """Keyboard-first NEXUS terminal application tuned for narrow Termux screens.

    Interaction contract:
    - the composer wraps visually but Enter still submits;
    - submission is echoed before provider work starts;
    - `/` opens an arrow-key command menu;
    - every selectable overlay uses the same focus-independent deck state;
    - mouse reporting stays disabled so Termux owns taps and soft-keyboard behaviour.
    """

    def __init__(
        self,
        workspace: Path | None = None,
        *,
        input=None,
        output=None,
        startup_notice: str | None = None,
    ) -> None:
        ensure_default_config()
        self.workspace = (workspace or Path.cwd()).resolve()
        self.config = load_config()
        self.credentials = CredentialStore()
        self.registry = ProviderRegistry(self.config, self.credentials)
        self.catalogue = ModelCatalogue(self.config, self.credentials)
        self.state = UIState(
            provider=self.config.routing.default_provider,
            model=self.config.routing.default_model,
            mode=self.config.agent.permission_mode,
        )
        self.history: list[Message] = [Message("system", SYSTEM_PROMPT)]
        self.timeline: list[TimelineEntry] = []
        self.task_lines: list[str] = ["READY", "Type / for commands"]
        self.file_lines: list[str] = []
        self.slash_menu = SlashMenuState()
        self.deck: DeckState | None = None
        self._modal = None
        self._modal_submit: Callable[[], object] | None = None
        self._last_error = ""
        self._last_side_question = ""
        self._last_side_answer = ""
        self._streaming_index: int | None = None
        self.startup_notice = startup_notice or ""
        self.fallback_mode = bool(startup_notice or os.environ.get("NEXUS_NATIVE_FALLBACK"))
        self._input = input
        self._output = output

        self.sessions = SessionManager(DEFAULT_SESSION_DIR)
        self.session = Session(task="Interactive TUI session", provider=self.state.provider, model=self.state.model)
        self.sessions.save(self.session)
        self.state.session_id = self.session.id

        self.conversation = TextArea(
            text="",
            read_only=True,
            scrollbar=True,
            focusable=False,
            wrap_lines=True,
            style="class:conversation",
        )
        self.files = TextArea(
            read_only=True,
            scrollbar=True,
            focusable=False,
            wrap_lines=False,
            style="class:side",
        )
        self.tasks = TextArea(
            read_only=True,
            scrollbar=True,
            focusable=False,
            wrap_lines=True,
            style="class:side",
        )
        # multiline=False keeps Enter as submit. A taller window + wrap_lines=True
        # makes long phone messages flow vertically instead of scrolling sideways.
        self.composer = TextArea(
            height=D(min=2, preferred=3, max=5),
            multiline=True,
            wrap_lines=True,
            prompt=FormattedText([("class:prompt", "» ")]),
            accept_handler=self._accept_input,
            focus_on_click=True,
            style="class:composer",
        )
        self.composer.buffer.on_text_changed += self._on_composer_changed

        self.header_control = FormattedTextControl(self._header_text)
        self.phase_control = FormattedTextControl(self._phase_text)
        self.footer_control = FormattedTextControl(self._footer_text)
        self.composer_label_control = FormattedTextControl(self._composer_label_text)
        self.command_control = FormattedTextControl(self._command_menu_text)
        self.deck_control = FormattedTextControl(self._deck_text)
        self.modal_dynamic = DynamicContainer(lambda: self._modal or Window(height=0))

        self._compact_body = HSplit([
            Window(FormattedTextControl(lambda: [("class:section", " MISSION TIMELINE ")]), height=1),
            self.conversation,
        ])
        self._wide_body = VSplit([
            HSplit([
                Window(FormattedTextControl(lambda: [("class:section", " CONTEXT ")]), height=1),
                self.files,
            ], width=D(preferred=28, min=22, max=34)),
            Window(width=1, char="│", style="class:divider"),
            HSplit([
                Window(FormattedTextControl(lambda: [("class:section", " MISSION TIMELINE ")]), height=1),
                self.conversation,
            ]),
            Window(width=1, char="│", style="class:divider"),
            HSplit([
                Window(FormattedTextControl(lambda: [("class:section", " PROOF & CONTROL ")]), height=1),
                self.tasks,
            ], width=D(preferred=28, min=22, max=34)),
        ])

        app_kwargs = {}
        if input is not None:
            app_kwargs["input"] = input
        if output is not None:
            app_kwargs["output"] = output
        self.app = Application(
            layout=Layout(self._build_root(), focused_element=self.composer),
            key_bindings=self._bindings(),
            style=self._style(),
            full_screen=True,
            mouse_support=False,
            paste_mode=True,
            refresh_interval=0.08,
            before_render=self._before_render,
            **app_kwargs,
        )
        self._refresh_workspace()
        self._render_tasks()
        self._render_timeline()
        if self.startup_notice:
            self.append("system", self.startup_notice, status="RECOVERY SURFACE")

    @staticmethod
    def _style() -> Style:
        return Style.from_dict({
            "header": "#f4f1ff",
            "brand": "#b794ff bold",
            "provider": "#65e6ff bold",
            "muted": "#777486",
            "phase": "#9b96aa",
            "phase.active": "#ffc76a bold",
            "phase.ok": "#71e49b bold",
            "footer": "#706c7c",
            "footer.key": "#d9d4e7 bold",
            "section": "#b794ff bold",
            "input-label": "#9993a8",
            "divider": "#302b3c",
            "conversation": "#e8e4f0",
            "side": "#aaa4b8",
            "composer": "#f4f1ff",
            "prompt": "#b794ff bold",
            "command-menu": "#d5d0df",
            "command.selected": "#65e6ff bold reverse",
            "command.meta": "#7c768b",
            "deck": "#d5d0df",
            "deck.selected": "#65e6ff bold reverse",
            "deck.title": "#b794ff bold",
            "deck.badge": "#71e49b bold",
            "deck.meta": "#7c768b",
            "dialog": "#eeeaf6",
            "dialog frame.label": "#b794ff bold",
            "button": "#a9a3b7",
            "button.focused": "#65e6ff bold reverse",
            "text-area": "#eeeaf6",
        })

    def _terminal_width(self) -> int:
        try:
            if hasattr(self, "app"):
                return self.app.output.get_size().columns
            if self._output is not None:
                return self._output.get_size().columns
        except Exception:
            pass
        return shutil.get_terminal_size((80, 24)).columns

    def _is_wide(self) -> bool:
        return self._terminal_width() >= 108

    def _build_root(self):
        body = DynamicContainer(lambda: self._wide_body if self._is_wide() else self._compact_body)
        command_menu = ConditionalContainer(
            HSplit([
                Window(height=1, char="─", style="class:divider"),
                Window(
                    self.command_control,
                    height=lambda: min(9, max(2, len(self.slash_menu.matches) + 1)),
                    style="class:command-menu",
                    dont_extend_height=True,
                ),
            ]),
            filter=Condition(self._command_menu_open),
        )
        main = HSplit([
            Window(self.header_control, height=1, style="class:header"),
            Window(self.phase_control, height=1, style="class:phase"),
            Window(height=1, char="─", style="class:divider"),
            body,
            command_menu,
            Window(height=1, char="─", style="class:divider"),
            Window(self.composer_label_control, height=1, style="class:input-label"),
            self.composer,
            Window(self.footer_control, height=1, style="class:footer"),
        ])
        return FloatContainer(
            content=main,
            floats=[
                Float(
                    content=ConditionalContainer(
                        self.modal_dynamic,
                        filter=Condition(lambda: self._modal is not None),
                    ),
                    top=2,
                    bottom=2,
                    left=1,
                    right=1,
                    z_index=20,
                )
            ],
        )

    def _before_render(self, app: Application) -> None:
        if self._modal is None and app.layout.current_control is not self.composer.control:
            app.layout.focus(self.composer)

    def _bindings(self) -> KeyBindings:
        bindings = KeyBindings()

        @bindings.add("c-c")
        def _exit(event) -> None:
            event.app.exit()

        @bindings.add("c-p")
        def _palette(event) -> None:
            if self._modal is not None:
                return
            self.composer.buffer.set_document(Document("/", 1), bypass_readonly=True)
            self.slash_menu.update("/")
            event.app.layout.focus(self.composer)
            event.app.invalidate()

        @bindings.add("c-l")
        def _clear(event) -> None:
            if self._modal is None:
                self.timeline.clear()
                self._render_timeline()

        @bindings.add("enter", filter=Condition(self._composer_submit_enabled), eager=True)
        def _submit_composer(event) -> None:
            self._accept_input(self.composer.buffer)
            event.app.invalidate()

        menu_filter = Condition(self._command_menu_open)

        @bindings.add("up", filter=menu_filter, eager=True)
        @bindings.add("left", filter=menu_filter, eager=True)
        def _menu_previous(event) -> None:
            self.slash_menu.move(-1)
            event.app.invalidate()

        @bindings.add("down", filter=menu_filter, eager=True)
        def _menu_next(event) -> None:
            self.slash_menu.move(1)
            event.app.invalidate()

        @bindings.add("right", filter=menu_filter, eager=True)
        @bindings.add("enter", filter=menu_filter, eager=True)
        @bindings.add("tab", filter=menu_filter, eager=True)
        def _menu_choose(event) -> None:
            self._choose_slash_command()
            event.app.invalidate()

        deck_filter = Condition(self._deck_open)

        @bindings.add("up", filter=deck_filter, eager=True)
        def _deck_up(event) -> None:
            assert self.deck is not None
            self.deck.move(-1)
            event.app.invalidate()

        @bindings.add("down", filter=deck_filter, eager=True)
        def _deck_down(event) -> None:
            assert self.deck is not None
            self.deck.move(1)
            event.app.invalidate()

        @bindings.add("pageup", filter=deck_filter, eager=True)
        def _deck_page_up(event) -> None:
            assert self.deck is not None
            self.deck.page(-1)
            event.app.invalidate()

        @bindings.add("pagedown", filter=deck_filter, eager=True)
        def _deck_page_down(event) -> None:
            assert self.deck is not None
            self.deck.page(1)
            event.app.invalidate()

        @bindings.add("home", filter=deck_filter, eager=True)
        def _deck_home(event) -> None:
            assert self.deck is not None
            self.deck.home()
            event.app.invalidate()

        @bindings.add("end", filter=deck_filter, eager=True)
        def _deck_end(event) -> None:
            assert self.deck is not None
            self.deck.end()
            event.app.invalidate()

        @bindings.add("right", filter=deck_filter, eager=True)
        @bindings.add("enter", filter=deck_filter, eager=True)
        @bindings.add("tab", filter=deck_filter, eager=True)
        def _deck_choose(event) -> None:
            self._choose_deck_item()
            event.app.invalidate()

        @bindings.add("left", filter=deck_filter, eager=True)
        def _deck_back(event) -> None:
            self.close_modal()

        @bindings.add("backspace", filter=deck_filter, eager=True)
        def _deck_backspace(event) -> None:
            assert self.deck is not None
            if not self.deck.backspace():
                self.close_modal()
            event.app.invalidate()

        @bindings.add("<any>", filter=Condition(self._deck_accepts_text), eager=True)
        def _deck_type(event) -> None:
            assert self.deck is not None
            data = event.data
            if data and data.isprintable():
                self.deck.type_text(data)
                event.app.invalidate()

        @bindings.add("enter", filter=Condition(self._modal_enter_enabled), eager=True)
        def _modal_enter(event) -> None:
            if self._modal_submit is not None:
                result = self._modal_submit()
                if inspect.isawaitable(result):
                    self.spawn(result)
                event.app.invalidate()

        @bindings.add("escape", eager=True)
        def _close(event) -> None:
            if self._modal is not None:
                self.close_modal()
            elif self._command_menu_open():
                self.slash_menu.close()
                event.app.invalidate()

        @bindings.add("pageup", filter=Condition(lambda: not self._deck_open()))
        def _page_up(event) -> None:
            self.conversation.buffer.cursor_up(count=10)
            event.app.invalidate()

        @bindings.add("pagedown", filter=Condition(lambda: not self._deck_open()))
        def _page_down(event) -> None:
            self.conversation.buffer.cursor_down(count=10)
            event.app.invalidate()

        return bindings

    def _spinner(self) -> str:
        return _SPINNER[int(time.monotonic() * 12) % len(_SPINNER)] if self.state.busy else "◆"

    def _elapsed(self) -> str:
        if not self.state.busy or self.state.started_at is None:
            return ""
        return f"{max(0.0, time.monotonic() - self.state.started_at):.1f}s"

    def _clock_text(self) -> str:
        return datetime.now().astimezone().strftime("%H:%M:%S")

    def _header_text(self):
        width = self._terminal_width()
        connection = "ONLINE" if self.registry.connected(self.state.provider) else "OFFLINE"
        model = self.state.model
        if width < 92 and len(model) > 24:
            model = model[:21] + "…"
        mode = "RECOVERY" if self.fallback_mode else "CONTROL"
        if width < 66:
            return FormattedText([
                ("class:brand", " ◈ NEXUS FORGE "),
                ("class:header", __version__),
                ("class:muted", "  "),
                ("class:provider", self.state.provider),
                ("class:muted", f"  {self._clock_text()} "),
            ])
        return FormattedText([
            ("class:brand", " ◈ NEXUS FORGE "),
            ("class:muted", f"{mode}  ·  "),
            ("class:header", self.workspace.name),
            ("class:muted", "  ·  "),
            ("class:provider", f"{self.state.provider}/{model}"),
            ("class:muted", f"  ·  {connection}  ·  {self._clock_text()} "),
        ])

    def _phase_text(self):
        phase = self.state.phase.upper()
        style = "class:phase.active" if self.state.busy else "class:phase.ok"
        elapsed = self._elapsed()
        narrative = {
            "READY": "Ready for instruction",
            "QUEUED": "Contracting the request",
            "CONTACTING PROVIDER": "Opening the reasoning route",
            "STREAMING": "Composing the response",
            "PROVIDER FAILED": "Recovery options available",
        }.get(phase, phase.replace("_", " ").title())
        pieces = [(style, f"  {self._spinner()} {narrative}")]
        if elapsed:
            pieces.extend([("class:phase", f"  ·  {elapsed}")])
        pieces.extend([
            ("class:phase", f"  ·  {self.state.mode.upper()} CONTROL"),
            ("class:phase", "  ·  Enter sends"),
        ])
        return FormattedText(pieces)

    def _composer_label_text(self):
        label = " STEER MISSION " if self.state.busy else " COMMAND DECK "
        return FormattedText([
            ("class:section", label),
            ("class:muted", "  Ask naturally  ·  / commands  ·  long text wraps"),
        ])

    def _footer_text(self):
        if self._terminal_width() < 76:
            return FormattedText([
                ("class:footer.key", " /"),
                ("class:footer", " commands  "),
                ("class:footer.key", "↑↓"),
                ("class:footer", " select  "),
                ("class:footer.key", "Enter"),
                ("class:footer", " confirm  "),
                ("class:footer.key", "Ctrl+C"),
                ("class:footer", " exit "),
            ])
        return FormattedText([
            ("class:footer", f" session {self.state.session_id}   "),
            ("class:footer.key", "/"),
            ("class:footer", " commands   "),
            ("class:footer.key", "↑↓"),
            ("class:footer", " select   "),
            ("class:footer.key", "←"),
            ("class:footer", " back   "),
            ("class:footer.key", "Enter"),
            ("class:footer", " confirm   "),
            ("class:footer.key", "PgUp/PgDn"),
            ("class:footer", " scroll   "),
            ("class:footer", self._clock_text()),
        ])

    def _command_menu_open(self) -> bool:
        return self._modal is None and self.slash_menu.visible

    def _composer_submit_enabled(self) -> bool:
        return self._modal is None and not self.slash_menu.visible

    def _command_menu_text(self):
        matches = self.slash_menu.matches
        if not matches:
            return FormattedText([])
        visible_count = min(7, len(matches))
        start = max(0, min(self.slash_menu.selected - 3, len(matches) - visible_count))
        width = self._terminal_width()
        name_width = 23 if width >= 78 else 18
        fragments: list[tuple[str, str]] = []
        for index in range(start, start + visible_count):
            spec = matches[index]
            selected = index == self.slash_menu.selected
            style = "class:command.selected" if selected else "class:command-menu"
            marker = "▶" if selected else " "
            meta_width = max(8, width - name_width - 8)
            fragments.extend([
                (style, f" {marker} {spec.display:<{name_width}} "),
                (style if selected else "class:command.meta", spec.description[:meta_width]),
                (style, "\n"),
            ])
        fragments.append(("class:command.meta", "   ↑↓ select   ← previous   →/Enter choose   Esc close"))
        return FormattedText(fragments)

    def _deck_open(self) -> bool:
        return self.deck is not None and self._modal is not None

    def _deck_accepts_text(self) -> bool:
        return bool(self.deck and self.deck.searchable and self._modal is not None)

    def _modal_enter_enabled(self) -> bool:
        return self._modal is not None and self.deck is None and self._modal_submit is not None

    def _deck_text(self):
        deck = self.deck
        if deck is None:
            return FormattedText([])
        width = max(42, min(self._terminal_width() - 8, 88))
        fragments: list[tuple[str, str]] = []
        if deck.intro:
            for line in textwrap.wrap(deck.intro, width=max(24, width - 4)):
                fragments.extend([("class:deck.meta", f" {line}\n")])
            fragments.append(("class:deck.meta", "\n"))
        if deck.searchable:
            query = deck.query or "type to filter"
            qstyle = "class:deck" if deck.query else "class:deck.meta"
            fragments.extend([
                ("class:deck.title", " SEARCH  "),
                (qstyle, query),
                ("class:deck.meta", f"   {len(deck.filtered)}/{len(deck.items)}\n"),
                ("class:deck.meta", " " + "─" * max(10, width - 4) + "\n"),
            ])
        rows = deck.filtered
        if not rows:
            fragments.append(("class:deck.meta", f"  {deck.empty_text}\n"))
        else:
            visible = min(deck.page_size, len(rows))
            start = max(0, min(deck.selected - visible // 2, len(rows) - visible))
            label_width = 28 if width >= 72 else 20
            for index in range(start, start + visible):
                item = rows[index]
                selected = index == deck.selected
                style = "class:deck.selected" if selected else "class:deck"
                marker = "▶" if selected else " "
                badge = f" [{item.badge}]" if item.badge else ""
                label = (item.label + badge)[:label_width]
                meta_width = max(10, width - label_width - 8)
                fragments.extend([
                    (style, f" {marker} {label:<{label_width}} "),
                    (style if selected else "class:deck.meta", item.description[:meta_width]),
                    (style, "\n"),
                ])
        fragments.extend([
            ("class:deck.meta", " " + "─" * max(10, width - 4) + "\n"),
            ("class:deck.meta", f" {deck.hint}"),
        ])
        return FormattedText(fragments)

    def _on_composer_changed(self, _buffer: Buffer) -> None:
        self.slash_menu.update(self.composer.text)
        if hasattr(self, "app"):
            self.app.invalidate()

    def _choose_slash_command(self) -> None:
        spec = self.slash_menu.current
        if spec is None:
            return
        self.slash_menu.close()
        if spec.takes_argument:
            text = spec.name + " "
            self.composer.buffer.set_document(Document(text, len(text)), bypass_readonly=True)
            self.app.layout.focus(self.composer)
            return
        self.composer.buffer.set_document(Document("", 0), bypass_readonly=True)
        self.spawn(self.handle_command(spec.name))

    def _choose_deck_item(self) -> None:
        if self.deck is None or self.deck.current is None:
            return
        result = self.deck.on_select(self.deck.current)
        if inspect.isawaitable(result):
            self.spawn(result)

    @staticmethod
    def _set_textarea(widget: TextArea, text: str) -> None:
        widget.buffer.set_document(Document(text, cursor_position=len(text)), bypass_readonly=True)

    def _recent_session_lines(self) -> list[str]:
        rows: list[str] = []
        try:
            for session in self.sessions.list():
                if session.id == self.session.id:
                    continue
                title = (session.task or "Untitled mission").strip().replace("\n", " ")
                rows.append(f"  ◇ {title[:42]:<42}  {session.status.upper()}")
                if len(rows) == 3:
                    break
        except Exception:
            return []
        return rows

    def _home_lines(self, width: int) -> list[str]:
        compact = width < 64
        mascot = [
            "             ◆",
            "        ╭╲╭─────╮╱╮",
            "      ╭─┤ │ ● ● │ ├─╮",
            "      │ │ ╰─ ᴗ ─╯ │ │",
            "      ╰─┤  ╭─◈─╮  ├─╯",
            "        ╰──┤ N ├──╯",
            "           ╰───╯",
            "       NEXI // OPERATOR CORE",
        ]
        if compact:
            mascot = [
                "          ◆",
                "     ╭╲╭───╮╱╮",
                "   ╭─┤│● ●│├─╮",
                "   │ ╰─ᴗ─╯ │",
                "   ╰─╮ ◈ ╭─╯",
                "     ╰─N─╯",
                "   NEXI // CORE",
            ]
        lines = [
            "",
            "  NEXUS FORGE // MISSION HOME",
            "  Terminal intelligence that gets things done.",
            "  Intelligence with a spine. Evidence governs action.",
            "",
            *mascot,
            "",
            f"  ENGINE      {self.state.provider}/{self.state.model}",
            f"  WORKSPACE   {self.workspace}",
            f"  CONTROL     {self.state.mode.upper()} · risky actions ask first",
            "  MEMORY      sessions · checkpoints · recovery ready",
            "",
            "  START A MISSION",
            "  01 BUILD    implement or refactor with tests and evidence",
            "  02 INSPECT  map architecture, risks, and gaps",
            "  03 DEBUG    reproduce a failure and prove the repair",
            "",
            "  /run TASK · /providers · /mission · /help",
        ]
        recent = self._recent_session_lines()
        if recent:
            lines.extend(["", "  RECENT MISSIONS", *recent])
        if self.fallback_mode:
            lines.extend([
                "",
                "  RECOVERY SURFACE ACTIVE",
                "  Native state was preserved. Continue here while the native surface recovers.",
            ])
        return [line[:width] for line in lines]

    def _timeline_lines(self, entry: TimelineEntry, width: int) -> list[str]:
        content_width = max(20, width - 5)
        time_label = entry.created_at
        status = entry.status.upper() if entry.status else "READY"
        role = entry.role.lower()
        if role == "user":
            lines = [f"›  {entry.text.strip()}", f"   REQUEST · {status} · {time_label}"]
            return [line[:width] for line in lines]

        glyph = "●"
        title = "NEXUS"
        if role == "system":
            glyph, title = "◆", "SYSTEM"
        elif role == "tool":
            glyph, title = "●", "TOOL"
        elif status in {"FAILED", "ERROR"}:
            glyph, title = "×", "RECOVERY"
        elif status in {"DONE", "COMPLETE", "VERIFIED"}:
            glyph = "✓"
        elif status in {"THINKING", "STREAMING", "RUNNING"}:
            glyph = self._spinner()

        heading = f"{glyph}  {title} · {status} · {time_label}"
        lines = [heading]
        paragraphs = entry.text.splitlines() or [""]
        for paragraph_index, paragraph in enumerate(paragraphs):
            wrapped = textwrap.wrap(
                paragraph,
                width=content_width,
                replace_whitespace=False,
                drop_whitespace=False,
                break_long_words=True,
                break_on_hyphens=False,
            ) or [""]
            for line_index, line in enumerate(wrapped):
                connector = "└" if paragraph_index == len(paragraphs) - 1 and line_index == len(wrapped) - 1 else "│"
                lines.append(f"   {connector} {line}")
        return [line[:width] for line in lines]

    def _render_timeline(self) -> None:
        width = max(32, self._terminal_width() - 2)
        if not self.timeline:
            lines = self._home_lines(width)
        else:
            lines = []
            for entry in self.timeline:
                lines.extend(self._timeline_lines(entry, width))
                lines.append("")
        text = "\n".join(lines)
        self._set_textarea(self.conversation, text)
        self.conversation.buffer.cursor_position = len(self.conversation.text)

    def _render_tasks(self) -> None:
        self._set_textarea(self.tasks, "\n".join(self.task_lines))

    def _refresh_workspace(self) -> None:
        ignored = {".git", ".nexus", "__pycache__", ".pytest_cache", "dist", "build"}
        lines = [self.workspace.name]
        count = 0
        try:
            for path in sorted(self.workspace.rglob("*")):
                if any(part in ignored for part in path.parts):
                    continue
                relative = path.relative_to(self.workspace)
                depth = len(relative.parts) - 1
                if depth > 3:
                    continue
                prefix = "  " * depth + ("▸ " if path.is_dir() else "· ")
                lines.append(prefix + relative.name)
                count += 1
                if count >= 120:
                    lines.append("… map truncated")
                    break
        except OSError as exc:
            lines.append(f"Unable to map workspace: {exc}")
        self.file_lines = lines
        self._set_textarea(self.files, "\n".join(lines))

    def _accept_input(self, buffer: Buffer) -> bool:
        text = buffer.text.strip()
        if not text:
            return True
        command = text.split(maxsplit=1)[0].lower() if text.startswith("/") else ""
        if self.state.busy and command not in {"/btw", "/side"}:
            self.state.phase = "BUSY · CURRENT TASK STILL RUNNING"
            self.app.invalidate()
            return True

        buffer.set_document(Document("", 0), bypass_readonly=True)
        self.slash_menu.close()
        echoed = False
        if not text.startswith("/"):
            self.append("user", text, status="SENT")
            echoed = True
            self.set_phase("queued", True)
        else:
            if command in {"/run", "/plan"} and " " in text:
                self.append("user", text, status="QUEUED")
                echoed = True
                self.set_phase("queued", True)
        self.spawn(self.handle_input(text, echoed=echoed))
        return True

    def spawn(self, awaitable: Awaitable) -> None:
        self.app.create_background_task(awaitable)

    def set_phase(self, phase: str, busy: bool | None = None) -> None:
        self.state.phase = phase.upper()
        if busy is not None:
            if busy and not self.state.busy:
                self.state.started_at = time.monotonic()
            if not busy:
                self.state.started_at = None
            self.state.busy = busy
        self.app.invalidate()

    def append(self, role: str, text: str, *, status: str = "") -> None:
        self.timeline.append(
            TimelineEntry(
                role=role,
                text=text.rstrip(),
                status=status,
                created_at=datetime.now().strftime("%H:%M"),
            )
        )
        self._render_timeline()

    def begin_stream(self) -> None:
        self.timeline.append(
            TimelineEntry(
                role="assistant",
                text="Waiting for provider…",
                status="THINKING",
                created_at=datetime.now().strftime("%H:%M"),
            )
        )
        self._streaming_index = len(self.timeline) - 1
        self._render_timeline()

    def stream_chunk(self, chunk: str) -> None:
        if self._streaming_index is None:
            self.begin_stream()
        assert self._streaming_index is not None
        entry = self.timeline[self._streaming_index]
        if entry.status == "THINKING":
            entry.text = ""
        entry.status = "STREAMING"
        entry.text += chunk
        self.set_phase("streaming", True)
        self._render_timeline()

    def finish_stream(self, *, failed: bool = False) -> str:
        if self._streaming_index is None:
            return ""
        entry = self.timeline[self._streaming_index]
        if entry.text == "Waiting for provider…":
            entry.text = "No response content was returned."
        entry.status = "FAILED" if failed else "DONE"
        result = entry.text
        self._streaming_index = None
        self._render_timeline()
        return result

    async def handle_input(self, text: str, *, echoed: bool = False) -> None:
        if text.startswith("/"):
            await self.handle_command(text, echoed=echoed)
            return
        await self.chat(text, echoed=echoed)

    async def chat(self, text: str, *, echoed: bool = False) -> None:
        if not echoed:
            self.append("user", text, status="SENT")
        self.history.append(Message("user", text))
        self.sessions.append(self.session, "user", {"content": text})
        self.set_phase("contacting provider", True)
        router, _, _, _ = build_runtime(
            self.config,
            self.workspace,
            self.state.provider,
            self.state.model,
            credentials=self.credentials,
        )
        self.begin_stream()
        try:
            async for chunk in router.stream(self.history):
                self.stream_chunk(chunk)
            content = self.finish_stream()
            self.history.append(Message("assistant", content))
            self.sessions.append(self.session, "assistant", {"content": content})
            self.set_phase("ready", False)
        except Exception as exc:
            self.finish_stream(failed=True)
            self.show_error(exc)
            self.set_phase("provider failed", False)

    async def handle_command(self, raw: str, *, echoed: bool = False) -> None:
        command, _, argument = raw.partition(" ")
        command = command.lower()
        argument = argument.strip()
        if command in {"/exit", "/quit", "/q"}:
            self.app.exit()
        elif command in {"/help", "/commands"}:
            self.show_help_dialog()
        elif command in {"/connect", "/credentials", "/edit-provider", "/provider-settings"}:
            self.show_provider_deck(connect=True)
        elif command == "/models":
            await self.show_model_dialog()
        elif command == "/providers":
            self.show_provider_deck(connect=False)
        elif command == "/provider":
            if argument:
                await self.switch_provider(argument)
            else:
                self.show_provider_deck(connect=False)
        elif command == "/model":
            if argument:
                self.set_model(argument)
            else:
                await self.show_model_dialog()
        elif command == "/provider-test":
            target = argument or self.state.provider
            self.set_phase(f"testing {target}", True)
            try:
                models = await self.catalogue.list(target)
                self.append("system", f"{target} is ready. {len(models)} model(s) discovered.", status="READY")
                self.set_phase("ready", False)
            except Exception as exc:
                self.show_error(exc)
                self.set_phase("provider failed", False)
        elif command == "/provider-add":
            name = argument.strip().lower()
            if not name:
                self.append("system", "Usage: /provider-add NAME", status="HELP")
            elif name in self.registry.names():
                self.append("system", f"Provider already exists: {name}", status="ERROR")
            else:
                self.config.providers[name] = ProviderConfig(
                    display_name=name.replace("-", " ").title(),
                    api_key_env=f"{name.upper().replace('-', '_')}_API_KEY",
                    default_model="configured-model",
                )
                save_config(self.config)
                self.registry = ProviderRegistry(self.config, self.credentials)
                self.catalogue = ModelCatalogue(self.config, self.credentials)
                self.append("system", f"Created {name}. Edit its endpoint in the native Provider Studio or configuration file.", status="CREATED")
        elif command == "/provider-remove":
            name = argument.strip().lower()
            if not name:
                self.append("system", "Usage: /provider-remove NAME", status="HELP")
            elif name not in self.config.providers:
                self.append("system", "Only custom provider profiles can be removed.", status="ERROR")
            else:
                self.config.providers.pop(name, None)
                self.credentials.delete(name)
                save_config(self.config)
                self.registry = ProviderRegistry(self.config, self.credentials)
                self.catalogue = ModelCatalogue(self.config, self.credentials)
                self.append("system", f"Removed custom provider profile: {name}", status="REMOVED")
        elif command == "/run":
            await self.run_agent(argument, echoed=echoed)
        elif command == "/plan":
            await self.run_plan(argument, echoed=echoed)
        elif command in {"/btw", "/side"}:
            await self.ask_side_question(argument)
        elif command == "/status":
            self.append("system", self.status_text(), status="STATUS")
        elif command == "/doctor":
            self.append("system", self.doctor_text(), status="DIAGNOSTICS")
        elif command == "/sessions":
            self.show_sessions_deck()
        elif command in {"/new", "/clear-session"}:
            self.new_session()
        elif command == "/clear":
            self.timeline.clear()
            self._render_timeline()
        elif command == "/permissions":
            if argument:
                self.set_permissions(argument)
            else:
                self.show_permissions_deck()
        elif command == "/index":
            self._refresh_workspace()
            self.append("system", "Repository map refreshed.", status="INDEXED")
        elif command == "/tools":
            self.show_tools_deck()
        elif command == "/agents":
            self.show_agents_deck()
        elif command == "/memory":
            self.show_memory()
        else:
            self.append("system", f"Unknown command: {command}. Type / to browse commands.", status="ERROR")

    async def ask_side_question(self, question: str) -> None:
        question = question.strip()
        if not question:
            if self._last_side_answer:
                self.show_message_dialog(
                    "Quick question · ephemeral",
                    f"{self._last_side_question}\n\n{self._last_side_answer}\n\nNot saved to session history.",
                )
            else:
                self.show_message_dialog(
                    "Quick question",
                    "Usage: /btw QUESTION\n\nThis side exchange is not saved to session history.",
                )
            return

        router, _, _, _ = build_runtime(
            self.config,
            self.workspace,
            self.state.provider,
            self.state.model,
            credentials=self.credentials,
        )
        side_history = [
            Message(
                "system",
                (
                    "Answer this quick side question briefly using the supplied "
                    "conversation. You have no tools in this panel and must not "
                    "claim to inspect files, run commands, or change the active task."
                ),
            ),
            *self.history[-24:],
            Message("user", question),
        ]
        try:
            response = await router.complete(side_history, temperature=0.1)
        except Exception as exc:
            self.show_message_dialog(
                "Quick question failed",
                f"{redact(str(exc))}\n\nThe main task was not changed.",
            )
            return
        self._last_side_question = question
        self._last_side_answer = response.content
        self.show_message_dialog(
            "Quick question · ephemeral",
            f"{question}\n\n{response.content}\n\nNot saved to session history.",
        )

    async def run_plan(self, task: str, *, echoed: bool = False) -> None:
        if not task:
            self.set_phase("ready", False)
            self.append("system", "Usage: /plan TASK", status="HELP")
            return
        if not echoed:
            self.append("user", f"/plan {task}", status="QUEUED")
        self.set_phase("planning", True)
        router, _, _, _ = build_runtime(
            self.config,
            self.workspace,
            self.state.provider,
            self.state.model,
            credentials=self.credentials,
        )
        try:
            plan = await Planner(router).plan(task)
            self.append("assistant", json.dumps(plan, indent=2, ensure_ascii=False), status="PLAN READY")
            self.set_phase("ready", False)
        except Exception as exc:
            self.show_error(exc)
            self.set_phase("plan failed", False)

    async def run_agent(self, task: str, *, echoed: bool = False) -> None:
        if not task:
            self.set_phase("ready", False)
            self.append("system", "Usage: /run TASK", status="HELP")
            return
        if not echoed:
            self.append("user", f"/run {task}", status="QUEUED")
        self.set_phase("understanding", True)
        self.task_lines = ["● UNDERSTAND", "○ PLAN", "○ ACT", "○ VERIFY"]
        self._render_tasks()
        _, _, _, orchestrator = build_runtime(
            self.config,
            self.workspace,
            self.state.provider,
            self.state.model,
            approver=self.request_approval,
            credentials=self.credentials,
        )
        try:
            def status(message: str) -> None:
                self.task_lines.append(f"› {message}")
                self._render_tasks()
                self.set_phase(message, True)

            session = await orchestrator.run(
                task,
                self.state.provider,
                self.state.model,
                auto_approve=self.state.mode == "autonomous",
                on_status=status,
            )
            final = next((event.data.get("content", "") for event in reversed(session.events) if event.type == "final"), "")
            self.append("assistant", final or "Agent completed without a final message.", status="COMPLETED")
            self.task_lines.append("● COMPLETED")
            self.set_phase("ready", False)
        except Exception as exc:
            self.task_lines.append("× FAILED")
            self.show_error(exc)
            self.set_phase("agent failed", False)
        self._render_tasks()

    async def switch_provider(self, provider: str) -> None:
        if not provider:
            self.show_provider_deck(connect=False)
            return
        if provider not in self.registry.names():
            self.append("system", f"Unknown provider: {provider}", status="ERROR")
            return
        self.state.provider = provider
        self.state.model = self.registry.default_model(provider)
        self.config.routing.default_provider = provider
        self.config.routing.default_model = self.state.model
        save_config(self.config)
        self.session.provider = provider
        self.session.model = self.state.model
        self.sessions.save(self.session)
        self.append("system", f"Provider switched to {provider}. Model: {self.state.model}", status="ACTIVE")
        self.app.invalidate()

    def set_model(self, model: str) -> None:
        if not model:
            self.spawn(self.show_model_dialog())
            return
        self.state.model = model
        self.config.routing.default_provider = self.state.provider
        self.config.routing.default_model = model
        save_config(self.config)
        self.session.model = model
        self.sessions.save(self.session)
        self.append("system", f"Model selected: {self.state.provider}:{model}", status="ACTIVE")
        self.app.invalidate()

    def set_permissions(self, mode: str) -> None:
        if mode not in {"strict", "balanced", "autonomous"}:
            self.append("system", "Usage: /permissions strict|balanced|autonomous", status="HELP")
            return
        self.state.mode = mode
        self.config.agent.permission_mode = mode
        save_config(self.config)
        self.append("system", f"Permission mode set to {mode}.", status="ACTIVE")
        self.app.invalidate()

    def new_session(self) -> None:
        self.history = [Message("system", SYSTEM_PROMPT)]
        self.timeline.clear()
        self.session = Session(task="Interactive TUI session", provider=self.state.provider, model=self.state.model)
        self.sessions.save(self.session)
        self.state.session_id = self.session.id
        self.append("system", "New session started.", status="READY")

    def status_text(self) -> str:
        return "\n".join([
            f"Provider: {self.state.provider}",
            f"Model: {self.state.model}",
            f"Credential: {'saved or environment' if self.registry.connected(self.state.provider) else 'missing'}",
            f"Permission mode: {self.state.mode}",
            f"Workspace: {self.workspace}",
            f"Session: {self.state.session_id}",
            f"Config: {DEFAULT_CONFIG_PATH}",
            f"Credentials: {DEFAULT_AUTH_PATH} (0600; not encrypted)",
        ])

    def doctor_text(self) -> str:
        rows = [
            ("python", platform.python_version()),
            ("platform", platform.platform()),
            ("git", shutil.which("git") or "missing"),
            ("ripgrep", shutil.which("rg") or "Python fallback"),
            ("sqlite", sqlite3.sqlite_version),
            ("provider", f"{self.state.provider} {'connected' if self.registry.connected(self.state.provider) else 'credential missing'}"),
            ("workspace", "writable" if self.workspace.exists() and self.workspace.is_dir() else "invalid"),
        ]
        return "NEXUS DOCTOR\n\n" + "\n".join(f"{name:<12} {value}" for name, value in rows)

    def show_sessions_deck(self) -> None:
        sessions = self.sessions.list()[:30]
        rows = [
            DeckItem(
                value=s.id,
                label=s.id,
                description=f"{s.provider}:{s.model} · {s.task[:34]}",
                badge=s.status,
            )
            for s in sessions
        ]
        if not rows:
            self.show_message_dialog("Sessions", "No sessions saved.")
            return

        def choose(item: DeckItem) -> None:
            self.close_modal()
            self.append("system", f"Session {item.value}\n{item.description}", status=item.badge.upper())

        self.open_deck(DeckState(
            title="SESSIONS",
            items=rows,
            on_select=choose,
            searchable=True,
            intro="Browse saved sessions. Selecting one shows its summary; resume support remains explicit and non-destructive.",
        ))

    def show_tools_deck(self) -> None:
        _, tools, _, _ = build_runtime(self.config, self.workspace, "mock", "nexus-mock", credentials=self.credentials)
        descriptors = tools.descriptors()
        rows = [
            DeckItem(
                value=item["name"],
                label=item["name"],
                description=item["description"],
                badge=item["risk"],
            )
            for item in descriptors
        ]

        def choose(item: DeckItem) -> None:
            self.close_modal()
            self.show_message_dialog(item.label, f"Risk: {item.badge}\n\n{item.description}")

        self.open_deck(DeckState(title="TOOLS", items=rows, on_select=choose, searchable=True))

    def show_agents_deck(self) -> None:
        rows = [DeckItem(value=name, label=name, description=desc) for name, desc in AGENTS.items()]

        def choose(item: DeckItem) -> None:
            self.close_modal()
            self.show_message_dialog(f"Agent · {item.label}", item.description)

        self.open_deck(DeckState(title="AGENTS", items=rows, on_select=choose, searchable=True))

    def show_memory(self) -> None:
        from nexus.constants import DEFAULT_DB_PATH
        manager = MemoryManager(MemoryDatabase(DEFAULT_DB_PATH))
        records = manager.list(20)
        self.append(
            "system",
            "\n".join(f"{row['id']}  {row['content']}" for row in records) if records else "Memory is empty.",
            status="MEMORY",
        )

    async def request_approval(self, description: str) -> bool:
        loop = asyncio.get_running_loop()
        decision: asyncio.Future[bool] = loop.create_future()

        def resolve(value: bool) -> None:
            if not decision.done():
                decision.set_result(value)
            self.close_modal()

        self.open_deck(DeckState(
            title="APPROVAL REQUIRED",
            items=[
                DeckItem("deny", "Deny", "Safe default; no change is performed", "RECOMMENDED"),
                DeckItem("approve", "Approve once", "Allow this one operation", "ONE-TIME"),
            ],
            on_select=lambda item: resolve(item.value == "approve"),
            intro=description,
            searchable=False,
        ))
        return await decision

    def show_error(self, exc: Exception) -> None:
        card = classify_error(exc)
        self._last_error = redact(f"{type(exc).__name__}: {exc}")
        self.append("system", f"{card.summary}\n\nNext: {card.action}", status=card.title.upper())
        self.show_message_dialog(card.title, f"{card.summary}\n\n{card.action}")

    def open_deck(self, deck: DeckState) -> None:
        self.deck = deck
        self._modal_submit = None
        body_height = min(15, max(7, len(deck.filtered) + (5 if deck.searchable else 4)))
        self._modal = Dialog(
            title=deck.title,
            body=Window(
                self.deck_control,
                height=D(preferred=body_height, min=7, max=17),
                style="class:deck",
                always_hide_cursor=True,
            ),
            buttons=[],
            modal=True,
            width=D(preferred=min(88, max(52, self._terminal_width() - 4))),
        )
        self.app.invalidate()

    def close_modal(self) -> None:
        self.deck = None
        self._modal = None
        self._modal_submit = None
        self.app.layout.focus(self.composer)
        self.app.invalidate()

    def show_message_dialog(self, title: str, text: str) -> None:
        body = TextArea(
            text=text,
            read_only=True,
            focusable=False,
            scrollbar=True,
            wrap_lines=True,
            height=D(preferred=12, min=4, max=18),
        )
        self.deck = None
        self._modal_submit = self.close_modal
        self._modal = Dialog(
            title=title,
            body=body,
            buttons=[Button(text="Close", handler=self.close_modal)],
            modal=True,
            width=D(preferred=min(82, max(48, self._terminal_width() - 6))),
        )
        self.app.invalidate()

    def show_help_dialog(self) -> None:
        self.show_message_dialog("Commands", command_help())

    def show_provider_deck(self, *, connect: bool) -> None:
        rows: list[DeckItem] = []
        for name in self.registry.names():
            connected = self.registry.connected(name)
            rows.append(DeckItem(
                value=name,
                label=name,
                description="Select to connect" if connect or not connected else "Select to activate",
                badge="CONNECTED" if connected else "NO KEY",
            ))

        def choose(item: DeckItem) -> object:
            provider = item.value
            if connect or not self.registry.connected(provider):
                if self.registry.env_name(provider) is None:
                    self.close_modal()
                    return self.switch_provider(provider)
                self.show_key_dialog(provider)
                return None
            self.close_modal()
            return self.switch_provider(provider)

        title = "CONNECT PROVIDER" if connect else "PROVIDERS"
        intro = "Use arrows only. Enter activates a connected provider or opens secure credential entry."
        self.open_deck(DeckState(title=title, items=rows, on_select=choose, searchable=True, intro=intro))

    def show_permissions_deck(self) -> None:
        descriptions = {
            "strict": "Read-first; approve all writes and commands",
            "balanced": "Approve risky work; safe reads run directly",
            "autonomous": "Allow bounded workspace actions automatically",
        }
        rows = [
            DeckItem(mode, mode, descriptions[mode], "ACTIVE" if mode == self.state.mode else "")
            for mode in ("strict", "balanced", "autonomous")
        ]

        def choose(item: DeckItem) -> None:
            self.set_permissions(item.value)
            self.close_modal()

        self.open_deck(DeckState(
            title="PERMISSION MODE",
            items=rows,
            on_select=choose,
            intro="The active mode controls when NEXUS must ask before using tools.",
        ))

    def show_key_dialog(self, provider: str) -> None:
        key_input = TextArea(
            password=True,
            multiline=False,
            height=1,
            prompt="API key: ",
            focus_on_click=True,
            accept_handler=lambda _buffer: save(),
        )

        def save() -> None:
            key = key_input.text.strip()
            if not key:
                self.show_message_dialog("Credential missing", "Paste the API key into the masked field, then press Enter.")
                return
            self.close_modal()
            self.spawn(self.connect_provider(provider, key))

        self.deck = None
        self._modal_submit = save
        self._modal = Dialog(
            title=f"CONNECT {provider.upper()}",
            body=HSplit([
                Label("Paste the key below. It is masked and never printed in logs."),
                key_input,
                Label("Enter: test & save    Esc: cancel    File mode: 0600"),
            ]),
            buttons=[Button("Test & Save", handler=save), Button("Cancel", handler=self.close_modal)],
            modal=True,
            width=D(preferred=min(74, max(50, self._terminal_width() - 6))),
        )
        self.app.layout.focus(key_input)
        self.app.invalidate()

    async def connect_provider(self, provider: str, key: str) -> None:
        self.set_phase(f"testing {provider}", True)
        previous = self.credentials.get(provider)
        self.credentials.set(provider, key)
        self.registry = ProviderRegistry(self.config, self.credentials)
        self.catalogue = ModelCatalogue(self.config, self.credentials)
        try:
            models = await self.catalogue.list(provider)
            self.state.provider = provider
            self.state.model = models[0].id if models else self.registry.default_model(provider)
            self.config.routing.default_provider = provider
            self.config.routing.default_model = self.state.model
            save_config(self.config)
            self.append(
                "system",
                f"{provider} connected. {len(models)} model(s) discovered. Active model: {self.state.model}",
                status="CONNECTED",
            )
            self.set_phase("ready", False)
            await self.show_model_dialog(prefetched=models)
        except Exception as exc:
            if previous:
                self.credentials.set(provider, previous)
            else:
                self.credentials.delete(provider)
            self.registry = ProviderRegistry(self.config, self.credentials)
            self.catalogue = ModelCatalogue(self.config, self.credentials)
            self.show_error(exc)
            self.set_phase("connection failed", False)

    async def show_model_dialog(self, prefetched: list[ModelInfo] | None = None) -> None:
        self.set_phase("fetching models", True)
        try:
            models = prefetched if prefetched is not None else await self.catalogue.list(self.state.provider)
        except Exception as exc:
            self.show_error(exc)
            self.set_phase("model fetch failed", False)
            return
        if not models:
            self.show_message_dialog("No models found", f"{self.state.provider} returned no selectable models.")
            self.set_phase("ready", False)
            return
        rows: list[DeckItem] = []
        for model in models[:300]:
            context = f"{model.context_length:,} ctx" if model.context_length else ""
            rows.append(DeckItem(
                value=model.id,
                label=model.name,
                description=model.id,
                badge="ACTIVE" if model.id == self.state.model else context,
            ))

        def choose(item: DeckItem) -> None:
            self.set_model(item.value)
            self.close_modal()

        self.set_phase("ready", False)
        self.open_deck(DeckState(
            title=f"MODELS · {self.state.provider}",
            items=rows,
            on_select=choose,
            searchable=True,
            intro=f"{len(models)} models discovered. Type to filter; arrows navigate; Enter selects.",
        ))

    async def run_async(self) -> None:
        await self.app.run_async()

    def run(self) -> None:
        self.app.run()


def run_tui(workspace: Path | None = None, *, startup_notice: str | None = None) -> None:
    NexusTUIApplication(workspace, startup_notice=startup_notice).run()
