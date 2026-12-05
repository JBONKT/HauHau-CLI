#!/usr/bin/env python
"""Headless check of HauTerm: the widget tree driven by real key presses.

The other two check scripts render a pty frame and need ``pyte``. This one drives
Textual's pilot instead, so it proves the thing a screenshot cannot: that typing a
command produces a block, that ``:hjälp`` writes the key list, and that ``ai …``
hands the text to the agent. No model, no server, no pty child for the commands.

    .venv/bin/python scripts/term_check.py
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hauhau import term as T


class StubShell(T.PtyShell):
    """Answers commands instantly, so the check is about the UI, not zsh."""

    def __init__(self) -> None:
        super().__init__(cwd="/tmp", shell="/bin/sh")
        self.cwd = "/tmp"

    def run(self, command, *, on_output=None, timeout=None, interrupted=None):
        block = T.Block(command=command, cwd=self.cwd, started=time.monotonic())
        block.output = [f"utdata för {command}", "rad två"]
        block.exit_code = 0 if "fel" not in command else 1
        block.ended = time.monotonic()
        if on_output is not None:
            for line in block.output:
                on_output(line)
        return block

    def close(self) -> None:
        pass


passed: list[str] = []
failed: list[str] = []


def text_of(widget: object) -> str:
    """The plain text a Static is showing."""
    return str(getattr(widget, "content", ""))


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        passed.append(name)
        print(f"PASS {name}")
    else:
        failed.append(name)
        print(f"FAIL {name} {detail}")


async def main() -> int:
    app_class = T.make_app()
    submitted: list[str] = []
    ui = T.TermUI()
    window = app_class(
        ui,
        submit=submitted.append,
        restart_backend=lambda: True,
        should_exit=lambda: False,
        stats=lambda: {"ctx": "8192", "threads": "4", "memories": "139"},
        shell=StubShell(),
    )
    async with window.run_test(size=(120, 34)) as pilot:
        await pilot.pause()
        check("app mounts the terminal pane", window.terminal_view() is not None)
        check("app mounts the agent pane", window.ai_view() is not None)
        hint = text_of(window.query_one("#hint"))
        check("the hint line shows the runtime numbers", "8192" in hint or "139" in hint, hint)

        await pilot.press(*"echo hej")
        await pilot.press("enter")
        await pilot.pause(0.2)
        await pilot.pause(0.2)
        check("a command becomes a block", len(window.blocks) == 1, f"blocks={[b.command for b in window.blocks]}")
        check("the block carries the output", window.blocks and window.blocks[-1].output[:1] == ["utdata för echo hej"])
        check("the block carries the exit status", window.blocks and window.blocks[-1].exit_code == 0)
        check(
            "echo, output and chip are three widgets",
            len(list(window.terminal_view().children)) >= 8,
            f"children={len(window.terminal_view().children)}",
        )

        captured: list[str] = []
        window.write_ansi = captured.append  # type: ignore[method-assign]
        await pilot.press(*":hjälp")
        await pilot.press("enter")
        await pilot.pause(0.2)
        check(":hjälp lists the keys", any("ctrl-g" in row for row in captured), str(captured[:1]))

        await pilot.press(*"ai hur mycket disk")
        await pilot.press("enter")
        await pilot.pause(0.2)
        check("ai … is handed to the agent", submitted == ["hur mycket disk"], str(submitted))

        await pilot.press(*"echo fel")
        await pilot.press("enter")
        await pilot.pause(0.2)
        await pilot.pause(0.2)
        check(
            "a failing command is marked failed",
            window.blocks and window.blocks[-1].failed,
            f"{window.blocks[-1].exit_code}",
        )

        before = len(window.blocks)
        await pilot.press(*":kör 1")
        await pilot.press("enter")
        await pilot.pause(0.2)
        await pilot.pause(0.2)
        check(
            ":kör 1 replays the first block", len(window.blocks) == before + 1, f"{[b.command for b in window.blocks]}"
        )

        await pilot.press("ctrl+l")
        await pilot.pause(0.2)
        check("ctrl-l clears the terminal", list(window.terminal_view().children) == [])

        await pilot.press("ctrl+t")
        await pilot.pause(0.1)
        hidden = not window.ai_view().display
        await pilot.press("ctrl+t")
        await pilot.pause(0.1)
        check("ctrl-t toggles the agent pane", hidden and window.ai_view().display)

    width = len(passed) + len(failed)
    print(f"\n{len(passed)}/{width} checks passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
