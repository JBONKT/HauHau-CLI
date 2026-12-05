"""The full-screen interface: transcript wrapping, slicing and chrome."""

from __future__ import annotations

import time
import unittest

from hauhau.llm import Usage
from hauhau.tools.base import ToolResult
from hauhau.tui import (
    RIGHT,
    STYLE_CODE,
    STYLE_FENCE,
    ScreenApp,
    ScreenUI,
    _Inline,
    _Wrapper,
)


def text_of(fragments: list[tuple[str, str]]) -> str:
    return "".join(text for _style, text in fragments)


def lines_of(fragments: list[tuple[str, str]]) -> list[str]:
    return list(text_of(fragments).split("\n"))


class TestWrapper(unittest.TestCase):
    def wrap(self, fragments, width):
        return [text_of(line) for line in _Wrapper().wrap(fragments, width)]

    def test_explicit_newlines_split_lines(self):
        self.assertEqual(self.wrap([("", "one\ntwo\nthree")], 20), ["one", "two", "three"])

    def test_words_wrap_at_the_width(self):
        wrapped = self.wrap([("", "alpha beta gamma delta")], 12)
        self.assertEqual(wrapped, ["alpha beta", "gamma delta"])
        self.assertTrue(all(len(line) <= 12 for line in wrapped))

    def test_a_word_longer_than_the_window_is_split(self):
        wrapped = self.wrap([("", "x" * 25)], 10)
        self.assertEqual(wrapped, ["x" * 10, "x" * 10, "x" * 5])

    def test_styles_survive_wrapping(self):
        wrapped = _Wrapper().wrap([("bold", "hello "), ("", "world")], 40)
        self.assertEqual(wrapped[0], [("bold", "hello "), ("", "world")])

    def test_incremental_feed_matches_one_shot(self):
        fragments = [("", "one two three "), ("", "four five six seven"), ("", "\neight")]
        one_shot = [text_of(line) for line in _Wrapper().wrap(fragments, 11)]

        wrapper = _Wrapper()
        for index in range(1, len(fragments) + 1):
            incremental = [text_of(line) for line in wrapper.wrap(fragments[:index], 11)]
        self.assertEqual(incremental, one_shot)

    def test_a_width_change_rewraps_from_scratch(self):
        fragments = [("", "alpha beta gamma")]
        wrapper = _Wrapper()
        self.assertEqual(len(wrapper.wrap(fragments, 40)), 1)
        self.assertEqual(len(wrapper.wrap(fragments, 6)), 3)

    def test_a_user_bubble_is_right_aligned(self):
        wrapped = _Wrapper().wrap([(RIGHT + "bold", "hello world")], 20)
        self.assertEqual(len(wrapped), 1)
        line = text_of(wrapped[0])
        self.assertEqual(len(line), 20)
        self.assertTrue(line.endswith("hello world "))
        self.assertGreater(len(line) - len(line.lstrip()), 0)
        # The alignment marker must never reach the renderer.
        self.assertFalse(any(style.startswith(RIGHT) for style, _text in wrapped[0]))

    def test_a_bubble_wraps_below_the_full_width(self):
        wrapped = _Wrapper().wrap([(RIGHT + "", "alpha beta gamma delta epsilon zeta")], 40)
        self.assertGreater(len(wrapped), 1)
        for line in wrapped:
            self.assertLessEqual(len(text_of(line)), 40)
        # At most 78% of the window, plus the bubble's own padding.
        self.assertLessEqual(len(text_of(wrapped[0]).strip()), 40)

    def test_shrinking_history_resets(self):
        wrapper = _Wrapper()
        wrapper.wrap([("", "a"), ("", "\nb"), ("", "\nc")], 20)
        self.assertEqual(len(wrapper.wrap([("", "just one")], 20)), 1)


class TestScreenUI(unittest.TestCase):
    def setUp(self):
        self.ui = ScreenUI()

    def test_echo_opens_and_closes_its_line(self):
        self.ui.echo("hello")
        self.assertEqual(text_of(self.ui.fragments), "hello\n\n")
        # The message is a bubble: the wrapper right-aligns it, so it carries the
        # alignment marker and its own background.
        self.assertTrue(self.ui.fragments[-2][0].startswith(RIGHT))
        self.assertIn("bg:", self.ui.fragments[-2][0])

    def test_tokens_do_not_add_a_blank_line_after_the_echo(self):
        self.ui.echo("hello")
        self.ui.token("an ")
        self.ui.token("answer")
        self.assertEqual(text_of(self.ui.fragments), "hello\n\nan answer")

    def test_tokens_render_the_markdown_they_carry(self):
        # The stream is wired to the inline styler, not just to a plain push.
        self.ui.token("Det är **däck**")
        self.assertIn(("bold", "däck"), merged(self.ui.fragments))
        self.assertNotIn("**", text_of(self.ui.fragments))

    def test_turn_start_and_end_clear_the_busy_state(self):
        self.ui.turn_start()
        self.assertTrue(self.ui.busy)
        self.assertTrue(self.ui.follow)
        self.ui.turn_end(Usage(prompt_tokens=3, completion_tokens=7), 1.5)
        self.assertFalse(self.ui.busy)
        self.assertEqual(self.ui.last_usage.completion_tokens, 7)
        self.assertEqual(self.ui.last_elapsed, 1.5)

    def test_tool_call_and_result_render(self):
        self.ui.echo("run it")
        self.ui.tool_call("shell", '{"cmd": "echo hi"}')
        self.ui.tool_result("shell", ToolResult(ok=True, content="hi"))
        text = text_of(self.ui.fragments)
        self.assertIn("⚙ shell", text)
        self.assertIn("✓", text)
        self.assertEqual(self.ui.recent[-1][0], "shell")

    def test_note_marks_errors(self):
        self.ui.note("boom", error=True)
        self.assertIn("✗ boom", text_of(self.ui.fragments))

    def test_status_line_starts_on_its_own_line(self):
        self.ui.token("partial")
        self.ui.status("retrying")
        self.assertIn("\n· retrying", text_of(self.ui.fragments))

    def test_append_ansi_parses_rich_output(self):
        self.ui.append_ansi("\x1b[32mgreen text\x1b[0m\n")
        self.assertIn("green text", text_of(self.ui.fragments))

    def test_scroll_state_starts_following(self):
        self.assertTrue(self.ui.follow)
        self.assertEqual(self.ui.scroll_offset, 0)


class TestScreenApp(unittest.TestCase):
    def make(self, columns: int = 40, rows: int = 12) -> tuple[ScreenApp, ScreenUI]:
        ui = ScreenUI()
        app = ScreenApp(
            ui,
            submit=lambda text: None,
            restart_backend=lambda: None,
            should_exit=lambda: False,
            stats=lambda: {"name": "Hauhau"},
        )
        app._output_size = lambda: (columns, rows)  # type: ignore[method-assign]
        # These tests are about slicing and scrolling a transcript, so they start
        # past the welcome screen; TestChromeFitsTheTerminal covers that instead.
        ui.first_turn = False
        return app, ui

    def test_chat_rows_leave_the_chrome_alone(self):
        # header, status, input: three rows, and the frame lives inside the rest.
        app, _ui = self.make(rows=12)
        self.assertEqual(app._chat_rows(), 9)

    def test_chat_rows_never_collapse(self):
        app, _ui = self.make(rows=3)
        self.assertEqual(app._chat_rows(), 3)

    def test_view_shows_the_newest_lines_while_following(self):
        app, ui = self.make(columns=20, rows=8)
        ui.fragments = [("", "\n".join(f"line {i}" for i in range(1, 31)))]
        view = lines_of(app._chat_view())
        self.assertEqual(len(view), 5)
        self.assertEqual(view[-1], "line 30")
        self.assertEqual(view[0], "line 26")

    def test_view_starts_at_the_top_when_the_history_is_short(self):
        app, ui = self.make(columns=20, rows=8)
        ui.fragments = [("", "line 1\nline 2")]
        self.assertEqual(lines_of(app._chat_view()), ["line 1", "line 2"])

    def test_scrolling_up_freezes_the_view(self):
        app, ui = self.make(columns=20, rows=8)
        ui.fragments = [("", "\n".join(f"line {i}" for i in range(1, 31)))]
        app._chat_view()  # measures the transcript
        app._scroll_page(direction=1)
        self.assertFalse(ui.follow)
        view = lines_of(app._chat_view())
        self.assertEqual((view[0], view[-1]), ("line 23", "line 27"))

    def test_scrolling_back_down_resumes_following(self):
        app, ui = self.make(columns=20, rows=8)
        ui.fragments = [("", "\n".join(f"line {i}" for i in range(1, 31)))]
        app._chat_view()
        app._scroll_page(direction=1)
        app._scroll_page(direction=-1)
        self.assertTrue(ui.follow)
        self.assertEqual(ui.scroll_offset, 0)
        self.assertEqual(lines_of(app._chat_view())[-1], "line 30")

    def test_typing_returns_to_the_newest_line(self):
        app, ui = self.make(columns=20, rows=8)
        ui.fragments = [("", "\n".join(f"line {i}" for i in range(1, 31)))]
        app._chat_view()
        app._scroll_page(direction=1)
        app._on_typed(app.input_buffer)
        self.assertTrue(ui.follow)
        self.assertEqual(lines_of(app._chat_view())[-1], "line 30")

    def test_a_wide_window_draws_the_chat_frame(self):
        app, ui = self.make(columns=80, rows=10)
        ui.fragments = [("", "hello")]
        view = lines_of(app._chat_view())
        self.assertEqual(len(view), 7)  # rows - header/status/input
        self.assertTrue(view[0].startswith("╭") and view[0].endswith("╮"))
        self.assertTrue(view[-1].startswith("╰") and view[-1].endswith("╯"))
        self.assertIn("hauhau", view[0])
        self.assertIn("1-1 of 1", view[-1])
        self.assertTrue(all(len(line) == 80 for line in view))
        self.assertIn("hello", view[1])

    def test_a_narrow_window_drops_the_frame(self):
        app, ui = self.make(columns=40, rows=10)
        ui.fragments = [("", "hello")]
        view = lines_of(app._chat_view())
        self.assertFalse(any(line.startswith(("╭", "│")) for line in view))
        self.assertEqual(view[0], "hello")

    def test_the_header_bar_fills_the_row(self):
        app, _ui = self.make(columns=60, rows=10)
        app.stats = lambda: {"name": "Hauhau", "model": "lfm3", "ctx": "16k"}  # type: ignore
        bar = text_of(app._header())
        self.assertEqual(len(bar), 60)
        self.assertIn("Hauhau", bar)
        self.assertIn("ctx 16k", bar)

    def test_the_status_bar_shows_a_spinner_while_busy(self):
        app, ui = self.make(columns=60, rows=10)
        ui.turn_start("thinking…")
        first = text_of(app._status())
        self.assertIn("thinking…", first)
        deadline = time.monotonic() + 0.2
        while time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertNotEqual(first, text_of(app._status()))

    def test_the_status_bar_shows_the_last_turn_speed(self):
        app, ui = self.make(columns=60, rows=10)
        ui.last_usage = Usage(prompt_tokens=120, completion_tokens=40, tok_per_second=41.0)
        ui.last_elapsed = 2.5
        status = text_of(app._status())
        for fragment in ("2.5s", "40 tok", "41 tok/s", "prompt 120"):
            self.assertIn(fragment, status)

    def test_the_input_buffer_accepts_enter(self):
        """prompt_toolkit 3.0.53 defaults Buffer to multiline, where Enter only
        inserts a newline and the accept handler never runs."""
        app, _ui = self.make()
        self.assertFalse(app.input_buffer.multiline())
        self.assertTrue(app.input_buffer.is_returnable)

    def test_busy_input_is_read_only_through_a_filter(self):
        app, _ui = self.make()
        app._set_read_only(True)
        self.assertTrue(app.input_buffer.read_only())
        app._set_read_only(False)
        self.assertFalse(app.input_buffer.read_only())


def merged(fragments: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Adjacent fragments of one style joined, so a style can be asserted whole."""
    out: list[tuple[str, str]] = []
    for style, text in fragments:
        if out and out[-1][0] == style:
            out[-1] = (style, out[-1][1] + text)
        else:
            out.append((style, text))
    return out


class TestInlineMarkdown(unittest.TestCase):
    """The model writes Markdown; the transcript has to read as an answer."""

    def feed(self, *chunks: str) -> list[tuple[str, str]]:
        inline = _Inline()
        out: list[tuple[str, str]] = []
        for chunk in chunks:
            out.extend(inline.feed(chunk))
        return out

    def test_bold_split_across_two_tokens_loses_both_markers(self):
        # The stream cuts anywhere, so an open marker has to survive the cut.
        fragments = self.feed("Det är **dä", "ck** som gäller")
        self.assertEqual(text_of(fragments), "Det är däck som gäller")
        self.assertIn(("bold", "däck"), merged(fragments))

    def test_inline_code_is_styled_and_unmarked(self):
        fragments = self.feed("kör `-q` för tyst")
        self.assertEqual(text_of(fragments), "kör -q för tyst")
        self.assertIn((STYLE_CODE, "-q"), merged(fragments))

    def test_a_fence_keeps_its_asterisks_and_drops_the_language_tag(self):
        fragments = self.feed("```bash\nls *.py\n```\n")
        self.assertEqual(text_of(fragments), "\nls *.py\n\n")
        self.assertIn((STYLE_FENCE, "ls *.py"), merged(fragments))

    def test_a_heading_drops_its_hashes_and_ends_with_the_line(self):
        fragments = self.feed("## Så kör du\n\nvanlig text")
        self.assertEqual(text_of(fragments), "Så kör du\n\nvanlig text")
        self.assertIn(("bold", "Så kör du"), merged(fragments))
        self.assertEqual(merged(fragments)[-1][0], "")  # the bold stops at the newline

    def test_a_leading_dash_becomes_a_bullet(self):
        self.assertEqual(text_of(self.feed("- ett\n- två")), "• ett\n• två")

    def test_arithmetic_keeps_its_star(self):
        # Only a doubled marker opens emphasis; 3*4 must stay 3*4.
        self.assertEqual(text_of(self.feed("3*4 = 12")), "3*4 = 12")


class TestChromeFitsTheTerminal(unittest.TestCase):
    """Chrome that overflows its row pushes the layout: the one thing a
    fixed-size screen must never do."""

    def make(self, columns: int, rows: int = 20) -> tuple[ScreenApp, ScreenUI]:
        ui = ScreenUI()
        stats = {
            "name": "Hauhau",
            "model": "gemma-4-e2b",
            "ctx": "16k",
            "threads": "4",
            "ram": "1.4 GB",
            "workspace": "~/HauHau-CLI",
            "memories": "211",
        }
        app = ScreenApp(
            ui,
            submit=lambda text: None,
            restart_backend=lambda: None,
            should_exit=lambda: False,
            stats=lambda: dict(stats),
        )
        app._output_size = lambda: (columns, rows)  # type: ignore[method-assign]
        return app, ui

    def test_the_header_is_exactly_as_wide_as_the_terminal(self):
        for columns in (40, 60, 80, 100, 160):
            app, _ui = self.make(columns)
            self.assertEqual(len(text_of(app._header())), columns)

    def test_the_header_drops_whole_chips_when_it_runs_out_of_room(self):
        narrow, _ui = self.make(40)
        wide, _ui = self.make(160)
        self.assertIn("model", text_of(narrow._header()))
        self.assertNotIn("mem 211", text_of(narrow._header()))
        self.assertIn("mem 211", text_of(wide._header()))

    def test_the_status_row_never_overflows(self):
        for columns in (30, 40, 60, 120):
            app, ui = self.make(columns)
            ui.last_usage = Usage(prompt_tokens=1180, completion_tokens=64, tok_per_second=38.0)
            ui.last_elapsed = 2.4
            self.assertEqual(len(text_of(app._status())), columns)
            ui.turn_start("thinking…")
            self.assertEqual(len(text_of(app._status())), columns)

    def test_the_status_row_drops_a_metric_before_it_clips_one(self):
        app, ui = self.make(34)
        ui.last_usage = Usage(prompt_tokens=1180, completion_tokens=64, tok_per_second=38.0)
        ui.last_elapsed = 2.4
        row = text_of(app._status())
        self.assertEqual(len(row), 34)
        self.assertNotIn("…", row)
        self.assertIn("2.4s", row)  # the first metric is the last to go
        self.assertNotIn("prompt 1180", row)

    def test_an_empty_transcript_says_what_this_is(self):
        app, _ui = self.make(90)
        view = lines_of(app._chat_view())
        self.assertIn("Ask a question, or hand it a task.", "\n".join(view))
        # Nothing to count yet, so the bottom edge stays bare.
        self.assertTrue(view[-1].startswith("╰") and "of" not in view[-1])

    def test_the_counter_returns_with_a_conversation(self):
        app, ui = self.make(90)
        ui.echo("hello")
        footer = lines_of(app._chat_view())[-1]
        self.assertIn("1-", footer)
        self.assertIn(" of ", footer)

    def test_startup_notes_do_not_cost_the_welcome(self):
        # config warnings and the prompt version land in the transcript before
        # the first turn; the one screen that explains the app has to survive them
        app, ui = self.make(90)
        ui.status("config: ignoring ./config.toml")
        view = "\n".join(lines_of(app._chat_view()))
        self.assertIn("Ask a question, or hand it a task.", view)
        self.assertIn("config: ignoring ./config.toml", view)
        self.assertTrue(lines_of(app._chat_view())[-1].startswith("╰"))


if __name__ == "__main__":
    unittest.main()
