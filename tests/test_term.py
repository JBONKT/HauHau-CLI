"""HauTerm: the block protocol, the agent sink, and the widget tree."""

from __future__ import annotations

import shutil
import tempfile
import time
import unittest
from unittest import mock

from hauhau import term as T
from hauhau.agent import Usage
from tests.markers import requires_pty


class TestBlock(unittest.TestCase):
    def test_success_and_failure(self) -> None:
        block = T.Block(command="ls", cwd="/tmp", started=time.monotonic())
        block.exit_code = 0
        block.ended = block.started + 0.25
        self.assertFalse(block.failed)
        self.assertEqual(block.status(), "ok")
        self.assertAlmostEqual(block.seconds, 0.25, places=1)

        block.exit_code = 2
        self.assertTrue(block.failed)
        self.assertEqual(block.status(), "exit 2")

    def test_timeout_and_interrupt_read_as_failures(self) -> None:
        block = T.Block(command="sleep 99", cwd="/tmp", started=time.monotonic())
        block.timed_out = True
        self.assertTrue(block.failed)
        self.assertEqual(block.status(), "timeout")
        block = T.Block(command="x", cwd="/tmp", started=time.monotonic())
        block.interrupted = True
        self.assertEqual(block.status(), "avbruten")

    def test_text_joins_the_output(self) -> None:
        block = T.Block(command="printf", cwd="/tmp", started=time.monotonic())
        block.output = ["a", "b"]
        self.assertEqual(block.text(), "a\nb")


class TestHelpers(unittest.TestCase):
    def test_clean_line_keeps_the_last_progress_frame(self) -> None:
        self.assertEqual(T.clean_line("plain"), "plain")
        self.assertEqual(T.clean_line("10%\r50%\r100%"), "100%")
        self.assertEqual(T.clean_line("\r"), "")

    def test_a_marker_is_parsed_into_code_and_cwd(self) -> None:
        code, cwd = T.PtyShell._parse_marker(b"1\x07/tmp/x\x07")
        self.assertEqual(code, 1)
        self.assertEqual(cwd, "/tmp/x")

    def test_a_broken_marker_yields_no_code(self) -> None:
        code, cwd = T.PtyShell._parse_marker(b"nope\x07/tmp\x07")
        self.assertIsNone(code)
        self.assertEqual(cwd, "/tmp")

    def test_block_context_describes_the_block(self) -> None:
        block = T.Block(command="git status", cwd="/repo", started=time.monotonic())
        block.output = ["fatal: not a git repository"]
        block.exit_code = 128
        context = T.block_context(block)
        self.assertIn("/repo", context)
        self.assertIn("git status", context)
        self.assertIn("exit 128", context)
        self.assertIn("not a git repository", context)
        self.assertIn("Inget kommando", T.block_context(None))

    def test_paste_toggles_are_not_output(self) -> None:
        self.assertEqual(T.strip_echo_codes("a\x1b[?2004hb\x1b[?2004lc"), "abc")
        self.assertEqual(T.strip_echo_codes("plain"), "plain")

    def test_each_shell_gets_the_flag_that_skips_its_rc_files(self) -> None:
        self.assertEqual(T.shell_argv("/bin/zsh"), ["/bin/zsh", "-f"])
        self.assertEqual(T.shell_argv("/bin/bash"), ["/bin/bash", "--norc", "--noprofile"])
        # `-f` means noglob in sh; the shell has to start untouched instead.
        self.assertEqual(T.shell_argv("/bin/sh"), ["/bin/sh"])


class TestEchoFilter(unittest.TestCase):
    """A pty echoes what is written to it; the block must not show it twice."""

    def test_the_command_and_the_marker_printf_are_taken_back(self) -> None:
        sent = T._SentText("echo hej")
        self.assertTrue(sent.swallow("                        \r\recho hej\x1b[?2004l\r"))
        self.assertTrue(sent.swallow("printf '\\n\\033]1337;hau\\007%s\\007%s\\007' $? \"$PWD\"\r"))
        self.assertFalse(sent.swallow("hej\r"))

    def test_a_wrapped_command_is_taken_back_line_by_line(self) -> None:
        command = "echo " + "x" * 120
        sent = T._SentText(command)
        self.assertTrue(sent.swallow(command[:80]))
        self.assertTrue(sent.swallow(command[80:]))

    def test_a_redraw_of_the_same_line_is_taken_back_too(self) -> None:
        sent = T._SentText("echo hej")
        self.assertTrue(sent.swallow("echo hej\x1b[?2004l\r"))
        self.assertTrue(sent.swallow("\r \r\x1b[?2004hecho hej\x1b[?2004l\r\r"))
        self.assertFalse(sent.swallow("hej\r"))

    def test_output_that_only_looks_like_the_command_is_kept(self) -> None:
        sent = T._SentText("ls")
        self.assertTrue(sent.swallow("ls\x1b[?2004l\r"))  # the echo, consumed once
        self.assertFalse(sent.swallow("ls\r"))  # a file called `ls` in the listing

    def test_a_signal_marker_is_noise(self) -> None:
        self.assertTrue(T._SentText("sleep 9").swallow("^C\r"))


class ScriptedShell(T.PtyShell):
    """A pty-less shell: the test feeds the bytes the shell would print."""

    def __init__(
        self, chunks: list[bytes], *, readable: bool = True, die_when_empty: bool = False
    ) -> None:
        super().__init__(cwd="/tmp", shell="/bin/sh")
        self.chunks = list(chunks)
        self.written: list[bytes] = []
        self.interrupts = 0
        self._readable = readable
        self.die_when_empty = die_when_empty

    def start(self) -> None:  # no process
        return

    def _write(self, data: bytes) -> None:
        self.written.append(data)

    def _wait_readable(self, timeout: float) -> bool:
        return self._readable and (bool(self.chunks) or self.die_when_empty)

    def _read(self) -> bytes:
        if self.chunks:
            return self.chunks.pop(0)
        if self.die_when_empty:
            raise T.ShellDied("gone")
        return b""

    def interrupt(self) -> None:
        self.interrupts += 1

    def _signal_interrupt(self) -> None:
        self.interrupts += 1


class TestPtyShellProtocol(unittest.TestCase):
    def test_a_block_collects_lines_and_the_exit_code(self) -> None:
        shell = ScriptedShell([b"hej\n", b"tva\n" + T.MARK + b"0\x07/tmp/sub\x07"])
        seen: list[str] = []
        block = shell.run("echo", on_output=seen.append)
        self.assertEqual(block.output[-2:], ["hej", "tva"])
        self.assertEqual(seen[-2:], ["hej", "tva"])
        self.assertEqual(block.exit_code, 0)
        self.assertEqual(block.cwd, "/tmp/sub")
        self.assertEqual(shell.cwd, "/tmp/sub", "cd must persist for the next block")
        self.assertFalse(block.timed_out)

    def test_a_partial_line_is_not_emitted_twice(self) -> None:
        shell = ScriptedShell([b"par", b"tial\n", T.MARK + b"0\x07/tmp\x07"])
        block = shell.run("echo")
        self.assertEqual(block.output, ["partial"])

    def test_a_marker_split_across_reads_is_still_found(self) -> None:
        shell = ScriptedShell([b"ut\n" + T.MARK[:6], T.MARK[6:] + b"0\x07/tmp\x07"])
        block = shell.run("echo")
        self.assertEqual(block.output, ["ut"])
        self.assertEqual(block.exit_code, 0)

    def test_a_failing_command_keeps_its_exit_code(self) -> None:
        shell = ScriptedShell([b"boom\n" + T.MARK + b"1\x07/tmp\x07"])
        block = shell.run("false")
        self.assertEqual(block.exit_code, 1)
        self.assertTrue(block.failed)

    def test_the_command_and_the_marker_printf_are_written(self) -> None:
        shell = ScriptedShell([T.MARK + b"0\x07/tmp\x07"])
        shell.run("echo hi")
        written = b"".join(shell.written).decode()
        self.assertTrue(written.startswith("echo hi\n"))
        self.assertIn("1337;hau", written)

    def test_a_command_without_a_newline_still_starts(self) -> None:
        shell = ScriptedShell([T.MARK + b"0\x07/tmp\x07"])
        shell.run("echo hi\n")
        self.assertTrue(b"".join(shell.written).startswith(b"echo hi\n"))

    def test_a_timeout_interrupts_and_returns(self) -> None:
        shell = ScriptedShell([])
        shell._readable = False
        started = time.monotonic()
        with mock.patch.object(T, "STOP_GRACE", 0.05), mock.patch.object(T, "RESEND_GRACE", 0.05):
            block = shell.run("sleep 30", timeout=0.05)
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertTrue(block.timed_out)
        self.assertGreaterEqual(shell.interrupts, 1)

    def test_a_dead_shell_ends_the_block_instead_of_raising(self) -> None:
        # "exit" or a crash inside the command: keep what was printed and let the
        # next block start a new shell.
        shell = ScriptedShell([b"x\n"], readable=True, die_when_empty=True)
        shell.timeout = 1.0
        block = shell.run("echo")
        self.assertIsNone(block.exit_code)
        self.assertEqual(block.output, ["x"])

    def test_output_is_capped(self) -> None:
        lines = b"".join(f"line {index}\n".encode() for index in range(T.MAX_LINES + 20))
        shell = ScriptedShell([lines, T.MARK + b"0\x07/tmp\x07"])
        block = shell.run("seq")
        self.assertLessEqual(len(block.output), T.MAX_LINES)

    def test_a_marker_split_inside_its_fields_is_read_to_the_end(self) -> None:
        # The exit code and the directory arrive in their own reads: finishing on
        # the marker alone reported the previous digits as the exit code and left
        # the rest to leak into the next block.
        shell = ScriptedShell([b"ut\n" + T.MARK + b"1", b"30\x07/tmp/x\x07"])
        block = shell.run("echo")
        self.assertEqual(block.exit_code, 130)
        self.assertEqual(block.cwd, "/tmp/x")
        self.assertEqual(block.output, ["ut"])

    def test_the_end_markers_blank_line_is_not_output(self) -> None:
        shell = ScriptedShell([b"ut\n\n" + T.MARK + b"0\x07/tmp\x07"])
        block = shell.run("echo")
        self.assertEqual(block.output, ["ut"])


class FakeApp:
    """Stands in for the running app: records what the UI asked it to draw."""

    def __init__(self) -> None:
        self.is_running = True
        self.updated: list[tuple[str, str, bool]] = []
        self.notes: list[tuple[str, str]] = []
        self.echoed: list[str] = []
        self.ansi: list[str] = []
        self.started: list[str] = []
        self.finished: list[tuple[Usage | None, float]] = []

    def call_from_thread(self, fn, *args, **kwargs):
        return fn(*args, **kwargs)

    def write_ansi(self, text: str) -> None:
        self.ansi.append(text)

    def note(self, text: str, style: str = "") -> None:
        self.notes.append((text, style))

    def echo_user(self, text: str) -> None:
        self.echoed.append(text)

    def answer_started(self, label: str) -> None:
        self.started.append(label)

    def update_answer(self, text: str, reasoning: str = "", *, force: bool = False) -> None:
        self.updated.append((text, reasoning, force))

    def answer_finished(self, usage: Usage | None, elapsed: float) -> None:
        self.finished.append((usage, elapsed))


class TestTermUI(unittest.TestCase):
    def setUp(self) -> None:
        self.app = FakeApp()
        self.ui = T.TermUI()
        self.ui.app = self.app
        self.ui.ui_thread_id = __import__("threading").get_ident()

    def test_tokens_are_flushed_into_the_answer_widget(self) -> None:
        self.ui.turn_start("tänker")
        self.ui.token("hej ")
        self.ui.token("då")
        self.ui.flush_stream()
        self.assertEqual(self.app.started, ["tänker"])
        self.assertEqual(self.app.updated[-1][0], "hej då")

    def test_turn_end_reports_usage(self) -> None:
        usage = Usage(completion_tokens=3, tok_per_second=26.0)
        self.ui.turn_start()
        self.ui.token("ok")
        self.ui.turn_end(usage, 1.5)
        self.assertEqual(self.app.finished[-1][0], usage)
        self.assertFalse(self.ui.busy)
        self.assertIs(self.ui.last_usage, usage)

    def test_tool_lines_and_notes_land_in_the_pane(self) -> None:
        from hauhau.tools.base import ok

        self.ui.tool_call("shell", '{"cmd":"ls"}')
        self.ui.tool_result("shell", ok("out"))
        self.ui.status("tänker")
        self.ui.note("fel", error=True)
        texts = [text for text, _style in self.app.notes]
        self.assertTrue(any("shell" in text for text in texts))
        self.assertIn("fel", texts)
        error_styles = [style for text, style in self.app.notes if text == "fel"]
        self.assertEqual(error_styles, ["#f7768e"])

    def test_panel_output_goes_to_the_terminal_pane(self) -> None:
        self.ui.console.print("[bold]huvud[/bold] med [green]färg[/green]")
        self.assertTrue(self.app.ansi, "a panel belongs in the terminal, not the answer")

    def test_echo_marks_the_user_line(self) -> None:
        self.ui.echo("hur mycket disk?")
        self.assertEqual(self.app.echoed, ["hur mycket disk?"])

    @requires_pty
    def test_available_reports_textual(self) -> None:
        self.assertTrue(T.available())
        self.assertTrue(T.supported())

    def test_the_stop_grace_stays_at_a_second_and_a_half(self) -> None:
        # The tests below lower this to run in milliseconds. Production keeps
        # the long grace: a real ^C on a loaded machine needs it, and a shell
        # thrown away too early costs the user every export in the session.
        self.assertEqual(T.STOP_GRACE, 1.5)
        self.assertEqual(T.RESEND_GRACE, 1.0)
        self.assertEqual(T.MARKER_GRACE, 1.0)


@requires_pty
@unittest.skipUnless(shutil.which("zsh"), "zsh is not installed")
class TestRealShell(unittest.TestCase):
    """The protocol against a real zsh - the part a double cannot prove."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.shell = T.PtyShell(cwd=self._tmp.name, shell=shutil.which("zsh"), timeout=20.0)

    def tearDown(self) -> None:
        self.shell.close()
        self._tmp.cleanup()

    def test_echo_captures_the_output(self) -> None:
        block = self.shell.run("echo hej")
        self.assertEqual(block.exit_code, 0, block.output)
        self.assertIn("hej", block.output)
        self.assertFalse(block.timed_out)

    def test_the_command_is_not_its_own_output(self) -> None:
        # The pty echoes the command and the printf behind it; the block shows
        # neither, or `block_context` would send our own plumbing to the model.
        block = self.shell.run("echo hej")
        self.assertEqual(block.output, ["hej"])

    def test_cd_persists_between_blocks(self) -> None:
        first = self.shell.run("cd /tmp && pwd")
        self.assertIn("/tmp", first.output)
        second = self.shell.run("pwd")
        self.assertEqual(second.cwd, "/tmp")
        self.assertIn("/tmp", second.output)

    def test_a_failure_reports_its_code(self) -> None:
        block = self.shell.run("false")
        self.assertEqual(block.exit_code, 1)
        self.assertTrue(block.failed)

    def test_output_and_errors_both_arrive(self) -> None:
        block = self.shell.run("printf 'ut\\n'; printf 'fel\\n' >&2")
        body = "\n".join(block.output)
        self.assertIn("ut", body)
        self.assertIn("fel", body)

    def test_a_runaway_command_is_interrupted_by_the_timeout(self) -> None:
        started = time.monotonic()
        with mock.patch.object(T, "STOP_GRACE", 0.1), mock.patch.object(T, "RESEND_GRACE", 0.1):
            block = self.shell.run("sleep 30", timeout=0.4)
        self.assertTrue(block.timed_out)
        self.assertLess(time.monotonic() - started, 3.0)
        # The shell survives its interrupted command.
        self.assertEqual(self.shell.run("echo kvar").exit_code, 0)

    def test_an_interrupted_command_keeps_the_shell_state(self) -> None:
        # ^C flushed the input line, and with it the printf that carries the end
        # marker: the shell was restarted and lost every export. Asking for the
        # marker again keeps the session.
        self.shell.run("export HAU_PROBE=kept")
        with mock.patch.object(T, "STOP_GRACE", 0.1), mock.patch.object(T, "RESEND_GRACE", 0.1):
            block = self.shell.run("sleep 30", timeout=0.4)
        self.assertTrue(block.timed_out)
        self.assertEqual(self.shell.run("echo $HAU_PROBE").output, ["kept"])

    def test_exit_ends_the_block_and_a_new_shell_takes_over(self) -> None:
        closed = self.shell.run("exit")
        self.assertIsNone(closed.exit_code)
        self.assertFalse(self.shell.alive)
        block = self.shell.run("echo igen")
        self.assertEqual(block.exit_code, 0)
        self.assertIn("igen", block.output)


@requires_pty
@unittest.skipUnless(T.available() and T.supported(), "needs textual and a pty")
class TestAppHeadless(unittest.IsolatedAsyncioTestCase):
    """The widget tree, driven by real key presses through Textual's pilot."""

    class StubShell(T.PtyShell):
        def __init__(self) -> None:
            super().__init__(cwd="/tmp", shell="/bin/sh")
            self.cwd = "/tmp"
            self.closed = False

        def run(self, command, *, on_output=None, timeout=None, interrupted=None):
            block = T.Block(command=command, cwd=self.cwd, started=time.monotonic())
            block.output = [f"utdata för {command}"]
            block.exit_code = 0
            block.ended = time.monotonic()
            if on_output is not None:
                on_output(block.output[0])
            return block

        def close(self) -> None:
            self.closed = True


    async def type_line(self, pilot, text: str) -> None:
        """Put the whole line in the prompt, then submit it.

        pilot.press() pays Textual's refresh per key: 8 characters cost ~0.5 s
        per command, and typing was 25 s of the suite.
        """
        pilot.app.query_one("#prompt").value = text
        await pilot.press("enter")

    async def _app(self, submitted: list[str] | None = None):
        submitted = submitted if submitted is not None else []
        app_class = T.make_app()
        ui = T.TermUI()
        window = app_class(
            ui,
            submit=submitted.append,
            restart_backend=lambda: True,
            should_exit=lambda: False,
            stats=lambda: {"ctx": "8192", "threads": "4", "memories": "12"},
            shell=self.StubShell(),
        )
        return window, ui, submitted

    async def test_a_command_becomes_a_block(self) -> None:
        window, _ui, _submitted = await self._app()
        async with window.run_test() as pilot:
            await self.type_line(pilot, "echo hej")
            await pilot.pause(0.3)
            self.assertEqual(len(window.blocks), 1)
            self.assertEqual(window.blocks[0].command, "echo hej")
            self.assertEqual(window.blocks[0].exit_code, 0)

    async def test_an_ai_question_goes_to_the_agent(self) -> None:
        window, _ui, submitted = await self._app()
        async with window.run_test() as pilot:
            await self.type_line(pilot, "ai hur mycket disk är kvar")
            await pilot.pause(0.2)
            self.assertEqual(submitted, ["hur mycket disk är kvar"])

    async def test_a_colon_command_lists_the_keys(self) -> None:
        window, _ui, _submitted = await self._app()
        captured: list[str] = []
        async with window.run_test() as pilot:
            window.write_ansi = captured.append  # type: ignore[method-assign]
            await self.type_line(pilot, ":hjälp")
            await pilot.pause(0.2)
        self.assertTrue(any("ctrl-g" in row for row in captured), captured)

    async def test_clear_empties_the_console(self) -> None:
        window, _ui, _submitted = await self._app()
        async with window.run_test() as pilot:
            await self.type_line(pilot, "echo hej")
            await pilot.pause(0.3)
            self.assertTrue(window.terminal_view().children)
            await pilot.press("ctrl+l")
            await pilot.pause(0.2)
            self.assertEqual(list(window.terminal_view().children), [])

    async def test_rerun_replays_the_last_block(self) -> None:
        window, _ui, _submitted = await self._app()
        async with window.run_test() as pilot:
            await self.type_line(pilot, "echo ett")
            await pilot.pause(0.3)
            await self.type_line(pilot, ":kör 1")
            await pilot.pause(0.3)
            self.assertEqual([block.command for block in window.blocks], ["echo ett", "echo ett"])

    async def test_an_empty_line_does_nothing(self) -> None:
        window, _ui, submitted = await self._app()
        async with window.run_test() as pilot:
            await pilot.press("enter")
            await pilot.pause(0.1)
            self.assertEqual(list(window.blocks), [])
            self.assertEqual(submitted, [])

    async def test_the_console_does_not_grow_a_widget_per_command(self) -> None:
        window, _ui, _submitted = await self._app()
        with mock.patch.object(T, "MAX_CONSOLE_WIDGETS", 4):
            async with window.run_test() as pilot:
                for _ in range(6):
                    await self.type_line(pilot, "echo hej")
                    await pilot.pause(0.15)
                children = len(window.terminal_view().children)
        self.assertLessEqual(children, 4, "old blocks must leave the tree")

    async def test_the_ui_is_silent_after_the_app_is_gone(self) -> None:
        # `finish()` (learning, session save) runs after the app exits: the pane
        # used to answer that with NoMatches, and the session was never saved.
        window, ui, _submitted = await self._app()
        async with window.run_test():
            pass
        self.assertIsNone(ui.app)
        ui.note("distilling this session into memory…")
        ui.turn_start("tänker")
        ui.tool_result("shell", __import__("hauhau.tools.base", fromlist=["ok"]).ok("x"))


if __name__ == "__main__":
    unittest.main()
