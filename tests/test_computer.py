from __future__ import annotations

import unittest
from unittest import mock

from hauhau.config import Config
from hauhau.tools import computer as computer_mod
from hauhau.tools.computer import build


class ComputerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = build(Config(), None)[0].run

    def test_see_returns_the_front_window(self) -> None:
        with mock.patch.object(computer_mod, "_osascript", return_value=(0, "Safari | Sök\n1. AXButton Sök @ 10,20")):
            result = self.run({"action": "see"})
        self.assertTrue(result.ok)
        self.assertIn("Safari", result.content)
        self.assertIn("10,20", result.content)

    def test_click_stays_on_the_screen(self) -> None:
        with mock.patch.object(computer_mod, "_screen", return_value=(100, 80)):
            result = self.run({"action": "click", "x": 400, "y": 10})
        self.assertFalse(result.ok)
        self.assertIn("outside", result.content)

    def test_click_posts_when_the_point_is_on_screen(self) -> None:
        with (
            mock.patch.object(computer_mod, "_screen", return_value=(1440, 900)),
            mock.patch.object(computer_mod, "_click") as click,
        ):
            result = self.run({"action": "click", "x": 12, "y": 34})
        self.assertTrue(result.ok)
        click.assert_called_once_with(12, 34, "left", 1)

    def test_type_refuses_a_blocked_mac(self) -> None:
        blocked = (1, "osascript is not allowed assistive access")
        with mock.patch.object(computer_mod, "_osascript", return_value=blocked):
            result = self.run({"action": "type", "text": "hej"})
        self.assertFalse(result.ok)
        self.assertIn("Accessibility", result.content)

    def test_scroll_does_not_move_the_pointer_without_coordinates(self) -> None:
        with (
            mock.patch.object(computer_mod, "_move") as move,
            mock.patch.object(computer_mod, "_wheel") as wheel,
        ):
            result = self.run({"action": "scroll", "lines": -2})
        self.assertTrue(result.ok)
        move.assert_not_called()
        wheel.assert_called_once_with(-2)

    def test_key_rejects_two_keys(self) -> None:
        result = self.run({"action": "key", "text": "cmd a b"})
        self.assertFalse(result.ok)
