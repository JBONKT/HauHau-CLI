"""HauTerm: a block terminal with the agent running beside it.

Warp's idea, in this project's own pieces: every command becomes a *block* -
the command echoed, its output, and a chip with the exit status and the time -
instead of one endless scrollback. The shell is a single long-lived ``zsh``
under a PTY, so ``cd``, exports and history persist between blocks.

The AI is not a separate assistant bolted on: it is the same agent, with its
tools, memory and skills, given the terminal as a second front end. Three
entry points, all of which hand it *what is actually on screen*:

============================  ==================================================
``ai <fråga>`` / ``?<fråga>``  ask in the input line, answer streams in the pane
Ctrl-G                        explain the last failure and give the fix
Ctrl-O                        propose the next command from the current state
============================  ==================================================

Design notes worth keeping:

* **Block protocol.** The shell prints an end marker carrying ``$?`` and
  ``$PWD`` (``ESC ] 1337 ; hau BEL <code> BEL <cwd> BEL``). Reading until that
  marker, rather than guessing from prompts, is what makes the exit code and
  the working directory exact - and the working directory is how ``cd`` shows
  up in the header without a second process.
* **Line mode, not a screen emulator.** Output is captured as complete lines,
  ANSI included (``Text.from_ansi`` renders it). Full-screen curses programs
  (vim, top) cannot work through this seam; the honest answer is a real
  terminal, and the hint line says so once when a command fails that way.
* **Bounded.** Blocks, lines and widgets are capped (``MAX_BLOCKS``,
  ``MAX_LINES``, ``MAX_CONSOLE_WIDGETS``/``MAX_AI_WIDGETS``), old widgets are
  removed as they fall out, and the pending-output deque has a maximum: a
  ``find /`` cannot grow the UI without limit.
* **Echo is not output.** A pty echoes what is written to it, so ``_SentText``
  drops the command and the ``printf`` that ends the block on their way back:
  each block shows its command once, and ``block_context`` - what the model
  reasons about - never contains our own plumbing.
* **One answer at a time.** A command in flight blocks a second one and the
  AI turn shares the same worker discipline as the other interfaces (a thread,
  results marshalled back to the UI thread).

Run it with ``hauhau --term``.
"""

from __future__ import annotations

import contextlib
import io
import os
import select
import signal
import subprocess
import threading
import time
import warnings
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from rich.console import Console as RichConsole
from rich.text import Text

from .agent import UI, Usage
from .platform import Capability, current, kill_process_group
from .tools import ToolResult
from .ui import ACCENT, MUTED_HEX, result_preview, sanitize, summarize_args

# One glyph for "your command", written as an escape so the source stays plain.
PROMPT_GLYPH = "\u276f"

# The end-of-command marker the shell prints: ESC ] 1337 ; hau BEL code BEL cwd
# BEL. OSC 1337 is an iTerm2 extension that plain terminals ignore, so a leak
# into a real terminal is harmless.
MARK = b"\x1b]1337;hau\x07"
BEL = b"\x07"
END_PRINTF = "printf '\\n\\033]1337;hau\\007%s\\007%s\\007' $? \"$PWD\"\n"

DEFAULT_TIMEOUT = 120.0
# How long the shell gets back from a stop before it is thrown away and
# replaced. Long enough for a slow ^C, and the reason an interrupted block
# takes ~1.5 s to return; tests lower it rather than wait.
STOP_GRACE = 1.5
# Second chance after ^C ate the end marker, then the wait for the other half
# of a marker split across two reads.
RESEND_GRACE = 1.0
MARKER_GRACE = 1.0
MAX_BLOCKS = 200
MAX_LINES = 4000
FLUSH_SECONDS = 0.12
AI_PANEL_MIN_WIDTH = 40
# Widgets the two panes keep. A block mounts three of them, so this holds more
# commands than ``MAX_BLOCKS`` remembers without letting a session grow.
MAX_CONSOLE_WIDGETS = 4 * MAX_BLOCKS
MAX_AI_WIDGETS = 400
# What the line discipline draws for a signal; not the command's output.
ECHO_NOISE = frozenset({"^C", "^\\", "^Z"})
# Bracketed-paste toggles: zsh's line editor writes these around every line it
# echoes, and they are neither output nor anything the model should ever see.
PASTE_CODES = ("\x1b[?2004h", "\x1b[?2004l")


def available() -> bool:
    """Whether textual is importable, for the CLI's error message."""
    try:
        import textual  # noqa: F401
    except ImportError:  # pragma: no cover - depends on the install
        return False
    return True


# --- blocks ---------------------------------------------------------------
@dataclass
class Block:
    """One command and everything it produced."""

    command: str
    cwd: str
    started: float
    exit_code: int | None = None
    ended: float = 0.0
    timed_out: bool = False
    interrupted: bool = False
    output: list[str] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        return self.timed_out or self.interrupted or self.exit_code not in (0, None)

    @property
    def seconds(self) -> float:
        return max(0.0, (self.ended or time.monotonic()) - self.started)

    def text(self, limit: int = MAX_LINES) -> str:
        return "\n".join(self.output[:limit])

    def status(self) -> str:
        """The chip: what happened, in one short phrase."""
        if self.timed_out:
            return "timeout"
        if self.interrupted:
            return "avbruten"
        if self.exit_code is None:
            return "okänd status"
        return "ok" if self.exit_code == 0 else f"exit {self.exit_code}"


def block_context(block: Block | None, lines: int = 40) -> str:
    """What the model needs to reason about a block, and nothing else."""
    if block is None:
        return "Inget kommando har körts än."
    tail = block.output[-lines:]
    body = "\n".join(tail) if tail else "(ingen utdata)"
    return (
        f"Katalog: {block.cwd}\n"
        f"Kommando: {block.command}\n"
        f"Status: {block.status()} efter {block.seconds:.1f}s\n"
        f"Utdata (sista {len(tail)} rader):\n{body}"
    )


def clean_line(line: str) -> str:
    """Drop carriage returns: a progress bar's latest frame is enough."""
    if "\r" not in line:
        return line
    parts = [part for part in line.split("\r") if part.strip()]
    return parts[-1] if parts else ""


def strip_echo_codes(line: str) -> str:
    """Remove the line editor's bracketed-paste toggles from a captured line."""
    if "\x1b" not in line:
        return line
    for code in PASTE_CODES:
        if code in line:
            line = line.replace(code, "")
    return line


def shell_argv(shell: str) -> list[str]:
    """How to start this shell without its rc files.

    ``-f`` is zsh's ``NO_RCS``; bash spells the same intent ``--norc --noprofile``
    and reads ``-f`` as ``noglob`` - which silently stops globs from expanding,
    so ``echo *.txt`` printed the pattern instead of the files.
    """
    name = os.path.basename(shell)
    if name == "zsh":
        return [shell, "-f"]
    if name == "bash":
        return [shell, "--norc", "--noprofile"]
    return [shell]


class _SentText:
    """Takes back what we wrote, because a pty echoes it into the output.

    Without this every block held the command twice, the ``printf`` line that
    ends the block showed up as if it were output, and - worse - both went into
    ``block_context``, so the model reasoned about our own plumbing.

    Matching is forgiving on purpose: the echo can be wrapped at the terminal
    width, so a line only has to be a *prefix* of what is left. The first line
    that is not ends the command phase (some shells echo nothing at all); the
    ``printf`` line is then dropped wherever it appears, since it is
    unmistakable.
    """

    __slots__ = ("command", "command_left", "emitted", "marker_left", "repeat")

    def __init__(self, command: str) -> None:
        self.command = command.strip()
        self.command_left = self.command
        self.marker_left = END_PRINTF.strip()
        self.emitted = False
        # zsh's line editor can draw the same line twice (the pasted text, then
        # its own redraw of the buffer), so a consumed line may be drawn again.
        self.repeat = True

    def swallow(self, line: str) -> bool:
        """True when this line is our own text coming back at us."""
        clean = strip_echo_codes(line)
        text = clean.strip()
        if not text:
            return False
        if text in ECHO_NOISE:
            return True
        # The marker line first: it arrives while the command phase is still
        # open, and judging it as output used to end that phase early.
        if self.marker_left and text.startswith(self.marker_left):
            return True
        if self.emitted or not self.repeat or not self.command:
            return False
        redraw = clean != line
        rest = self.command_left
        if not rest and not redraw:
            # The command was already taken back once and this line is not a
            # redraw: it is output, however much it looks like the command.
            self.repeat = False
            return False
        rest = rest or self.command
        if rest.startswith(text):
            self.command_left = rest[len(text):].lstrip("\r\n")
            return True
        # Something else: stop looking for the command in this block's output.
        self.command_left = ""
        self.repeat = False
        return False


class ShellDied(RuntimeError):
    """The shell process is gone; the session has to be restarted."""


class PtyShell:
    """One persistent shell under a PTY, driven one block at a time.

    ``pty.fork()`` is used rather than ``subprocess.Popen`` on the slave: only a
    child with the pty as its *controlling terminal* gets signal handling from
    the line discipline, so Ctrl-C actually reaches ``sleep 30`` instead of
    being echoed as a byte nobody reads. That is the difference between a
    terminal and a pipe.

    The reading/writing seams (``_wait_readable``, ``_read``, ``_write``) are
    methods so a test can drive the protocol with scripted bytes instead of a
    real process.
    """

    def __init__(
        self,
        cwd: str | Path | None = None,
        shell: str | None = None,
        env: dict[str, str] | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.cwd = str(cwd or Path.cwd())
        self.shell = shell or os.environ.get("SHELL") or "/bin/zsh"
        self.timeout = timeout
        self._env = env
        self._master = -1
        self._pid: int | None = None
        # One block at a time: two writers would interleave markers and every
        # reading would be wrong.
        self._lock = threading.Lock()
        self._stop_requested = False

    # --- lifecycle ----------------------------------------------------
    @property
    def alive(self) -> bool:
        if self._pid is None:
            return False
        try:
            done, _status = os.waitpid(self._pid, os.WNOHANG)
        except ChildProcessError:
            self._pid = None
            return False
        return done == 0

    def start(self) -> None:
        if self.alive:
            return
        # A shell that died leaves its pty behind; the new one must not inherit
        # that descriptor (six ``exit`` blocks used to leak six of them).
        if self._master >= 0:
            with contextlib.suppress(OSError):
                os.close(self._master)
            self._master = -1
        env = dict(os.environ if self._env is None else self._env)
        env.update(
            {
                "TERM": "dumb",
                "PAGER": "cat",
                "GIT_PAGER": "cat",
                "LESS": "-FRX",
                "HAU_TERM": "1",
                "PS1": "",
                "PROMPT": "",
                # zsh marks a prompt that follows a line without a newline with
                # a bare '%', which would land in the block as output.
                "PROMPT_EOL_MARK": "",
            }
        )
        cwd = self.cwd
        shell = self.shell
        argv = shell_argv(shell)
        try:
            # pty imports termios, which Windows does not ship. Importing it
            # at module level makes `import hauhau.term` raise
            # ModuleNotFoundError, so `hauhau --term` never reaches the
            # message in cli._pick_interface. supported() is false there, and
            # this import only runs when a pty shell is actually started.
            import pty

            # forkpty() in a threaded process is warned about on 3.12+: the child
            # must not allocate while another thread may hold a lock. Between the
            # fork and the exec this child only calls chdir() and execve(), and
            # the app starts the shell *before* its own threads (see
            # ``cli._run_term``), so the window is as small as it can be. The
            # alternative loses the controlling terminal, and with it Ctrl-C.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                pid, master = pty.fork()
        except OSError as exc:  # pragma: no cover - only on a broken host
            raise ShellDied(f"cannot open a pty: {exc}") from exc
        if pid == 0:  # pragma: no cover - this is the child, which execs at once
            try:
                os.chdir(cwd)
                os.execve(shell, argv, env)
            finally:
                os._exit(127)
        self._pid = pid
        self._master = master
        self._stop_requested = False
        self._drain_startup()

    def close(self) -> None:
        pid = self._pid
        self._pid = None
        if self._master >= 0:
            with contextlib.suppress(OSError):
                os.write(self._master, b"exit\n")
        if pid is not None:
            # Drain the pty while waiting: the shell writes its exit echo into it,
            # and a full pty buffer blocks the child before it can exit. Polling
            # waitpid() alone never saw it die, so every close() burned the full
            # 2 s deadline and then killed a shell that was about to exit
            # (measured 2212 ms before, 13 ms after).
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline and self._wait_pid(pid):
                self._drain_once()
                time.sleep(0.02)
            if self._wait_pid(pid):
                self._kill_group(pid)
        if self._master >= 0:
            with contextlib.suppress(OSError):
                os.close(self._master)
        self._master = -1

    @staticmethod
    def _wait_pid(pid: int) -> bool:
        """True while the child is still running."""
        try:
            done, _status = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            return False
        return done == 0

    @staticmethod
    def _kill_group(pid: int) -> None:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                kill_process_group(pid, sig)
            except OSError:
                return
            time.sleep(0.1)

    def restart(self) -> None:
        self.close()
        self.start()

    def interrupt(self) -> None:
        """Ctrl-C into the pty. Safe from another thread.

        The shell has the pty as its controlling terminal, so this is a real
        SIGINT to the foreground command rather than a wasted byte.
        """
        self._stop_requested = True
        self._signal_interrupt()

    # --- seams --------------------------------------------------------
    def _wait_readable(self, timeout: float) -> bool:
        if self._master < 0:
            return False
        try:
            ready, _, _ = select.select([self._master], [], [], max(0.0, timeout))
        except (OSError, ValueError) as exc:
            raise ShellDied(f"the pty is gone: {exc}") from exc
        return bool(ready)

    def _read(self) -> bytes:
        try:
            chunk = os.read(self._master, 65536)
        except OSError as exc:  # EIO once the child has exited
            raise ShellDied(f"the shell closed: {exc}") from exc
        if not chunk:
            raise ShellDied("the shell closed its output")
        return chunk

    def _write(self, data: bytes) -> None:
        if self._master < 0:
            raise ShellDied("no shell is running")
        try:
            os.write(self._master, data)
        except OSError as exc:
            raise ShellDied(f"cannot write to the shell: {exc}") from exc

    # --- running one block --------------------------------------------
    def run(
        self,
        command: str,
        *,
        on_output: Callable[[str], None] | None = None,
        timeout: float | None = None,
        interrupted: Callable[[], bool] | None = None,
    ) -> Block:
        """Run ``command`` and return the finished :class:`Block`.

        Output is delivered line by line as it arrives. The call returns when
        the shell prints its end marker, when the timeout fires, or when
        ``interrupted()``/Ctrl-C asks it to stop. Either way the shell ends up
        usable: a command that ignores the signal gets a fresh shell rather than
        leaving every later block misaligned.
        """
        with self._lock:
            self._stop_requested = False
            self.start()
            block = Block(command=command, cwd=self.cwd, started=time.monotonic())
            limit = self.timeout if timeout is None else timeout
            deadline = time.monotonic() + limit
            buffer = b""
            line_buffer = ""
            stopped_at: float | None = None
            resent = False
            marker_until: float | None = None
            sent = _SentText(command)

            def emit(line: str) -> None:
                raw = line
                line = clean_line(strip_echo_codes(line))
                if not line and raw.strip() and not raw.strip(" \t\r"):
                    return  # the line editor erasing its own line, not output
                if len(block.output) < MAX_LINES:
                    block.output.append(line)
                if on_output is not None:
                    on_output(line)

            def feed(text: str, final: bool = False) -> None:
                nonlocal line_buffer
                line_buffer += text
                while "\n" in line_buffer:
                    line, line_buffer = line_buffer.split("\n", 1)
                    if not sent.swallow(line):
                        if line.strip():
                            sent.emitted = True
                        emit(line)
                if final and line_buffer:
                    line, line_buffer = line_buffer, ""
                    if not sent.swallow(line):
                        if line.strip():
                            sent.emitted = True
                        emit(line)

            self._write(command.encode("utf-8", "replace"))
            if not command.endswith("\n"):
                self._write(b"\n")
            self._write(END_PRINTF.encode())

            while True:
                now = time.monotonic()
                if stopped_at is None:
                    if (interrupted is not None and interrupted()) or self._stop_requested:
                        block.interrupted = True
                        stopped_at = now + STOP_GRACE
                        self._signal_interrupt()
                    elif now >= deadline:
                        block.timed_out = True
                        stopped_at = now + STOP_GRACE
                        self._signal_interrupt()
                elif now >= stopped_at:
                    if not resent:
                        # ^C flushes the input line, so the printf that carries
                        # the end marker went with it. Ask again before throwing
                        # the shell away: its exports, aliases and background
                        # jobs are worth more than a restarted shell.
                        resent = True
                        stopped_at = now + RESEND_GRACE
                        with contextlib.suppress(ShellDied):
                            self._write(END_PRINTF.encode())
                        continue
                    # The signal did not reach the command, or the shell is gone:
                    # replace it so the next block starts clean.
                    feed(buffer.decode("utf-8", "replace"), final=True)
                    block.ended = now
                    self.restart()
                    return block
                wait = min(0.1, (stopped_at if stopped_at is not None else deadline) - now)
                if not self._wait_readable(max(0.0, wait)):
                    continue
                try:
                    buffer += self._read()
                except ShellDied:
                    # The command closed the shell ("exit", a crash inside it).
                    # Keep what it printed - including a last line that never got
                    # its newline - and let the next block start a new shell.
                    feed(buffer.decode("utf-8", "replace"), final=True)
                    block.ended = time.monotonic()
                    self.close()
                    return block
                if MARK in buffer:
                    head, _, tail = buffer.partition(MARK)
                    # The marker carries two BEL-terminated fields and a read
                    # boundary can fall between them: finishing on the marker
                    # alone reported the previous read's digits as the exit code
                    # and left the rest to leak into the next block.
                    if tail.count(BEL) < 2:
                        feed(head.decode("utf-8", "replace"), final=True)
                        buffer = MARK + tail
                        if marker_until is None:
                            marker_until = time.monotonic() + MARKER_GRACE
                        elif time.monotonic() >= marker_until:
                            block.exit_code, new_cwd = self._parse_marker(tail)
                            if new_cwd:
                                self.cwd = new_cwd
                                block.cwd = new_cwd
                            self._drop_trailing_blank(block)
                            block.ended = time.monotonic()
                            return block
                        continue
                    feed(head.decode("utf-8", "replace"), final=True)
                    self._drop_trailing_blank(block)
                    block.exit_code, new_cwd = self._parse_marker(tail)
                    if new_cwd:
                        self.cwd = new_cwd
                        block.cwd = new_cwd
                    block.ended = time.monotonic()
                    return block
                # Emit everything except a possible half-received marker.
                keep = len(MARK) - 1
                if len(buffer) > keep:
                    feed(buffer[:-keep].decode("utf-8", "replace"))
                    buffer = buffer[-keep:]

    @staticmethod
    def _drop_trailing_blank(block: Block) -> None:
        """The end marker prints its newline first: that blank is ours, not output."""
        if block.output and not block.output[-1]:
            block.output.pop()

    def _signal_interrupt(self) -> None:
        """Write ^C once, without touching the stop flag the loop watches."""
        if self._master < 0:
            return
        with contextlib.suppress(OSError):
            os.write(self._master, b"\x03")

    @staticmethod
    def _parse_marker(tail: bytes) -> tuple[int | None, str | None]:
        """``<code> BEL <cwd> BEL …`` -> (exit code, working directory)."""
        parts = tail.split(BEL, 2)
        try:
            code: int | None = int(parts[0].strip())
        except (ValueError, IndexError):
            code = None
        cwd = None
        if len(parts) > 1:
            text = parts[1].decode("utf-8", "replace").strip()
            cwd = text or None
        return code, cwd

    def _drain_once(self) -> None:
        """Read and discard whatever is waiting on the pty, if anything."""
        try:
            if self._wait_readable(0.02):
                self._read()
        except (ShellDied, OSError):
            return

    def _drain_startup(self) -> None:
        """Throw away anything the shell says before the first command.

        A shell started with -f/--norc prints nothing, so waiting for the whole
        0.4 s budget was a pure sleep on every start: it now stops as soon as the
        pty has been quiet for a moment.
        """
        deadline = time.monotonic() + 0.4
        quiet = 0
        while time.monotonic() < deadline:
            if not self._wait_readable(0.05):
                quiet += 1
                if quiet >= 2:  # ~100 ms with nothing to say: it has said it
                    return
                continue
            quiet = 0
            try:
                self._read()
            except ShellDied:
                return

    def bonuses(self) -> dict[str, Any]:
        """Small facts the header shows, without another process."""
        return {"shell": os.path.basename(self.shell), "cwd": self.cwd}


# --- the agent's view of the terminal -------------------------------------
class _Sink(io.TextIOBase):
    """A rich Console output that lands in the terminal pane, line by line."""

    def __init__(self, ui: TermUI) -> None:
        self.ui = ui
        self.pending = ""

    def write(self, text: str) -> int:
        if "\r" in text:
            return len(text)  # a Live/Status frame: transient
        self.pending += text
        while "\n" in self.pending:
            line, self.pending = self.pending.split("\n", 1)
            self.ui.append_ansi(line)
        return len(text)

    def flush(self) -> None:
        if self.pending and "\r" not in self.pending:
            line, self.pending = self.pending, ""
            self.ui.append_ansi(line)


class TermUI(UI):
    """The agent-facing UI: answers and tool lines in the AI pane, panels in the
    terminal pane (``/help`` is a terminal thing, not an answer)."""

    def __init__(self) -> None:
        self.app: HauTerm | None = None
        self.ui_thread_id: int | None = None
        self.busy = False
        self.busy_label = ""
        self.last_usage: Usage | None = None
        self.last_elapsed = 0.0
        self.recent: deque[tuple[str, ToolResult]] = deque(maxlen=5)
        self._answer: list[str] = []
        self._reasoning: list[str] = []
        self._sink = _Sink(self)
        self.console = RichConsole(
            file=self._sink,
            force_terminal=True,
            color_system="truecolor",
            width=96,
            soft_wrap=True,
        )

    # --- marshalling ---------------------------------------------------
    def _call(self, fn: Callable[[], None]) -> None:
        app = self.app
        if app is None or not app.is_running:
            fn()
            return
        if threading.get_ident() == self.ui_thread_id:
            fn()
            return
        # The app may shut down between the check and the call.
        with contextlib.suppress(RuntimeError):
            app.call_from_thread(fn)

    # --- agent protocol ------------------------------------------------
    def turn_start(self, label: str = "thinking…") -> None:
        self.busy = True
        self.busy_label = label
        self._answer.clear()
        self._reasoning.clear()
        self._call(lambda: self.app and self.app.answer_started(label))

    def turn_end(self, usage: Usage | None = None, elapsed: float = 0.0) -> None:
        self.busy = False
        self.busy_label = ""
        self.last_usage = usage
        self.last_elapsed = elapsed
        self.flush_stream(force=True)
        self._call(lambda: self.app and self.app.answer_finished(usage, elapsed))

    def token(self, text: str) -> None:
        self._answer.append(text)

    def reasoning(self, text: str) -> None:
        self._reasoning.append(text)

    def tool_call(self, name: str, args: str) -> None:
        line = f"⚙ {name}  {summarize_args(name, args)}"
        self._call(lambda: self.app and self.app.note(line, style=MUTED_HEX))

    def tool_result(self, name: str, result: ToolResult) -> None:
        preview, hidden = result_preview(result)
        mark = "✓" if result.ok else "✗"
        line = f"  {mark} {preview}" + (f" +{hidden}" if hidden else "")
        self.recent.append((name, result))
        self._call(lambda: self.app and self.app.note(line, style="" if result.ok else "#f7768e"))

    def status(self, text: str) -> None:
        self._call(lambda: self.app and self.app.note(f"· {text}", style=MUTED_HEX))

    def note(self, text: str, error: bool = False) -> None:
        self._call(lambda: self.app and self.app.note(text, style="#f7768e" if error else ""))

    def newline(self) -> None:
        return

    def interrupt(self) -> None:
        self._call(lambda: self.app and self.app.note("· avbruten", style=MUTED_HEX))

    def echo(self, text: str) -> None:
        self._call(lambda: self.app and self.app.echo_user(text))

    def append_ansi(self, text: str) -> None:
        if not text.strip():
            return
        self._call(lambda: self.app and self.app.write_ansi(text))

    def recent_results(self) -> list[tuple[str, ToolResult]]:
        return list(reversed(self.recent))

    # --- streaming -----------------------------------------------------
    def flush_stream(self, *, force: bool = False) -> None:
        if not self._answer and not self._reasoning:
            return
        text = "".join(self._answer)
        reasoning = "".join(self._reasoning)
        self._reasoning.clear()
        self._call(lambda: self.app and self.app.update_answer(text, reasoning, force=force))


# --- the app --------------------------------------------------------------
# textual is imported inside the factories: `hauhau --plain` and the shell tool
# must not pay for it, and the module has to import on a host without textual.


class HistorySuggester:  # replaced below when textual is present
    """Placeholder so type checkers see a name; the real class is built lazily."""


def _build_suggester(recent: Callable[[], list[str]]):
    """A ghost-text source: history prefix first, then the keyword completer."""
    from textual.suggester import Suggester as _Base

    from . import suggest as suggest_mod

    class _Suggester(_Base):
        def __init__(self) -> None:
            super().__init__(use_cache=True, case_sensitive=False)

        async def get_suggestion(self, value: str) -> str | None:
            text = value.strip()
            if not text:
                return None
            for previous in recent():
                if previous.startswith(value) and len(previous) > len(value):
                    return previous
            quick = suggest_mod.complete_command(value) or suggest_mod.continue_task(value)
            if quick is not None and quick.text and quick.text != value:
                return quick.text
            return None

    return _Suggester()


def _make_app_class():  # pragma: no cover - textual import
    from textual.app import App, ComposeResult
    from textual.binding import Binding
    from textual.containers import Horizontal, VerticalScroll
    from textual.widgets import Footer, Header, Input, Static

    class _Input(Input):
        """Input with history on Up/Down and ghost text from the suggester."""

        def __init__(self, *args: Any, history: list[str] | None = None, suggester=None, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.history = history if history is not None else []
            if suggester is not None:
                self.suggester = suggester
            self._history_index = len(self.history)

        def action_history_up(self) -> None:
            if not self.history:
                return
            self._history_index = max(0, self._history_index - 1)
            self.value = self.history[self._history_index]
            self.cursor_position = len(self.value)

        def action_history_down(self) -> None:
            if not self.history:
                return
            self._history_index = min(len(self.history), self._history_index + 1)
            self.value = self.history[self._history_index] if self._history_index < len(self.history) else ""
            self.cursor_position = len(self.value)

    class HauTerm(App):
        """The window: terminal blocks on the left, the agent on the right.

        Internals are prefixed ``_hau_`` because Textual's ``App`` keeps its own
        ``_running``/``_pending`` state: shadowing one of those made every
        submitted command think another one was still in flight.
        """

        CSS = """
        Screen { layout: vertical; }
        #body { height: 1fr; }
        #console { width: 3fr; padding: 0 1; border-right: solid $accent; }
        #ai { width: 2fr; padding: 0 1; }
        #hint { height: 1; background: $boost; color: $text-muted; padding: 0 1; }
        #prompt { dock: bottom; }
        .echo { color: $text; text-style: bold; }
        .out { color: $text; }
        .chip { color: $text-muted; }
        .mine { color: $accent; text-style: bold; }
        """

        BINDINGS: ClassVar[list[Any]] = [
            Binding("ctrl+q", "quit_app", "avsluta"),
            Binding("ctrl+c", "interrupt", "avbryt", priority=True),
            Binding("ctrl+g", "explain_error", "förklara"),
            Binding("ctrl+o", "suggest_next", "föreslå"),
            Binding("ctrl+y", "copy_block", "kopiera"),
            Binding("ctrl+l", "clear_console", "rensa"),
            Binding("ctrl+t", "toggle_ai", "AI"),
            Binding("f1", "show_keys", "hjälp"),
            Binding("tab", "accept_suggestion", "acceptera", show=False, priority=True),
            Binding("up", "history_up", "", show=False, priority=True),
            Binding("down", "history_down", "", show=False, priority=True),
        ]

        def __init__(
            self,
            ui: TermUI,
            *,
            submit: Callable[[str], None],
            restart_backend: Callable[[], Any],
            should_exit: Callable[[], bool],
            stats: Callable[[], dict[str, Any]],
            shell: PtyShell | None = None,
        ) -> None:
            super().__init__()
            self.ui = ui
            self.submit = submit
            self.restart_backend = restart_backend
            self.should_exit = should_exit
            self.stats = stats
            self.shell = shell or PtyShell()
            self.history: list[str] = []
            self.blocks: deque[Block] = deque(maxlen=MAX_BLOCKS)
            self.block: Block | None = None
            self._hau_pending: deque[str] = deque(maxlen=MAX_LINES)
            self._hau_running = False
            self._hau_ai_visible = True
            self._hau_answer: Any = None
            self._hau_answer_text = ""
            self._hau_reasoning_text = ""
            self._hau_out: Any = None
            # Capped: a `find /` keeps the last MAX_LINES lines, not all of them
            # (the pane sliced for display, so memory grew without a limit).
            self._hau_lines: deque[str] = deque(maxlen=MAX_LINES)
            self._hau_new: list[str] = []
            self._hau_text = Text("")
            self._hau_capped = False
            self._hau_dirty = False
            self.title = "HauTerm"
            ui.app = self

        # --- layout ----------------------------------------------------
        def compose(self) -> ComposeResult:
            yield Header(show_clock=True)
            with Horizontal(id="body"):
                yield VerticalScroll(id="console")
                yield VerticalScroll(id="ai")
            yield Static("", id="hint")
            yield _Input(
                placeholder="kommando…   ai <fråga> · :hjälp · ctrl-g förklarar fel",
                id="prompt",
                history=self.history,
                suggester=_build_suggester(lambda: list(reversed(self.history[-50:]))),
            )
            yield Footer()

        def on_mount(self) -> None:
            self.ui.ui_thread_id = threading.get_ident()
            self.query_one("#prompt", Input).focus()
            self.set_interval(FLUSH_SECONDS, self._hau_flush)
            self.set_interval(2.0, self._refresh_hint)
            self._welcome()
            self._refresh_hint()

        def on_unmount(self) -> None:
            # `finish()` (session save and the learning pass) runs after the app
            # has gone: with `ui.app` cleared the UI writes nothing instead of
            # asking a dead widget tree for its panes.
            if self.ui.app is self:
                self.ui.app = None
            self.shell.close()

        def _welcome(self) -> None:
            console = self.query_one("#console", VerticalScroll)
            console.mount(Static(Text("HauTerm - ett block per kommando.", style=f"bold {ACCENT}")))
            for line in (
                f"skal {os.path.basename(self.shell.shell)} · {self.shell.cwd}",
                "ctrl-g förklarar det senaste felet · ctrl-o föreslår nästa kommando",
                "ai <fråga> frågar agenten (samma minne, verktyg och skills som vanligt)",
                "fullskärmsprogram (vim, top) fungerar inte här - använd en riktig terminal",
            ):
                console.mount(Static(Text(line, style=MUTED_HEX)))

        # --- terminal pane ---------------------------------------------
        def terminal_view(self) -> Any:
            return self.query_one("#console", VerticalScroll)

        @staticmethod
        def _hau_prune(view: Any, keep: int, spare: Any = None) -> None:
            """Drop the oldest widgets: a long session must not grow the tree.

            ``MAX_BLOCKS`` bounds the block list, but every block mounts its own
            widgets - and the console widgets keep their rendered text, so an
            evening of commands kept megabytes the block list had already
            forgotten.
            """
            children = list(view.children)
            for child in children[: max(0, len(children) - keep)]:
                if child is spare:
                    continue
                with contextlib.suppress(Exception):  # already gone: nothing to do
                    child.remove()

        def _mount_console(self, widget: Any) -> None:
            view = self.terminal_view()
            view.mount(widget)
            self._hau_prune(view, MAX_CONSOLE_WIDGETS, spare=self._hau_out)
            view.scroll_end(animate=False)

        def mount_echo(self, command: str, cwd: str) -> None:
            self._hau_lines.clear()
            self._hau_new.clear()
            self._hau_text = Text("")
            self._hau_capped = False
            self._mount_console(Static(Text(f"{PROMPT_GLYPH} {command}", style=f"bold {ACCENT}"), classes="echo"))
            self._hau_out = Static(Text(""), classes="out")
            self._mount_console(self._hau_out)
            if cwd:
                self._mount_console(Static(Text(f"  {cwd}", style=MUTED_HEX), classes="chip"))

        def write_ansi(self, text: str) -> None:
            """A line from a panel (``/help``, tables): render it verbatim."""
            self._mount_console(Static(Text.from_ansi(sanitize(text)), classes="out"))

        def _append_output(self, line: str) -> None:
            if len(self._hau_lines) >= MAX_LINES:
                self._hau_capped = True
            self._hau_lines.append(line)
            self._hau_new.append(line)
            self._hau_dirty = True

        def chip(self, block: Block) -> None:
            colour = "#9ece6a" if not block.failed else "#f7768e"
            text = f"  {block.status()} · {block.seconds:.1f}s"
            if block.timed_out:
                text += f" (över {self.shell.timeout:.0f}s)"
            self._mount_console(Static(Text(text, style=colour), classes="chip"))

        # --- AI pane ---------------------------------------------------
        def ai_view(self) -> Any:
            return self.query_one("#ai", VerticalScroll)

        def _mount_ai(self, widget: Any) -> None:
            view = self.ai_view()
            view.mount(widget)
            self._hau_prune(view, MAX_AI_WIDGETS, spare=self._hau_answer)
            view.scroll_end(animate=False)

        def echo_user(self, text: str) -> None:
            self._mount_ai(Static(Text(f"du  {sanitize(text)}", style=f"bold {ACCENT}"), classes="mine"))

        def note(self, text: str, style: str = "") -> None:
            self._mount_ai(Static(Text(sanitize(text), style=style or "")))

        def answer_started(self, label: str) -> None:
            self._hau_answer_text = ""
            self._hau_reasoning_text = ""
            self._hau_answer = Static(Text(f"· {label}", style=MUTED_HEX))
            self._mount_ai(self._hau_answer)

        def update_answer(self, text: str, reasoning: str = "", *, force: bool = False) -> None:
            self._hau_answer_text = text
            self._hau_reasoning_text = reasoning
            if self._hau_answer is None:
                return
            body = text
            if reasoning and not text:
                body = f"· tänker {reasoning[-400:]}"
            self._hau_answer.update(Text(sanitize(body) or "· …", style="" if text else MUTED_HEX))
            if force:
                self.ai_view().scroll_end(animate=False)

        def answer_finished(self, usage: Usage | None, elapsed: float) -> None:
            if self._hau_answer is not None and not self._hau_answer_text:
                self._hau_answer.update(Text("· (inget svar)", style=MUTED_HEX))
            speed = f"{usage.tok_per_second:.0f} tok/s · " if usage and usage.tok_per_second else ""
            self.note(f"  {speed}{elapsed:.1f}s", style=MUTED_HEX)
            self._hau_answer = None
            self._refresh_hint()

        # --- timers ----------------------------------------------------
        def _hau_flush(self) -> None:
            # Newest text first, then one update: the widget shows the block as it
            # arrives, and the interval is the only writer (a command that prints
            # thousands of lines must not schedule thousands of layout passes).
            while self._hau_pending:
                self._append_output(self._hau_pending.popleft())
            if self._hau_dirty and self._hau_out is not None:
                self._hau_dirty = False
                if self._hau_capped:
                    # The deque is evicting old lines, so there is no stable base
                    # to append to: re-render the visible window.
                    self._hau_text = Text.from_ansi(sanitize("\n".join(self._hau_lines)))
                    self._hau_new.clear()
                elif self._hau_new:
                    # Each flush used to re-parse every line of the block; parsing
                    # only what arrived keeps a chatty command at a fraction of
                    # the cost while the pane shows the same text.
                    if len(self._hau_text):
                        self._hau_text.append("\n")
                    self._hau_text.append_text(Text.from_ansi("\n".join(self._hau_new)))
                    self._hau_new.clear()
                self._hau_out.update(self._hau_text)
            self.ui.flush_stream()

        def _refresh_hint(self) -> None:
            info: dict[str, Any] = {}
            try:
                info = self.stats() or {}
            except Exception:
                info = {}
            cwd = self.shell.cwd.replace(str(Path.home()), "~")
            marks = " · ".join(
                f"{key} {info[key]}" for key in ("ctx", "threads", "memories", "tuner") if info.get(key)
            )
            state = "kör…" if self._hau_running else ("tänker…" if self.ui.busy else "redo")
            hint = f"{state} · {cwd}" + (f" · {marks}" if marks else "") + " · f1 tangenter"
            self.query_one("#hint", Static).update(Text(hint, style=MUTED_HEX))

        # --- input -----------------------------------------------------
        def on_input_submitted(self, event: Input.Submitted) -> None:
            text = event.value.strip()
            field = self.query_one("#prompt", Input)
            field.value = ""
            field._history_index = len(self.history)
            if not text:
                return
            self.history.append(text)
            if text.startswith(":"):
                self.run_ui_command(text[1:].strip())
                return
            if text.startswith("?"):
                self.ask_ai(text[1:].strip())
                return
            lowered = text.lower()
            if lowered.startswith("ai "):
                self.ask_ai(text[3:].strip())
                return
            if text.startswith("!"):
                text = text[1:].strip()
                if not text:
                    return
            self.run_command(text)

        # --- commands --------------------------------------------------
        def run_command(self, command: str) -> None:
            if self._hau_running:
                self.note("· ett kommando kör redan - ctrl-c avbryter", style=MUTED_HEX)
                return
            self._hau_running = True
            self._hau_pending.clear()
            self.mount_echo(command, self.shell.cwd)
            self._refresh_hint()
            threading.Thread(target=self._worker, args=(command,), daemon=True).start()

        def _worker(self, command: str) -> None:
            # `ui._call` is the marshaller that survives a shutdown: a bare
            # `call_from_thread` from this thread raised NoMatches into the
            # terminal once the app was gone (quitting while a command ran).
            try:
                block = self.shell.run(command, on_output=self._hau_pending.append)
            except ShellDied as exc:
                message = str(exc)
                self.ui._call(lambda: self._failed(message))
                return
            except Exception as exc:  # a worker thread must not die silently
                message = f"{exc.__class__.__name__}: {exc}"
                self.ui._call(lambda: self._failed(message))
                return
            self.ui._call(lambda: self._finished(block))

        def _failed(self, message: str) -> None:
            self._hau_running = False
            self.note(f"skalet dog: {message}", style="#f7768e")
            try:
                self.shell.restart()
                self.note(
                    "skalet startat igen · katalogen finns kvar, exporter och alias är borta",
                    style=MUTED_HEX,
                )
            except ShellDied as exc:
                self.note(f"kunde inte starta om skalet: {exc}", style="#f7768e")
            self._refresh_hint()
            self.query_one("#prompt", Input).focus()

        def _finished(self, block: Block) -> None:
            self._hau_running = False
            self.block = block
            self.blocks.append(block)
            self.chip(block)
            self._hau_flush()
            if block.exit_code in (127, 255) and not block.output:
                self.note("· tomt svar: kommandot finns kanske inte - f1 visar tangenterna", style=MUTED_HEX)
            self._refresh_hint()
            self.query_one("#prompt", Input).focus()

        def run_ui_command(self, text: str) -> None:
            parts = text.split(maxsplit=1)
            name = (parts[0] if parts else "").lower()
            arg = parts[1].strip() if len(parts) > 1 else ""
            if name in ("hjälp", "hjalp", "help", "?"):
                self.show_help()
            elif name in ("rensa", "clear"):
                self.action_clear_console()
            elif name in ("avsluta", "quit", "exit", "q"):
                self.exit()
            elif name in ("ai", "agent"):
                self._hau_ai_visible = True
                self.query_one("#ai", VerticalScroll).display = True
                self.ask_ai(arg) if arg else self.note("AI-panelen är på", style=MUTED_HEX)
            elif name in ("kopiera", "copy"):
                self.action_copy_block(arg)
            elif name in ("block", "blocks"):
                self.show_blocks()
            elif name in ("kör", "kor", "rerun"):
                index = int(arg) - 1 if arg.isdigit() else len(self.blocks) - 1
                if 0 <= index < len(self.blocks):
                    self.run_command(self.blocks[index].command)
                else:
                    self.note("inget sådant block", style=MUTED_HEX)
            elif name in ("cd",):
                if arg:
                    self.run_command(f"cd {arg}")
            else:
                self.note(f"okänt kommando :{name} - :hjälp", style=MUTED_HEX)

        # --- AI --------------------------------------------------------
        def ask_ai(self, question: str, context: str = "") -> None:
            question = question.strip()
            if not question:
                self.note("skriv en fråga: ai hur mycket plats är det kvar?", style=MUTED_HEX)
                return
            if self.ui.busy:
                self.note("· agenten svarar redan - ctrl-c avbryter", style=MUTED_HEX)
                return
            prompt = question if not context else f"{question}\n\n{context}"
            self.echo_user(question)
            self.ui.busy = True
            self._refresh_hint()
            threading.Thread(target=self._agent_worker, args=(prompt,), daemon=True).start()

        def _agent_worker(self, text: str) -> None:
            try:
                self.submit(text)
            except Exception as exc:
                message = f"turen föll: {exc}"
                self.ui._call(lambda: self.note(message, "#f7768e"))
            finally:
                self.ui._call(self._agent_done)

        def _agent_done(self) -> None:
            self.ui.flush_stream(force=True)
            self._refresh_hint()
            self.query_one("#prompt", Input).focus()
            if self.should_exit():
                self.exit()

        def action_explain_error(self) -> None:
            block = self.block
            if block is None:
                self.note("inget kommando att förklara än", style=MUTED_HEX)
                return
            question = (
                "Förklara det här felet och ge kommandot som löser det. "
                "Kort: orsak i en rad, sedan kommandot i en kodrad."
            )
            self.ask_ai(question, block_context(block))

        def action_suggest_next(self) -> None:
            question = (
                "Föreslå nästa kommando härifrån. Svara med ett enda kommando i en kodrad "
                "och en rad om varför."
            )
            self.ask_ai(question, block_context(self.block))

        def action_copy_block(self, arg: Any = "") -> None:
            index = len(self.blocks) - 1
            if isinstance(arg, str) and arg.strip().isdigit():
                index = int(arg.strip()) - 1
            if not (-len(self.blocks) <= index < len(self.blocks)):
                self.note("inget block att kopiera", style=MUTED_HEX)
                return
            block = self.blocks[index]
            body = f"$ {block.command}\n{block.text()}"
            try:
                subprocess.run(["pbcopy"], input=body.encode("utf-8"), timeout=3, check=False)
                self.note(f"kopierade block {index + 1} ({len(block.output)} rader)", style=MUTED_HEX)
            except (OSError, subprocess.SubprocessError) as exc:
                self.note(f"kunde inte kopiera: {exc}", style="#f7768e")

        def show_blocks(self) -> None:
            if not self.blocks:
                self.note("inga block än", style=MUTED_HEX)
                return
            lines = [
                f"{index + 1:>2}. {block.status():>10}  {block.command[:60]}"
                for index, block in enumerate(self.blocks)
            ]
            self.note("\n".join(lines[-20:]), style=MUTED_HEX)

        def show_help(self) -> None:
            rows = [
                f"{PROMPT_GLYPH} kommando          körs i ett beständigt skal (cd, export finns kvar)",
                "ai <fråga> / ?<fråga>  agenten svarar här bredvid, med minne och verktyg",
                "ctrl-g              förklara senaste felet och ge fixen",
                "ctrl-o              föreslå nästa kommando",
                "ctrl-y              kopiera senaste blocket till urklipp",
                "ctrl-l · ctrl-t     rensa terminalen · visa/dölj AI-panelen",
                ":kör N · :block · :kopiera N · :cd <dir> · :rensa · :avsluta",
            ]
            for row in rows:
                self.write_ansi(row)

        # --- actions ---------------------------------------------------
        def action_quit_app(self) -> None:
            self.exit()

        def action_interrupt(self) -> None:
            if self._hau_running:
                self.shell.interrupt()
                self.note("· skickade ctrl-c till kommandot", style=MUTED_HEX)
                return
            if self.ui.busy:
                def stop() -> None:
                    if self.restart_backend():
                        self.note("· avbröt - backenden startades om", style=MUTED_HEX)
                    else:
                        self.note("· avbröt - svaret kan fortsätta på extern server", style=MUTED_HEX)

                threading.Thread(target=stop, daemon=True).start()
                return
            field = self.query_one("#prompt", Input)
            if field.value:
                field.value = ""

        def action_clear_console(self) -> None:
            console = self.terminal_view()
            for child in list(console.children):
                child.remove()
            self._hau_out = None
            self._hau_lines.clear()
            self._hau_new.clear()
            self._hau_text = Text("")
            self._hau_capped = False

        def action_toggle_ai(self) -> None:
            panel = self.query_one("#ai", VerticalScroll)
            self._hau_ai_visible = not panel.display
            panel.display = self._hau_ai_visible

        def action_show_keys(self) -> None:
            self.show_help()

        def action_accept_suggestion(self) -> None:
            field = self.query_one("#prompt", Input)
            ghost = getattr(field, "_suggestion", "") or ""
            if len(ghost) > len(field.value):
                field.value = ghost
                field.cursor_position = len(ghost)
                field._suggestion = ""

        def action_history_up(self) -> None:
            self.query_one("#prompt", Input).action_history_up()

        def action_history_down(self) -> None:
            self.query_one("#prompt", Input).action_history_down()

    return HauTerm, _Input


HauTerm: Any = None
PromptInput: Any = None


def make_app() -> Any:
    """The app class, built on first use so importing this module is cheap."""
    global HauTerm, PromptInput
    if HauTerm is None:
        HauTerm, PromptInput = _make_app_class()
    return HauTerm


def supported() -> bool:
    """Line-mode terminal needs a POSIX pty."""
    return current().has(Capability.PTY)


__all__ = [
    "Block",
    "PtyShell",
    "ShellDied",
    "TermUI",
    "available",
    "block_context",
    "clean_line",
    "make_app",
    "shell_argv",
    "strip_echo_codes",
    "supported",
]
