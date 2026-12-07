"""The memory and tool bank: the screen behind ``hauhau --bank``."""

from __future__ import annotations

import unittest
from unittest import mock

from hauhau.bank import (
    BankApp,
    BankSnapshot,
    BankTool,
    ToolCard,
    load_snapshot,
    memory_content,
    stats_content,
)
from hauhau.cli import build_parser
from hauhau.config import Config


def sample(**kwargs: object) -> BankSnapshot:
    tools = (
        BankTool("shell", "⌨", "Run a bash command"),
        BankTool("read_file", "☰", "Read a UTF-8 text file"),
        BankTool("grep", "⌕", "Search file contents"),
        BankTool("web_fetch", "⬡", "Fetch a web page"),
        BankTool("agenda", "◷", "Show what is on the calendar"),
    )
    base: dict[str, object] = {
        "memories": ("alpha brakes", "beta disk", "gamma host", "delta path"),
        "tools": tools,
        "cpu": "2.5 GHz",
        "ram": "8 GB",
        "server_online": True,
        "user": "user",
        "host": "host",
    }
    base.update(kwargs)
    return BankSnapshot(**base)  # type: ignore[arg-type]


class TestBankFlag(unittest.TestCase):
    def test_the_parser_still_has_bank(self) -> None:
        """``hauhau --bank`` stays on the parser. A platform patch must not drop it."""
        options = [
            action.option_strings
            for action in build_parser()._actions
            if "--bank" in action.option_strings
        ]
        self.assertEqual(options, [["--bank"]])


class TestCopy(unittest.TestCase):
    def test_memory_block_matches_the_screen_labels(self) -> None:
        text = memory_content(
            ["alpha brakes", "beta disk", "gamma host"],
            [BankTool("shell", "⌨", "Run a bash command"), BankTool("grep", "⌕", "Search")],
        ).plain
        self.assertIn("Permanent Memory", text)
        self.assertIn("Searchable Memory: [alpha brakes, beta disk, gamma host]", text)
        self.assertIn("Tool Bank", text)
        self.assertIn("Searchable Tools: [shell, grep]", text)

    def test_an_empty_memory_says_so(self) -> None:
        text = memory_content([], [BankTool("shell", "⌨", "Run")]).plain
        self.assertIn("Searchable Memory: (none stored yet)", text)
        self.assertIn("Searchable Tools: [shell]", text)

    def test_brackets_in_a_memory_stay_visible(self) -> None:
        text = memory_content(["see [notes]"], []).plain
        self.assertIn("[see [notes]]", text)

    def test_stats_name_the_clock_the_ram_and_the_server(self) -> None:
        online = stats_content("2.5 GHz", "8 GB", True).plain
        self.assertIn("System Stats", online)
        self.assertIn("2.5 GHz", online)
        self.assertIn("8 GB", online)
        self.assertIn("Online", online)
        self.assertIn("Offline", stats_content("2.5 GHz", "8 GB", False).plain)


class TestBankScreen(unittest.IsolatedAsyncioTestCase):
    async def test_it_mounts_the_bank(self) -> None:
        app = BankApp(sample())
        async with app.run_test(size=(90, 36)) as pilot:
            await pilot.pause()
            self.assertIn("active", app.query_one("#menu-tools").classes)
            self.assertIn("active", app.query_one("#tab-memory").classes)
            self.assertNotIn("active", app.query_one("#tab-tools").classes)
            memory = app.query_one("#memory-block").render().plain
            self.assertIn("Permanent Memory", memory)
            self.assertIn("Tool Bank", memory)
            self.assertGreaterEqual(len(app.query(ToolCard)), 5)
            stats = app.query_one("#stats").render().plain
            self.assertIn("2.5 GHz", stats)
            self.assertIn("8 GB", stats)
            self.assertIn("Online", stats)
            self.assertEqual(app.query_one("#prompt-user").render().plain, "user")
            self.assertEqual(app.query_one("#prompt-at").render().plain, "@host")

    async def test_arrows_move_the_selected_card(self) -> None:
        app = BankApp(sample())
        async with app.run_test(size=(90, 36)) as pilot:
            await pilot.pause()
            self.assertEqual(app.selected, 0)
            await pilot.press("down")
            self.assertEqual(app.selected, 2)
            self.assertIn("selected", app.query_one("#card-2").classes)
            self.assertIn("selected", app.query_one("#desc-2").classes)
            self.assertNotIn("selected", app.query_one("#card-0").classes)

    async def test_the_filter_narrows_tools_and_memories(self) -> None:
        app = BankApp(sample())
        async with app.run_test(size=(90, 36)) as pilot:
            await pilot.pause()
            app.query_one("#prompt").focus()
            await pilot.press("g", "r", "e", "p")
            await pilot.pause()
            names = [card.tool.name for card in app.query(ToolCard)]
            self.assertEqual(names, ["grep"])
            memory = app.query_one("#memory-block").render().plain
            self.assertNotIn("alpha brakes", memory)

    async def test_tools_tab_hides_the_memory_prose(self) -> None:
        app = BankApp(sample())
        async with app.run_test(size=(90, 36)) as pilot:
            await pilot.pause()
            await pilot.click("#tab-tools")
            self.assertFalse(app.query_one("#memory-block").display)
            self.assertIn("active", app.query_one("#tab-tools").classes)
            self.assertTrue(app.query(ToolCard))

    async def test_help_replaces_the_description_list(self) -> None:
        app = BankApp(sample())
        async with app.run_test(size=(90, 36)) as pilot:
            await pilot.pause()
            await pilot.click("#menu-help")
            self.assertIn("active", app.query_one("#menu-help").classes)
            self.assertFalse(app.query_one("#desc-rows").display)
            self.assertIn("arrows", app.query_one("#note").render().plain)

    async def test_a_click_selects_that_card(self) -> None:
        app = BankApp(sample())
        async with app.run_test(size=(90, 36)) as pilot:
            await pilot.pause()
            await pilot.click("#card-3")
            self.assertEqual(app.selected, 3)
            self.assertIn("selected", app.query_one("#desc-3").classes)


class TestLoadSnapshot(unittest.TestCase):
    def test_missing_brain_is_not_created(self) -> None:
        cfg = Config()
        cfg.logging.data_dir = "/tmp/hauhau-bank-does-not-exist"
        cfg.brain.enabled = True
        with mock.patch("hauhau.bank._server_online", return_value=False), \
                mock.patch("hauhau.bank.probe") as probe:
            probe.return_value.cpu = "Test CPU"
            probe.return_value.ram_gb = 8.0
            snapshot = load_snapshot(cfg)
        self.assertEqual(snapshot.memories, ())
        self.assertIn("shell", [tool.name for tool in snapshot.tools])
        self.assertFalse(snapshot.server_online)
        self.assertEqual(snapshot.ram, "8 GB")


if __name__ == "__main__":
    unittest.main()
