"""Memory and tool bank: the full-screen view opened with ``hauhau --bank``.

The layout follows one screen: a menu bar (Tools underlined), Memory and Tools
tabs, the permanent-memory lines, a two-column grid of tool cards beside their
descriptions, then CPU, RAM and whether llama-server answers. The prompt at
the bottom filters those lists. It does not run a shell and it does not start
the model server.
"""

from __future__ import annotations

import getpass
import json
import socket
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.css.query import NoMatches
from textual.widgets import Input, Static

from .audit import Audit
from .brain import Brain
from .config import Config, ConfigError, load
from .profiler import probe
from .tools import build_registry
from .tools.base import Tool

# Chosen against the dark bank this screen is built to match: a blue-black
# field, a green menu underline, and a green "up" for the server.
BG = "#1b1d26"
MENU_BG = "#23252f"
GREEN = "#3dce8e"
BLUE = "#7aa2f7"
CARD = "#2a2e38"
CARD_EDGE = "#3e4454"
CARD_ON = "#343a48"
FG = "#f4f5f8"
MUTED = "#c5c8d4"
BAR = "#3a4154"
OFF = "#f7768e"

_COLUMNS = 2

# One white glyph per tool, in the terminal's own colour. The names that are
# not listed get a dot, which is enough to keep an unknown tool in the grid.
_GLYPHS = {
    "shell": "⌨",
    "read_file": "☰",
    "write_file": "✎",
    "edit_file": "✎",
    "list_dir": "▤",
    "grep": "⌕",
    "find": "⌕",
    "web_fetch": "⬡",
    "ui": "▣",
    "rag_query": "◉",
    "rag_write": "✎",
    "note_lesson": "✎",
    "skill": "⚒",
    "journal_search": "◷",
    "agenda": "◷",
    "person": "☺",
    "brief": "☰",
}

_MENUS = ("File", "Edit", "View", "Tools", "Window", "Help")
_TABS = ("Memory", "Tools")

_HELP = (
    "arrows    move between tool cards\n"
    "tab       Memory tab, then Tools tab\n"
    "/         filter memories and tools\n"
    "escape    leave the filter\n"
    "q         leave the bank\n"
    "ctrl+c    leave the bank"
)


@dataclass(frozen=True)
class BankTool:
    name: str
    glyph: str
    description: str


@dataclass(frozen=True)
class BankSnapshot:
    memories: tuple[str, ...]
    tools: tuple[BankTool, ...]
    cpu: str
    ram: str
    server_online: bool
    user: str
    host: str


def _chip(text: str, limit: int = 28) -> str:
    flat = " ".join(text.split())
    if len(flat) > limit:
        return flat[: limit - 1] + "…"
    return flat or "(empty)"


def _groups(items: list[str], size: int = 3) -> list[list[str]]:
    return [items[index : index + size] for index in range(0, len(items), size)]


def _memory_line(group: list[str]) -> str:
    if not group:
        return "Searchable Memory: (none stored yet)"
    return "Searchable Memory: [" + ", ".join(_chip(item) for item in group) + "]"


def _tools_line(tools: list[BankTool]) -> str:
    if not tools:
        return "Searchable Tools: (none)"
    names = [_chip(tool.name, 24) for tool in tools[:6]]
    extra = f", +{len(tools) - 6}" if len(tools) > 6 else ""
    return "Searchable Tools: [" + ", ".join(names) + extra + "]"


def memory_content(memories: list[str], tools: list[BankTool]) -> Content:
    """The upper block: Permanent Memory, then Tool Bank, in that order."""
    groups = _groups(memories)
    top = groups[:2] or [[]]
    # The bank repeats a memory line under its own heading, the same shape as
    # the screen this view is modelled on. A third group is used when present
    # so the line is not a copy of the one just above it.
    bank_group = groups[2] if len(groups) > 2 else (groups[0] if groups else [])
    lines = [
        Content("Permanent Memory").stylize("bold"),
        *[Content(_memory_line(group)).stylize(MUTED) for group in top],
        Content(""),
        Content("Tool Bank").stylize("bold"),
        Content(_memory_line(bank_group)).stylize(MUTED),
        Content(_tools_line(tools)).stylize(MUTED),
    ]
    return Content("\n").join(lines)


def stats_content(cpu: str, ram: str, server_online: bool) -> Content:
    server = "Online" if server_online else "Offline"
    server_style = GREEN if server_online else OFF

    def pair(label: str, value: str, style: str) -> Content:
        return Content(f"{label:<10}").stylize(style) + Content(value).stylize(style)

    lines = [
        Content("System Stats").stylize("bold"),
        pair("CPU:", cpu, "bold"),
        pair("Memory:", ram, "bold"),
        pair("Server:", server, f"bold {server_style}"),
    ]
    return Content("\n").join(lines)


def _bank_tool(tool: Tool) -> BankTool:
    return BankTool(
        name=tool.name,
        glyph=_GLYPHS.get(tool.name, "·"),
        description=" ".join(tool.description.split()),
    )


def _cpu_ghz() -> str:
    """Clock from ``/proc/cpuinfo``, or '' where that file does not exist."""
    try:
        text = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    for line in text.splitlines():
        if not line.lower().startswith("cpu mhz"):
            continue
        raw = line.split(":", 1)[1].strip()
        try:
            return f"{float(raw) / 1000:.1f} GHz"
        except ValueError:
            return ""
    return ""


def _server_online(url: str) -> bool:
    """True when llama-server's ``/health`` answers. Never starts one.

    A short timeout and no proxy: a dead port must not hold the bank open,
    and a system proxy must not see the request.
    """
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url.rstrip("/") + "/health", timeout=0.4) as response:
            body = json.loads(response.read().decode("utf-8", "replace") or "{}")
    except (OSError, json.JSONDecodeError, ValueError, TimeoutError):
        return False
    return isinstance(body, dict) and body.get("status") == "ok"


def load_snapshot(cfg: Config) -> BankSnapshot:
    """Tools from the registry, memories only when a brain file already exists.

    Opening the bank must not create ``brain.db``. A missing file means there
    is nothing to show, not that this view should start a new store.
    """
    audit = Audit(cfg.audit_path, "bank", enabled=False)
    brain: Brain | None = None
    memories: list[str] = []
    if cfg.brain.enabled and Path(cfg.db_path).is_file():
        brain = Brain(cfg, audit)
    try:
        if brain is not None:
            memories = [hit.text for hit in brain.store.recent(limit=12)]
        tools = tuple(_bank_tool(tool) for tool in build_registry(cfg, audit, brain=brain).tools())
    finally:
        if brain is not None:
            brain.close()
    profile = probe()
    cpu = _cpu_ghz() or _chip(profile.cpu or "unknown", 32)
    ram = f"{profile.ram_gb:g} GB" if profile.ram_gb else "unknown"
    host = socket.gethostname().split(".")[0] or "host"
    return BankSnapshot(
        memories=tuple(memories),
        tools=tools,
        cpu=cpu,
        ram=ram,
        server_online=_server_online(cfg.model.server_url),
        user=getpass.getuser() or "user",
        host=host,
    )


class MenuItem(Static):
    def __init__(self, name: str, *, active: bool = False) -> None:
        classes = "menu-item active" if active else "menu-item"
        super().__init__(name, id=f"menu-{name.lower()}", classes=classes)
        self.menu_name = name

    def on_click(self) -> None:
        self.app.set_menu(self.menu_name)


class TabItem(Static):
    def __init__(self, name: str, *, active: bool = False) -> None:
        classes = "tab active" if active else "tab"
        super().__init__(name, id=f"tab-{name.lower()}", classes=classes)
        self.tab_name = name

    def on_click(self) -> None:
        self.app.set_tab(self.tab_name)


class ToolCard(Static):
    def __init__(self, index: int, tool: BankTool) -> None:
        super().__init__(f"{tool.glyph}\n\n{tool.name}", id=f"card-{index}", classes="card")
        self.index = index
        self.tool = tool

    def on_click(self) -> None:
        self.app.select_tool(self.index)


class DescRow(Horizontal):
    def __init__(self, index: int, tool: BankTool) -> None:
        super().__init__(id=f"desc-{index}", classes="desc-row")
        self.index = index
        self.tool = tool

    def compose(self) -> ComposeResult:
        # Content, not a markup string: a description may contain brackets.
        yield Static(Content(self.tool.name), classes="desc-name")
        yield Static(Content(self.tool.description), classes="desc-text")

    def on_click(self) -> None:
        self.app.select_tool(self.index)


class BankApp(App[None]):
    """The bank. ``snapshot`` is everything the screen draws."""

    TITLE = "Hauhau"
    CSS = f"""
    Screen {{
        background: {BG};
        color: {FG};
    }}
    #menu {{
        height: 1;
        background: {MENU_BG};
        padding: 0 1;
    }}
    .menu-item {{
        width: auto;
        padding: 0 1;
        color: {MUTED};
    }}
    .menu-item.active {{
        color: {GREEN};
        text-style: bold underline;
    }}
    #tabs {{
        height: 1;
        background: {BG};
    }}
    .tab {{
        width: auto;
        padding: 0 2;
        color: #8b919e;
    }}
    .tab.active {{
        background: #2c313c;
        color: {FG};
        text-style: bold;
    }}
    #memory-block {{
        height: auto;
        padding: 1 2 0 2;
    }}
    #split {{
        height: 1fr;
        padding: 0 1;
    }}
    #grid-wrap {{
        width: 3fr;
        height: 1fr;
    }}
    #grid-title {{
        height: 1;
        padding: 0 1;
        color: {MUTED};
    }}
    #cards {{
        height: 1fr;
        layout: grid;
        grid-size: {_COLUMNS};
        grid-gutter: 1;
        padding: 0 1 0 0;
    }}
    .card {{
        height: 7;
        content-align: center middle;
        text-align: center;
        background: {CARD};
        border: round {CARD_EDGE};
        color: {FG};
    }}
    .card.selected {{
        background: {CARD_ON};
        border: round #c5cad6;
        text-style: bold;
    }}
    #desc {{
        width: 2fr;
        height: 1fr;
    }}
    #desc-title {{
        height: 1;
        background: {BAR};
        padding: 0 1;
        color: {FG};
        text-style: bold;
    }}
    .col-tool {{
        width: 16;
    }}
    .col-desc {{
        width: 1fr;
    }}
    #desc-rows {{
        height: 1fr;
        padding: 0 0 0 0;
    }}
    .desc-row {{
        height: auto;
        padding: 0 1;
    }}
    .desc-row.selected {{
        background: {BAR};
        text-style: bold;
    }}
    .desc-name {{
        width: 16;
        color: {FG};
    }}
    .desc-text {{
        width: 1fr;
        color: {MUTED};
    }}
    #note {{
        height: 1fr;
        padding: 1 1;
        color: {MUTED};
    }}
    #stats {{
        height: auto;
        padding: 0 2 1 2;
    }}
    #prompt-line {{
        dock: bottom;
        height: 1;
        background: {BG};
        padding: 0 1;
    }}
    #prompt-user {{
        width: auto;
        color: {BLUE};
    }}
    #prompt-at {{
        width: auto;
        color: {GREEN};
    }}
    #prompt-path {{
        width: auto;
        color: {FG};
    }}
    #prompt {{
        width: 1fr;
        height: 1;
        border: none;
        background: {BG};
        padding: 0;
        color: {FG};
    }}
    #prompt:focus {{
        border: none;
    }}
    """

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("q", "leave", "Quit"),
        Binding("ctrl+c", "quit", "Quit", priority=True),
        Binding("left", "move(-1)", priority=True),
        Binding("right", "move(1)", priority=True),
        Binding("up", "move(-2)", priority=True),
        Binding("down", "move(2)", priority=True),
        Binding("tab", "next_tab", priority=True),
        Binding("slash", "focus_filter", priority=True),
        Binding("escape", "blur_filter", priority=True),
    ]

    def __init__(self, snapshot: BankSnapshot) -> None:
        super().__init__()
        self.snapshot = snapshot
        self.query_text = ""
        self.selected = 0
        self.menu = "Tools"
        self.tab = "Memory"
        self.desc_on = True

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        # Letters and arrows belong to the filter while it is focused. ctrl+c
        # stays a quit because that binding does not go through this list.
        typing = isinstance(self.focused, Input)
        blocked = action in {"move", "leave", "focus_filter", "next_tab"}
        return not (typing and blocked)

    def compose(self) -> ComposeResult:
        with Horizontal(id="menu"):
            for name in _MENUS:
                yield MenuItem(name, active=name == "Tools")
        with Horizontal(id="tabs"):
            for name in _TABS:
                yield TabItem(name, active=name == "Memory")
        yield Static(id="memory-block")
        with Horizontal(id="split"):
            with Vertical(id="grid-wrap"):
                yield Static("Tool", id="grid-title")
                yield VerticalScroll(id="cards")
            with Vertical(id="desc"):
                with Horizontal(id="desc-title"):
                    yield Static("Tool", classes="col-tool")
                    yield Static("Description", classes="col-desc")
                yield VerticalScroll(id="desc-rows")
                yield Static("", id="note")
        yield Static(id="stats")
        with Horizontal(id="prompt-line"):
            yield Static(self.snapshot.user, id="prompt-user")
            yield Static("@" + self.snapshot.host, id="prompt-at")
            yield Static(":~$ ", id="prompt-path")
            yield Input(id="prompt")

    async def on_mount(self) -> None:
        self.query_one("#note").display = False
        await self._fill()

    def set_menu(self, name: str) -> None:
        self.menu = name
        for item in _MENUS:
            self.query_one(f"#menu-{item.lower()}").set_class(item == name, "active")
        if name == "View":
            self.desc_on = not self.desc_on
        else:
            self.desc_on = True
        self.query_one("#desc").display = self.desc_on
        self._show_note()

    def set_tab(self, name: str) -> None:
        self.tab = name
        for item in _TABS:
            self.query_one(f"#tab-{item.lower()}").set_class(item == name, "active")
        # The Memory tab is the whole bank, lists included. Tools keeps the
        # cards and drops the prose above them.
        self.query_one("#memory-block").display = name == "Memory"

    def select_tool(self, index: int) -> None:
        shown = self._shown_tools()
        if not shown:
            return
        self.selected = max(0, min(index, len(shown) - 1))
        self._mark_selection()

    def action_leave(self) -> None:
        self.exit()

    def action_move(self, delta: int) -> None:
        self.select_tool(self.selected + int(delta))

    def action_next_tab(self) -> None:
        order = list(_TABS)
        self.set_tab(order[(order.index(self.tab) + 1) % len(order)])

    def action_focus_filter(self) -> None:
        self.query_one("#prompt", Input).focus()

    def action_blur_filter(self) -> None:
        if isinstance(self.focused, Input):
            self.screen.set_focus(None)

    async def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "prompt":
            return
        self.query_text = event.value
        self.selected = 0
        await self._fill()

    def _shown_tools(self) -> list[BankTool]:
        needle = self.query_text.strip().lower()
        tools = list(self.snapshot.tools)
        if not needle:
            return tools
        return [
            tool
            for tool in tools
            if needle in tool.name.lower() or needle in tool.description.lower()
        ]

    def _shown_memories(self) -> list[str]:
        needle = self.query_text.strip().lower()
        memories = list(self.snapshot.memories)
        if not needle:
            return memories
        return [item for item in memories if needle in item.lower()]

    async def _fill(self) -> None:
        tools = self._shown_tools()
        memories = self._shown_memories()
        self.query_one("#memory-block", Static).update(memory_content(memories, tools))
        self.query_one("#stats", Static).update(
            stats_content(self.snapshot.cpu, self.snapshot.ram, self.snapshot.server_online)
        )
        if self.selected >= len(tools):
            self.selected = 0
        cards = self.query_one("#cards", VerticalScroll)
        keep_filter = isinstance(self.focused, Input)
        await cards.remove_children()
        if tools:
            await cards.mount(*[ToolCard(index, tool) for index, tool in enumerate(tools)])
        else:
            await cards.mount(Static("No tools match.", id="empty"))
        await self._fill_descriptions(tools)
        self._mark_selection()
        if keep_filter:
            self.query_one("#prompt", Input).focus()

    async def _fill_descriptions(self, tools: list[BankTool]) -> None:
        rows = self.query_one("#desc-rows", VerticalScroll)
        await rows.remove_children()
        if not tools:
            await rows.mount(Static("No tools match.", classes="desc-text"))
            return
        await rows.mount(*[DescRow(index, tool) for index, tool in enumerate(tools)])

    def _show_note(self) -> None:
        notes = {
            "File": "q leaves the bank. Nothing is started and nothing is written.",
            "Edit": "The line at the bottom filters the lists. It does not run a command.",
            "View": "The description column is hidden." if not self.desc_on else "The description column is shown.",
            "Window": "The bank is this terminal. There is no second window.",
            "Help": _HELP,
        }
        note = self.query_one("#note", Static)
        rows = self.query_one("#desc-rows")
        title = self.query_one("#desc-title")
        if self.menu == "Tools":
            note.display = False
            rows.display = True
            title.display = True
            return
        title.display = self.menu == "Help"
        rows.display = False
        note.display = True
        note.update(notes.get(self.menu, ""))

    def _mark_selection(self) -> None:
        for card in self.query(ToolCard):
            card.set_class(card.index == self.selected, "selected")
        for row in self.query(DescRow):
            row.set_class(row.index == self.selected, "selected")
        try:
            card = self.query_one(f"#card-{self.selected}", ToolCard)
        except NoMatches:
            return
        card.scroll_visible(animate=False)


def run_bank(args: object) -> int:
    """Load config, draw the bank, return a process exit code."""
    try:
        cfg, _warnings = load(getattr(args, "config", None))
    except (FileNotFoundError, ConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    data_dir = getattr(args, "data_dir", None)
    if data_dir:
        cfg.logging.data_dir = data_dir
    if getattr(args, "no_brain", False):
        cfg.brain.enabled = False
    server_url = getattr(args, "server_url", None)
    if server_url:
        cfg.model.server_url = server_url
    BankApp(load_snapshot(cfg)).run()
    return 0
