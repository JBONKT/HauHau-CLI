"""Ralph review, error classes, session learning, and prefix prediction."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hauhau.agent import Agent
from hauhau.config import Config
from hauhau.llm import Completion, ToolCall
from hauhau.ralph.errors import classify
from hauhau.ralph.review import judge
from hauhau.ralph.session import RalphSession
from hauhau.suggest import complete_pattern
from hauhau.tools.base import Registry, Tool, fail, ok


class TestClassify(unittest.TestCase):
    def test_classes(self) -> None:
        self.assertEqual(classify("json decode error at line 1"), "syntax")
        self.assertEqual(classify("permission denied"), "permissions")
        self.assertEqual(classify("No space left on device"), "resources")
        self.assertEqual(classify("no such file"), "data")
        self.assertEqual(classify("unknown tool 'nope'"), "tool")
        self.assertEqual(classify("nope"), "unknown")
        self.assertEqual(classify("", PermissionError("no")), "permissions")

    def test_retry_then_review_then_stop(self) -> None:
        first = judge("syntax", 1, "shell")
        self.assertFalse(first.accept)
        self.assertIn("syntax (1/5)", first.note)
        review = judge("syntax", 4, "shell")
        self.assertIn("self-review", review.note)
        self.assertFalse(review.accept)
        done = judge("syntax", 6, "shell")
        self.assertTrue(done.accept)
        self.assertIn("budget spent", done.note)


class TestSession(unittest.TestCase):
    def test_pause_blocks_patterns_and_reset_clears_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.mkdir(exist_ok=True)
            session = RalphSession(root, explore=0)
            session.observe_input("how much disk is left")
            self.assertEqual(session.lines(), ["how much disk is left"])
            session.pause()
            session.observe_input("show the mail I missed")
            self.assertEqual(session.lines(), ["how much disk is left"])
            reloaded = RalphSession(root)
            self.assertTrue(reloaded.paused)
            session.reset()
            self.assertEqual(session.lines(), [])
            self.assertFalse(session.paused)
            self.assertFalse((root / "ralph" / "patterns.json").exists())

    def test_a_repeated_failure_changes_the_note(self) -> None:
        session = RalphSession(None, explore=0)
        first = session.review_failure("shell", "permission denied", "{}")
        second = session.review_failure("shell", "permission denied", "{}")
        self.assertIn("permissions (1/5)", first.note)
        self.assertIn("permissions (2/5)", second.note)
        self.assertTrue(session.recent_changes())


class TestLoop(unittest.TestCase):
    def test_a_failed_tool_is_reviewed_in_the_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config()
            cfg.logging.data_dir = tmp
            cfg.brain.enabled = False
            cfg.tools.workspace = tmp

            def denied(_args):
                return fail("permission denied")

            registry = Registry(
                [
                    Tool("denied", "Fails.", {"type": "object", "properties": {}}, denied),
                ]
            )

            class Client:
                def chat(self, messages, tools=None, **kwargs):
                    if not any(message.get("role") == "tool" for message in messages):
                        return Completion(
                            tool_calls=[ToolCall(id="c1", name="denied", arguments="{}")],
                            finish_reason="tool_calls",
                        )
                    return Completion(content="blocked", finish_reason="stop")

            agent = Agent(cfg, Client(), registry, brain=None)
            text = agent.run_turn("write the export")
            self.assertEqual(text, "blocked")
            tool_messages = [message for message in agent.messages if message.get("role") == "tool"]
            self.assertIn("permissions", tool_messages[0]["content"])
            self.assertIn("ralph:", tool_messages[0]["content"])
            self.assertIn("ralph", agent.system_prompt("write the export").casefold())

    def test_a_clean_answer_earns_a_positive_reward(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config()
            cfg.logging.data_dir = tmp
            cfg.brain.enabled = False

            class Client:
                def chat(self, messages, tools=None, **kwargs):
                    return Completion(content="done", finish_reason="stop")

            agent = Agent(cfg, Client(), Registry([]), brain=None)
            agent.run_turn("status")
            self.assertGreater(agent.ralph.last_reward, 0)


class TestPredict(unittest.TestCase):
    def test_the_common_continuation_wins(self) -> None:
        history = [
            "validate the orders feed",
            "validate the orders feed again",
            "validate the customers extract",
        ]
        suggestion = complete_pattern("validate the ", history)
        self.assertIsNotNone(suggestion)
        assert suggestion is not None
        self.assertEqual(suggestion.source, "pattern")
        self.assertTrue(suggestion.text.startswith("validate the "))
        self.assertIn("orders", suggestion.completion)


class TestOkTool(unittest.TestCase):
    def test_success_is_not_marked_as_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config()
            cfg.logging.data_dir = tmp
            cfg.brain.enabled = False

            def echo(_args):
                return ok("rows=2")

            registry = Registry(
                [
                    Tool("echo", "Echo.", {"type": "object", "properties": {}}, echo),
                ]
            )

            class Client:
                def __init__(self) -> None:
                    self.calls = 0

                def chat(self, messages, tools=None, **kwargs):
                    self.calls += 1
                    if self.calls == 1:
                        return Completion(
                            tool_calls=[ToolCall(id="c1", name="echo", arguments="{}")],
                            finish_reason="tool_calls",
                        )
                    return Completion(content="two rows", finish_reason="stop")

            agent = Agent(cfg, Client(), registry, brain=None)
            self.assertEqual(agent.run_turn("count rows"), "two rows")
            self.assertEqual(agent.ralph.last_note, "")
