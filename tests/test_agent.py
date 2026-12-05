from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from hauhau.agent import (
    NUDGE_DECIDE,
    UI,
    Agent,
    asks_instead_of_acting,
    cites_tool,
    commands_to_run,
    is_continue_cue,
    is_greeting,
    narrates_checklist,
    offers_to_act,
    recover_written_call,
    says_it_cannot,
    written_instead_of_called,
)
from hauhau.config import Config
from hauhau.llm import Completion, ToolCall, Usage
from hauhau.tools.base import Registry, Tool, fail, ok


class FakeClient:
    """Scripted stand-in for LlamaClient."""

    def __init__(self, completions: list[Completion]) -> None:
        self.completions = list(completions)
        self.calls: list[dict] = []

    def chat(self, messages, tools=None, **kwargs) -> Completion:
        self.calls.append({"messages": messages, "tools": tools, **kwargs})
        if not self.completions:
            return Completion(content="(ran out of scripted replies)", finish_reason="stop")
        return self.completions.pop(0)


def tool_call(name: str = "echo", args: str = '{"text":"hi"}', call_id: str = "c1") -> Completion:
    return Completion(tool_calls=[ToolCall(id=call_id, name=name, arguments=args)], finish_reason="tool_calls")


def reply(text: str) -> Completion:
    return Completion(content=text, finish_reason="stop", usage=Usage(completion_tokens=5, tok_per_second=27.0))


def make_registry(log: list) -> Registry:
    def echo(args):
        log.append(args.get("text"))
        return ok(f"echoed {args.get('text')}")

    return Registry(
        [
            Tool(
                "echo",
                "Echo text back.",
                {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
                echo,
            ),
            Tool(
                "boom",
                "Always raises.",
                {"type": "object", "properties": {}},
                lambda args: (_ for _ in ()).throw(RuntimeError("kaboom")),
            ),
            Tool("denied", "Always fails cleanly.", {"type": "object", "properties": {}}, lambda args: fail("nope")),
        ]
    )


class SpyUI(UI):
    """Records what the CLI would have shown."""

    def __init__(self) -> None:
        self.statuses: list[str] = []
        self.tokens: list[str] = []

    def status(self, text: str) -> None:
        self.statuses.append(text)

    def token(self, text: str) -> None:
        self.tokens.append(text)


class FakeAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def log(self, event: str, **fields) -> None:
        self.events.append({"event": event, **fields})


class AgentTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg = Config()
        self.cfg.logging.data_dir = str(self.root / "data")
        self.cfg.tools.workspace = str(self.root)
        self.cfg.brain.enabled = False
        self.log: list = []

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def make_agent(self, client, ui=None, **cfg_overrides) -> Agent:
        for key, value in cfg_overrides.items():
            setattr(self.cfg.agent, key, value)
        return Agent(self.cfg, client, make_registry(self.log), brain=None, ui=ui or UI())


class TestToolLoop(AgentTestCase):
    def test_single_tool_call_then_answer(self) -> None:
        client = FakeClient([tool_call(), reply("done: hi")])
        agent = self.make_agent(client)
        text = agent.run_turn("say hi")

        self.assertEqual(text, "done: hi")
        self.assertEqual(self.log, ["hi"])
        roles = [m["role"] for m in agent.messages]
        self.assertEqual(roles, ["user", "assistant", "tool", "assistant"])
        self.assertEqual(agent.messages[1]["tool_calls"][0]["function"]["name"], "echo")
        self.assertEqual(agent.messages[2]["tool_call_id"], "c1")
        self.assertIn("echoed hi", agent.messages[2]["content"])

    def test_tool_message_shape_matches_openai(self) -> None:
        client = FakeClient([tool_call(), reply("ok")])
        agent = self.make_agent(client)
        agent.run_turn("go")
        tool_msg = agent.messages[2]
        self.assertEqual(tool_msg["role"], "tool")
        self.assertEqual(tool_msg["name"], "echo")
        self.assertIn("tool_call_id", tool_msg)

    def test_tools_are_offered_on_first_call(self) -> None:
        client = FakeClient([reply("no tools needed")])
        agent = self.make_agent(client)
        agent.run_turn("hello")
        self.assertIsNotNone(client.calls[0]["tools"])
        names = [t["function"]["name"] for t in client.calls[0]["tools"]]
        self.assertIn("echo", names)

    def test_multiple_tool_calls_in_one_turn(self) -> None:
        multi = Completion(
            tool_calls=[
                ToolCall(id="a", name="echo", arguments='{"text":"one"}'),
                ToolCall(id="b", name="echo", arguments='{"text":"two"}'),
            ],
            finish_reason="tool_calls",
        )
        client = FakeClient([multi, reply("both done")])
        agent = self.make_agent(client)
        agent.run_turn("do both")
        self.assertEqual(self.log, ["one", "two"])
        self.assertEqual([m["role"] for m in agent.messages].count("tool"), 2)

    def test_unknown_tool_reports_available_tools(self) -> None:
        client = FakeClient([tool_call(name="nope"), reply("adapted")])
        agent = self.make_agent(client)
        agent.run_turn("try")
        self.assertIn("unknown tool", agent.messages[2]["content"])
        self.assertIn("echo", agent.messages[2]["content"])

    def test_crashing_tool_does_not_kill_the_turn(self) -> None:
        client = FakeClient([tool_call(name="boom"), reply("recovered")])
        agent = self.make_agent(client)
        text = agent.run_turn("boom")
        self.assertEqual(text, "recovered")
        self.assertIn("kaboom", agent.messages[2]["content"])

    def test_failed_tool_result_is_passed_through(self) -> None:
        client = FakeClient([tool_call(name="denied"), reply("fine")])
        agent = self.make_agent(client)
        agent.run_turn("x")
        self.assertIn("nope", agent.messages[2]["content"])

    def test_malformed_arguments_are_reported_not_raised(self) -> None:
        client = FakeClient([tool_call(args="{not json"), reply("handled")])
        agent = self.make_agent(client)
        text = agent.run_turn("x")
        self.assertEqual(text, "handled")
        self.assertIn("malformed JSON", agent.messages[2]["content"])

    def test_step_budget_forces_a_final_answer_without_dropping_tools(self) -> None:
        """The last call keeps the schemas and says "no more tools" in the tail.

        Dropping `tools` changes the rendered prompt from token 0, and this is the
        largest prompt of the turn: the whole prefix cache was lost exactly when
        it would have helped most.
        """
        client = FakeClient([tool_call(call_id="1"), tool_call(call_id="2"), reply("forced")])
        agent = self.make_agent(client, max_steps=2)
        text = agent.run_turn("loop please")
        self.assertEqual(text, "forced")
        self.assertEqual(len(client.calls), 3)
        self.assertIsNotNone(client.calls[1]["tools"])
        self.assertIsNotNone(client.calls[2]["tools"], "the schemas must stay in the request")
        self.assertEqual(client.calls[2]["tools"], client.calls[1]["tools"])
        self.assertIn("No further tool calls", client.calls[2]["messages"][-1]["content"])


class TestCallWrittenAsText(AgentTestCase):
    """This GGUF's template sometimes leaves the call in `content`.

    The markup was printed as the answer and nothing ran; the loop now turns it
    back into a call and executes it.
    """

    def test_a_written_call_is_parsed(self) -> None:
        from hauhau.agent import parse_written_call

        known = {"shell", "grep"}
        self.assertEqual(
            parse_written_call('shell{cmd:<|"|>ls -l /tmp<|"|>}', known),
            ("shell", {"cmd": "ls -l /tmp"}),
        )
        self.assertEqual(
            parse_written_call('grep{pattern:<|"|>TODO<|"|>,path:<|"|>/src<|"|>}<tool_call|>', known),
            ("grep", {"pattern": "TODO", "path": "/src"}),
        )
        self.assertEqual(
            parse_written_call('<|tool_call>call:shell{cmd:<|"|>echo hi<|"|>}', known),
            ("shell", {"cmd": "echo hi"}),
        )

    def test_prose_and_unknown_tools_are_not_calls(self) -> None:
        from hauhau.agent import parse_written_call

        known = {"shell"}
        for text in (
            "Det finns 3 filer i /tmp.",
            "Här är svaret: shell{cmd:x}",
            'unknown_tool{cmd:<|"|>x<|"|>}',
            "shell{cmd:}",
            "",
        ):
            self.assertIsNone(parse_written_call(text, known), text)

    def test_the_loop_runs_the_recovered_call(self) -> None:
        client = FakeClient([reply('echo{text:<|"|>recovered<|"|>}'), reply("klart")])
        agent = self.make_agent(client)
        text = agent.run_turn("kor det")
        self.assertEqual(text, "klart")
        self.assertEqual(self.log, ["recovered"], "the written call never ran")
        self.assertEqual(len(client.calls), 2)


class TestTruncation(AgentTestCase):
    def test_prose_uses_the_configured_max_tokens(self) -> None:
        client = FakeClient([reply("short")])
        agent = self.make_agent(client)
        agent.run_turn("hi")
        self.assertEqual(client.calls[0]["max_tokens"], self.cfg.generation.max_tokens)

    def test_tool_turn_uses_the_same_budget_as_prose(self) -> None:
        # Regression: tool turns were capped at 512, which silently truncated
        # any answer longer than ~400 words mid-sentence.
        client = FakeClient([tool_call(), reply("done")])
        agent = self.make_agent(client)
        agent.run_turn("go")
        for call in client.calls:
            self.assertEqual(call["max_tokens"], self.cfg.generation.max_tokens)

    def test_truncated_tool_call_is_not_executed(self) -> None:
        cut = Completion(
            tool_calls=[ToolCall(id="c1", name="echo", arguments='{"text":"partial')],
            finish_reason="length",
        )
        client = FakeClient([cut, reply("retried smaller")])
        agent = self.make_agent(client)
        agent.run_turn("write a lot")
        self.assertEqual(self.log, [], "a cut-off call must not run with guessed arguments")
        self.assertIn("cut off", agent.messages[2]["content"])
        self.assertIn("NOT run", agent.messages[2]["content"])

    def test_cut_off_answer_is_announced(self) -> None:
        ui = SpyUI()
        client = FakeClient([Completion(content="This sentence stops", finish_reason="length")])
        agent = self.make_agent(client, ui=ui)
        agent.run_turn("write a long essay")
        self.assertTrue(any("cut off" in s for s in ui.statuses), ui.statuses)
        self.assertTrue(any("max_tokens" in s for s in ui.statuses), ui.statuses)

    def test_complete_answer_raises_no_warning(self) -> None:
        ui = SpyUI()
        agent = self.make_agent(FakeClient([reply("all done")]), ui=ui)
        agent.run_turn("hi")
        self.assertEqual(ui.statuses, [])


class TestCompression(AgentTestCase):
    def test_short_conversation_is_untouched(self) -> None:
        client = FakeClient([])
        agent = self.make_agent(client)
        agent.messages = [{"role": "user", "content": "hi"}]
        self.assertFalse(agent.compress_if_needed())

    def test_long_conversation_is_summarised(self) -> None:
        client = FakeClient([reply("- user asked about disks\n- we checked df")])
        agent = self.make_agent(client, context_budget_tokens=60, keep_recent_turns=1)
        agent.messages = [
            {"role": "user", "content": "a" * 200},
            {"role": "assistant", "content": "b" * 200},
            {"role": "user", "content": "c" * 200},
            {"role": "assistant", "content": "d" * 200},
        ]
        self.assertTrue(agent.compress_if_needed())
        self.assertIn("df", agent.summary)
        self.assertLess(len(agent.messages), 4)
        self.assertEqual(agent.messages[0]["content"], "c" * 200)

    def test_oversized_summary_is_folded(self) -> None:
        """A summary that outgrew the budget used to block compression forever."""
        client = FakeClient([reply("- we discussed disks\n- df showed 40 GB free")])
        agent = self.make_agent(client, context_budget_tokens=600, keep_recent_turns=1)
        agent.summary = "old note about the machine. " * 400  # ~3k tokens on its own
        agent.messages = [
            {"role": "user", "content": "a" * 200},
            {"role": "assistant", "content": "b" * 200},
            {"role": "user", "content": "c" * 200},
            {"role": "assistant", "content": "d" * 200},
        ]
        self.assertTrue(agent.compress_if_needed())
        self.assertLessEqual(len(agent.summary), agent.summary_cap_tokens() * 4 + 40)
        self.assertIn("df", agent.summary)
        # Settles: a second pass has nothing left to do, so no model thrash.
        self.assertFalse(agent.compress_if_needed())

    def test_fold_summary_falls_back_when_the_model_returns_nothing(self) -> None:
        agent = self.make_agent(FakeClient([reply("")]), context_budget_tokens=600)
        folded = agent._fold_summary("x" * 4000, 200)
        self.assertLess(len(folded), 4000)
        self.assertIn("earlier notes dropped", folded)

    def test_never_cuts_between_tool_call_and_result(self) -> None:
        agent = self.make_agent(FakeClient([]))
        agent.messages = [
            {"role": "user", "content": "x"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
            {"role": "tool", "tool_call_id": "1", "content": "out"},
        ]
        self.assertEqual(agent._safe_split(2), 0, "trimming here would orphan the tool result")

    def test_keeps_the_requested_turns(self) -> None:
        # Regression: the first boundary at or after the target was taken, which
        # kept one message where `keep` promised several.
        agent = self.make_agent(FakeClient([]))
        agent.messages = [
            {"role": "user", "content": "turn 1"},
            {"role": "assistant", "content": "a"},
            {"role": "assistant", "content": "b"},
            {"role": "assistant", "content": "c"},
            {"role": "assistant", "content": "d"},
            {"role": "user", "content": "turn 2"},
            {"role": "assistant", "content": "e"},
            {"role": "assistant", "content": "f"},
            {"role": "assistant", "content": "g"},
            {"role": "assistant", "content": "h"},
            {"role": "assistant", "content": "i"},
        ]
        keep = 4
        cut = agent._safe_split(keep)
        self.assertEqual(cut, 5)
        self.assertGreaterEqual(len(agent.messages) - cut, keep)

    def test_makes_progress_when_no_late_boundary_exists(self) -> None:
        # Regression: with a small budget the tail can be one tool-loop turn, so
        # no user message sits at the split point. Returning 0 there meant the
        # transcript was never trimmed again and grew past the budget forever.
        agent = self.make_agent(FakeClient([]))
        agent.messages = [
            {"role": "user", "content": "1"},
            {"role": "assistant", "content": "2"},
            {"role": "user", "content": "3"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "t"}]},
            {"role": "tool", "tool_call_id": "t", "content": "out"},
            {"role": "assistant", "content": "4"},
        ]
        self.assertEqual(agent._safe_split(2), 2, "must fall back to the earliest boundary")

    def test_no_boundary_means_no_cut(self) -> None:
        agent = self.make_agent(FakeClient([]))
        agent.messages = [
            {"role": "user", "content": "1"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "t"}]},
            {"role": "tool", "tool_call_id": "t", "content": "out"},
        ]
        self.assertEqual(agent._safe_split(2), 0)

    def test_cuts_at_user_boundary(self) -> None:
        agent = self.make_agent(FakeClient([]))
        agent.messages = [
            {"role": "user", "content": "1"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
            {"role": "tool", "tool_call_id": "1", "content": "out"},
            {"role": "user", "content": "2"},
            {"role": "assistant", "content": "answer"},
        ]
        self.assertEqual(agent._safe_split(2), 3)
        self.assertEqual(agent.messages[3]["role"], "user")


class TestRepeatedCall(unittest.TestCase):
    """A repeat of a call that just failed costs a whole model step."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg = Config()
        self.cfg.logging.data_dir = str(self.root / "data")
        self.cfg.brain.enabled = False
        self.runs = 0

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _agent(self, completions, audit=None):
        def fails(_args):
            self.runs += 1
            return fail("permission denied")

        registry = Registry(
            [
                Tool("denied", "Always fails.", {"type": "object", "properties": {}}, fails),
                Tool(
                    "echo",
                    "Echoes.",
                    {"type": "object", "properties": {"text": {"type": "string"}}},
                    lambda args: ok(f"echoed {args.get('text')}"),
                ),
            ]
        )
        return Agent(self.cfg, FakeClient(completions), registry, brain=None, audit=audit)

    def test_the_same_failing_call_runs_once(self) -> None:
        agent = self._agent(
            [
                tool_call(name="denied", args="{}", call_id="a"),
                tool_call(name="denied", args="{}", call_id="b"),
                reply("jag kommer inte åt filen"),
            ]
        )
        text = agent.run_turn("läs filen")

        self.assertEqual(self.runs, 1, "the second identical call must not run")
        self.assertEqual(agent.skipped_repeats, 1)
        self.assertEqual(text, "jag kommer inte åt filen")
        skipped = [m for m in agent.messages if m.get("role") == "tool" and "NOT RUN" in m["content"]]
        self.assertEqual(len(skipped), 1)
        self.assertIn("permission denied", skipped[0]["content"])
        self.assertIn("load the matching skill", skipped[0]["content"])

    def test_whitespace_differences_are_still_the_same_call(self) -> None:
        agent = self._agent(
            [
                tool_call(name="denied", args='{"a": 1}', call_id="a"),
                tool_call(name="denied", args='{ "a":  1 }', call_id="b"),
                reply("klart"),
            ]
        )
        agent.run_turn("go")
        self.assertEqual(self.runs, 1)
        self.assertEqual(agent.skipped_repeats, 1)

    def test_a_different_call_after_a_failure_still_runs(self) -> None:
        agent = self._agent(
            [
                tool_call(name="denied", args="{}", call_id="a"),
                tool_call(name="echo", args='{"text":"hi"}', call_id="b"),
                reply("klart"),
            ]
        )
        agent.run_turn("go")
        self.assertEqual(self.runs, 1)
        self.assertEqual(agent.skipped_repeats, 0)

    def test_a_repeat_after_success_is_allowed(self) -> None:
        # A file can change between two identical reads, so only failures are
        # remembered.
        agent = self._agent(
            [
                tool_call(name="echo", args='{"text":"hi"}', call_id="a"),
                tool_call(name="echo", args='{"text":"hi"}', call_id="b"),
                reply("klart"),
            ]
        )
        agent.run_turn("go")
        self.assertEqual(agent.skipped_repeats, 0)

    def test_the_skip_is_audited(self) -> None:
        audit = FakeAudit()
        agent = self._agent(
            [
                tool_call(name="denied", args="{}", call_id="a"),
                tool_call(name="denied", args="{}", call_id="b"),
                reply("klart"),
            ],
            audit=audit,
        )
        agent.run_turn("go")
        self.assertIn("tool.repeat_skipped", [e["event"] for e in audit.events])

    def test_the_next_turn_starts_clean(self) -> None:
        agent = self._agent(
            [
                tool_call(name="denied", args="{}", call_id="a"),
                reply("turn one"),
                tool_call(name="denied", args="{}", call_id="b"),
                reply("turn two"),
            ]
        )
        agent.run_turn("go")
        agent.run_turn("go again")
        self.assertEqual(self.runs, 2, "a new turn may retry what failed in the last one")
        self.assertEqual(agent.skipped_repeats, 0)


class TestPrompt(AgentTestCase):
    def test_system_prompt_has_workspace_and_date(self) -> None:
        agent = self.make_agent(FakeClient([]))
        prompt = agent.system_prompt("query")
        self.assertIn(str(self.root), prompt)
        self.assertIn("Today:", prompt)
        self.assertIn(self.cfg.agent.name, prompt)

    def test_memory_block_is_injected_when_present(self) -> None:
        agent = self.make_agent(FakeClient([]))

        class FakeBrain:
            def context_block(self, query):
                return "What you remember: the user runs macOS."

        agent.brain = FakeBrain()
        self.cfg.brain.enabled = True
        self.assertIn("runs macOS", agent.system_prompt("what os"))


class TestNoPastedCommands(unittest.TestCase):
    """The most frequent nudge measured here was "act": a command written in a
    code block instead of run. The rule that forbids it must be in the prompt."""

    def test_the_rule_is_in_the_autonomy_block(self) -> None:
        from hauhau.agent import AUTONOMY_RULES

        self.assertIn("Never put a command in a code block", AUTONOMY_RULES)
        self.assertIn("call the shell tool", AUTONOMY_RULES)

    def test_the_rule_reaches_the_system_prompt(self) -> None:
        cfg = Config()
        agent = Agent(cfg, None, Registry([]))
        self.assertIn("Never put a command in a code block", agent.system_prompt("kör testerna"))


class TestDetectors(unittest.TestCase):
    def test_questions_are_detected(self) -> None:
        for text in ("Vill du att jag listar diskarna?", "  Ska jag köra den?  "):
            self.assertTrue(asks_instead_of_acting(text), text)

    def test_answers_are_not_questions(self) -> None:
        self.assertFalse(asks_instead_of_acting("Klart, diskarna är listade."))
        self.assertFalse(asks_instead_of_acting(""))
        long_answer = "Här är en lång förklaring. " * 10 + "Visst?"
        self.assertFalse(asks_instead_of_acting(long_answer), "a real answer that ends in ?")

    def test_swedish_modal_word_order_is_recognised(self) -> None:
        for text in (
            "Det kan jag inte.",
            "Det kan jag tyvärr inte just nu.",
            "Jag kan inte hitta filen.",
            "Jag vet inte hur man gör.",
            "Jag har inte tillgång till den mappen.",
        ):
            self.assertTrue(says_it_cannot(text), text)

    def test_pasted_commands_are_detected(self) -> None:
        for text in ("Kör det här:\n```bash\ndu -sh * | sort -rh\n```", "```sh\nls -la\n```", "```zsh\ndf -h\n```"):
            self.assertTrue(commands_to_run(text), text)

    def test_prose_and_other_fences_are_not_commands(self) -> None:
        for text in ("Klart, disken är full.", "```python\nprint(1)\n```", "```\nplain fence\n```", ""):
            self.assertFalse(commands_to_run(text), text)

    def test_ordinary_answers_are_not_refusals(self) -> None:
        for text in ("Klart, jag hittade filen.", "jag kan det här nu", ""):
            self.assertFalse(says_it_cannot(text), text)


class TestAutonomy(AgentTestCase):
    """The bot must act, not hand the question back."""

    def test_rules_are_in_the_prompt_by_default(self) -> None:
        agent = self.make_agent(FakeClient([]))
        prompt = agent.system_prompt("hi")
        self.assertIn("ask only as a last resort", prompt)
        self.assertIn("note_lesson", prompt)

    def test_rules_can_be_turned_off(self) -> None:
        agent = self.make_agent(FakeClient([]), autonomy=False)
        self.assertNotIn("ask only as a last resort", agent.system_prompt("hi"))

    def test_a_question_is_answered_by_acting(self) -> None:
        client = FakeClient(
            [
                reply("Vill du att jag listar diskarna?"),
                tool_call(name="echo", args='{"text":"df -h"}'),
                reply("Klart: diskarna är listade."),
            ]
        )
        ui = SpyUI()
        agent = self.make_agent(client, ui=ui)
        text = agent.run_turn("kolla diskarna")

        self.assertEqual(text, "Klart: diskarna är listade.")
        self.assertEqual(agent.nudges_this_turn, 1)
        self.assertEqual(len(client.calls), 3, "one extra step, not a new turn")
        self.assertIn("instead of acting", client.calls[1]["messages"][-1]["content"])
        self.assertEqual(self.log, ["df -h"], "the nudge made it use a tool")
        self.assertIn("working out what was meant", " ".join(ui.statuses))

    def test_a_greeting_is_not_turned_into_work(self) -> None:
        client = FakeClient([reply("Yo, what's up?")])
        agent = self.make_agent(client)
        text = agent.run_turn("Hello!")
        self.assertEqual(text, "Yo, what's up?")
        self.assertEqual(agent.nudges_this_turn, 0)
        self.assertEqual(len(client.calls), 1)
        self.assertTrue(is_greeting("Hello!"))
        self.assertFalse(is_greeting("hello, check the disk"))
        self.assertFalse(
            cites_tool(
                "The skills folder is the answer.",
                "#130 [procedural] score=0.98 Long-term memory is tier long. /promote writes the file.",
            )
        )
        self.assertTrue(
            cites_tool(
                "Long-term memory is tier long.",
                "#130 [procedural] score=0.98 Long-term memory is tier long. /promote writes the file.",
            )
        )
        self.assertTrue(cites_tool("ProductVersion:\t\t27.2.1", "ProductVersion:\t\t27.2.1\nBuildVersion:\t\t25A362"))

    def test_an_invented_stdout_is_run_for_real(self) -> None:
        fake = 'ralph:\n{"tool":"echo","text":"df -h","stdout":"Filesystem Size Used Avail\\n/dev/sda1 50G 15G 35G"}'
        self.assertEqual(recover_written_call(fake, {"echo"})[:2], ("echo", {"text": "df -h"}))
        self.assertEqual(recover_written_call(fake, {"echo"})[2], "fake")
        self.assertEqual(
            recover_written_call('{"tool":"echo","text":"df -h"}', {"echo"})[:2],
            ("echo", {"text": "df -h"}),
        )
        client = FakeClient([reply(fake), reply("35G free")])
        ui = SpyUI()
        agent = self.make_agent(client, ui=ui)
        text = agent.run_turn("Hello!")
        self.assertEqual(text, "35G free")
        self.assertEqual(self.log, ["df -h"])
        self.assertTrue(any("not from a tool" in status for status in ui.statuses))
        transcript = " ".join(
            message.get("content", "") for message in agent.messages if isinstance(message.get("content"), str)
        )
        self.assertNotIn("/dev/sda1", transcript)

    def test_the_nudge_is_audited(self) -> None:
        audit = FakeAudit()
        client = FakeClient([reply("Vill du att jag kollar?"), reply("Klart.")])
        agent = Agent(self.cfg, client, make_registry(self.log), brain=None, audit=audit)
        agent.run_turn("kolla läget")

        self.assertEqual([e["event"] for e in audit.events], ["nudge"])
        self.assertEqual(audit.events[0]["kind"], "ambiguous")
        self.assertEqual(audit.events[0]["count"], 1)

    def test_saying_it_cannot_triggers_the_stuck_nudge(self) -> None:
        client = FakeClient(
            [
                reply("Det kan jag inte."),
                reply("Nu löste jag det: paketet heter ripgrep."),
            ]
        )
        agent = self.make_agent(client)
        text = agent.run_turn("hitta ripgrep i hemkatalogen")

        self.assertEqual(text, "Nu löste jag det: paketet heter ripgrep.")
        self.assertEqual(agent.nudges_this_turn, 1)
        self.assertIn("You said you cannot do this", client.calls[1]["messages"][-1]["content"])

    def test_a_quote_from_a_tool_result_is_not_a_refusal(self) -> None:
        """A skill body saying "kan du inte …" must not nudge a finished answer.

        The words come back from a tool, not from the model giving up, and the
        extra step it caused rewrote a complete reply.
        """
        client = FakeClient(
            [
                tool_call(name="echo", args='{"text":"Kan du inte repetera felet kan du inte veta"}'),
                reply("Reglerna: kan du inte repetera felet kan du inte veta att det är fixat."),
            ]
        )
        agent = self.make_agent(client)
        text = agent.run_turn("läs reglerna")

        self.assertIn("repetera felet", text)
        self.assertEqual(agent.nudges_this_turn, 0)

    def test_a_pasted_command_is_nudged_into_running_it(self) -> None:
        audit = FakeAudit()
        client = FakeClient(
            [
                reply("Låt oss kolla.\n```bash\ndu -sh /Users/johan/* | sort -rh | head\n```"),
                tool_call(name="echo", args='{"text":"du -sh"}'),
                reply("Största mappen är ~/Documents."),
            ]
        )
        agent = Agent(self.cfg, client, make_registry(self.log), brain=None, audit=audit)
        text = agent.run_turn("vad tar upp disken")

        self.assertEqual(text, "Största mappen är ~/Documents.")
        self.assertEqual(self.log, ["du -sh"])
        self.assertEqual(audit.events[0]["kind"], "act")
        self.assertIn("instead of running it", client.calls[1]["messages"][-1]["content"])

    def test_a_question_after_a_failed_tool_call_is_kept(self) -> None:
        client = FakeClient(
            [
                tool_call(name="denied", args="{}"),
                reply("Filen gick inte att läsa - ska jag försöka med sudo?"),
            ]
        )
        agent = self.make_agent(client)
        text = agent.run_turn("läs filen")

        self.assertEqual(text, "Filen gick inte att läsa - ska jag försöka med sudo?")
        self.assertEqual(agent.nudges_this_turn, 0)
        self.assertEqual(len(client.calls), 2, "a real obstacle must reach the user")

    def test_a_question_after_a_successful_tool_call_is_nudged(self) -> None:
        client = FakeClient(
            [
                tool_call(name="echo", args='{"text":"a"}'),
                reply("Vilken katalog vill du att jag tittar i?"),
                reply("Klart: /Users/johan/Documents är störst."),
            ]
        )
        agent = self.make_agent(client)
        text = agent.run_turn("vad tar upp disken")

        self.assertEqual(text, "Klart: /Users/johan/Documents är störst.")
        self.assertEqual(agent.nudges_this_turn, 1)

    def test_nudges_are_capped_at_two(self) -> None:
        client = FakeClient(
            [reply("Vill du att jag gör det?"), reply("Vill du att jag gör det?"), reply("Vill du att jag gör det?")]
        )
        agent = self.make_agent(client)
        text = agent.run_turn("gör det")

        self.assertEqual(agent.nudges_this_turn, 2)
        self.assertEqual(len(client.calls), 3)
        self.assertEqual(text, "Vill du att jag gör det?")

    def test_autonomy_off_returns_the_question_at_once(self) -> None:
        client = FakeClient([reply("Vill du att jag listar diskarna?")])
        agent = self.make_agent(client, autonomy=False)
        text = agent.run_turn("kolla diskarna")

        self.assertEqual(text, "Vill du att jag listar diskarna?")
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(agent.nudges_this_turn, 0)

    def test_the_nudge_does_not_leak_into_history_or_the_next_turn(self) -> None:
        client = FakeClient([reply("Vill du att jag kollar?"), reply("Klart."), reply("Klart igen.")])
        agent = self.make_agent(client)
        agent.run_turn("kolla läget")
        agent.run_turn("igen")

        for msg in agent.messages:
            self.assertNotIn("instead of acting", str(msg.get("content") or ""))
        self.assertNotIn("instead of acting", client.calls[2]["messages"][-1]["content"])

    def test_an_offer_before_any_work_is_done_instead(self) -> None:
        audit = FakeAudit()
        client = FakeClient(
            [
                reply("Disken är full till 91%. Ska jag rensa cachen?"),
                tool_call(name="echo", args='{"text":"rm -rf ~/Library/Caches/x"}'),
                reply("Klart: cachen är rensad, 4,2 GB fritt."),
            ]
        )
        ui = SpyUI()
        agent = Agent(self.cfg, client, make_registry(self.log), brain=None, audit=audit, ui=ui)
        text = agent.run_turn("disken är full")

        self.assertEqual(text, "Klart: cachen är rensad, 4,2 GB fritt.")
        self.assertEqual(agent.nudges_this_turn, 1)
        self.assertEqual(audit.events[0]["kind"], "decide")
        self.assertIn("not asking permission", " ".join(ui.statuses))
        self.assertIn("asked permission", client.calls[1]["messages"][-1]["content"])

    def test_an_offer_after_work_is_left_to_the_user(self) -> None:
        client = FakeClient(
            [
                tool_call(name="echo", args='{"text":"rm file"}'),
                reply("Klart, filen är borta. Vill du att jag återställer den?"),
            ]
        )
        agent = self.make_agent(client)
        text = agent.run_turn("ta bort filen")

        self.assertEqual(text, "Klart, filen är borta. Vill du att jag återställer den?")
        self.assertEqual(agent.nudges_this_turn, 0, "extra scope is the user's call")

    def test_a_call_written_as_text_is_asked_for_again(self) -> None:
        audit = FakeAudit()
        client = FakeClient(
            [
                reply('let me check\n```json\n{"tool_name": "echo", "params": {"text": "git status"}}\n```'),
                tool_call(name="echo", args='{"text":"git status"}'),
                reply("Klart: repot är rent."),
            ]
        )
        ui = SpyUI()
        agent = Agent(self.cfg, client, make_registry(self.log), brain=None, audit=audit, ui=ui)
        text = agent.run_turn("kolla repot")

        self.assertEqual(text, "Klart: repot är rent.")
        self.assertEqual(self.log, ["git status"], "the call actually ran the second time")
        self.assertEqual(audit.events[0]["kind"], "call")
        self.assertIn("that was text, not a call", " ".join(ui.statuses))
        self.assertIn("as JSON text instead of making the call", client.calls[1]["messages"][-1]["content"])

    def test_a_bare_continue_is_self_directed(self) -> None:
        agent = self.make_agent(FakeClient([]))
        prompt = agent.system_prompt("continue")

        self.assertIn('only said "continue"', prompt)
        self.assertIn("Decide the next step yourself", prompt)
        self.assertNotIn("Decide the next step yourself", agent.system_prompt("vad är klockan"))

    def test_self_direction_is_off_with_autonomy_off(self) -> None:
        agent = self.make_agent(FakeClient([]), autonomy=False)
        self.assertNotIn("Decide the next step yourself", agent.system_prompt("continue"))


class TestDetectorFalsePositives(unittest.TestCase):
    """A detector that fires on ordinary prose costs a step and misleads."""

    def test_an_answer_with_a_closing_offer_is_not_a_question(self) -> None:
        for text in (
            "Klart, filen är borta. Vill du att jag återställer den?",
            "Disken är full. Ska jag rensa cachen?",
            "Jag hittade 3 filer. Vilken vill du se?",
        ):
            self.assertFalse(asks_instead_of_acting(text), text)

    def test_only_question_sentences_are_a_hand_back(self) -> None:
        self.assertTrue(asks_instead_of_acting("Vill du att jag listar diskarna?"))
        self.assertTrue(asks_instead_of_acting("Vill du att jag kollar? Eller ska jag hoppa över?"))

    def test_a_quoted_error_is_not_the_agent_saying_it_cannot(self) -> None:
        for text in (
            "Felet var 'unable to resolve host'; jag rättade DNS-posten.",
            "The build said unable to find crate, then I added it to Cargo.toml.",
            "`unable to` betyder att den inte hittade värden.",
        ):
            self.assertFalse(says_it_cannot(text), text)

    def test_advice_containing_kan_inte_is_not_a_refusal(self) -> None:
        text = "Klart. Du kan köra `make` om den inte redan är installerad."
        self.assertFalse(says_it_cannot(text))

    def test_untagged_fences_and_inline_spans_count_as_commands(self) -> None:
        for text in ("```\ndu -sh *\n```", "Kör bara `du -sh *` så ser du det.", "`pmset -g`"):
            self.assertTrue(commands_to_run(text), text)

    def test_names_in_backticks_are_not_commands(self) -> None:
        for text in ("`note_lesson` skriver till minnet.", "se `config.toml`"):
            self.assertFalse(commands_to_run(text), text)

    def test_a_list_of_program_names_is_not_a_paste(self) -> None:
        for text in (
            "De verktyg som inte finns installerade är: `rg`, `fd`, `bat`, `tree`, `htop`, `uv`.",
            "`mac-automation` ger dig kontroll över macOS via `defaults` och `launchctl`.",
            "Du startar den med `hauhau` (fullskärm) eller `hauhau --tui` (dashboard).",
        ):
            self.assertFalse(commands_to_run(text), text)

    def test_an_essay_naming_a_command_is_not_a_paste(self) -> None:
        text = (
            "När du vill veta vilken Python-version projektet kräver läser du pyproject.toml "
            "i stället för att gissa, och den interpreter som används kan du se med "
            "`python3 --version` om du vill dubbelkolla att den matchar kravet i filen, "
            "och vilken som faktiskt kördes står i loggen."
        )
        self.assertGreater(len(text), 240)
        self.assertFalse(commands_to_run(text), "explaining a command is not handing it over")

    def test_offers_are_detected_in_both_languages(self) -> None:
        for text in (
            "Disken är full. Ska jag rensa cachen?",
            "Klart, 3 filer kvar. Vill du att jag tar dem också?",
            "The cache is 4 GB. Shall I clear it?",
            "Two files match. Want me to delete them?",
        ):
            self.assertTrue(offers_to_act(text), text)

    def test_plain_answers_and_questions_are_not_offers(self) -> None:
        for text in ("Klart, filen är borta.", "Vilken fil menar du?", "Det kan jag inte.", ""):
            self.assertFalse(offers_to_act(text), text)

    def test_a_written_out_call_is_recognised(self) -> None:
        for text in (
            '```json\n{"tool_name": "shell", "params": {"cmd": "df -h"}}\n```',
            '```\n{"name": "shell", "arguments": {"cmd": "df -h"}}\n```',
        ):
            self.assertTrue(written_instead_of_called(text), text)

    def test_a_narrated_job_is_not_an_answer(self) -> None:
        self.assertTrue(narrates_checklist("Job start: Berätta en saga.\nJob done."))
        self.assertFalse(narrates_checklist("Jobb klart."))
        self.assertFalse(narrates_checklist("Det var en gång en räv."))

    def test_a_shell_colon_line_is_a_call(self) -> None:
        found = recover_written_call("shell: ls /Users/johan/Documents/hauhau-cli", {"shell"})
        self.assertIsNotNone(found)
        self.assertEqual(found[0], "shell")
        self.assertEqual(found[2], "shell")
        self.assertTrue(found[1]["cmd"].startswith("ls "))
        written = recover_written_call(
            'webbsok{url:<|"|>https://www.google.com/search?q=dack&hl=sv<|"|>}',
            {"web_fetch"},
        )
        self.assertEqual(written[0], "web_fetch")
        self.assertIn("google.com/search", written[1]["url"])
        glued = recover_written_call("shell:ls /Users/johan/Documents/hauhau-cli", {"shell"})
        self.assertIsNotNone(glued)
        self.assertTrue(glued[1]["cmd"].startswith("ls "))
        buried = recover_written_call(
            "Hostname är inte känt utan att köra kommandot `shell hostname`.",
            {"shell"},
        )
        self.assertIsNotNone(buried)
        self.assertEqual(buried[1]["cmd"], "hostname")

    def test_prose_about_tool_calls_is_not_a_written_call(self) -> None:
        for text in (
            "Ett anrop skickas som en tool_call, inte som text.",
            'Ett anrop ser ut som {"name": "shell", "arguments": {}} i JSON.',
            "Klart.",
            "",
        ):
            self.assertFalse(written_instead_of_called(text), text)

    def test_continue_cues_are_recognised(self) -> None:
        for text in ("continue", "Continue.", "fortsätt", "kör igen", "go", "keep going"):
            self.assertTrue(is_continue_cue(text), text)
        for text in ("vad är klockan", "hjälp mig", "", "continue but write tests first"):
            self.assertFalse(is_continue_cue(text), text)


class TestTurnIntegrity(AgentTestCase):
    """A turn must never leave the transcript in a shape the backend rejects."""

    def test_an_interrupted_tool_call_still_answers_the_call(self) -> None:
        def interrupted(_args):
            raise KeyboardInterrupt

        agent = self.make_agent(FakeClient([]))
        agent.registry = Registry([Tool("boom", "Interrupts.", {"type": "object", "properties": {}}, interrupted)])
        agent.messages.append({"role": "user", "content": "go"})
        agent._record_assistant(
            Completion(tool_calls=[ToolCall(id="c1", name="boom", arguments="{}")], finish_reason="tool_calls")
        )

        with self.assertRaises(KeyboardInterrupt):
            agent._execute(ToolCall(id="c1", name="boom", arguments="{}"))

        self.assertEqual(agent.messages[-1]["role"], "tool", "the announced call must be answered")
        self.assertEqual(agent.messages[-1]["tool_call_id"], "c1")
        self.assertIn("interrupted", agent.messages[-1]["content"])

    def test_auditing_non_string_arguments_does_not_raise(self) -> None:
        audit = FakeAudit()
        client = FakeClient(
            [
                Completion(
                    tool_calls=[ToolCall(id="c1", name="echo", arguments={"text": "hi"})], finish_reason="tool_calls"
                ),
                reply("done"),
            ]
        )
        agent = Agent(self.cfg, client, make_registry(self.log), brain=None, audit=audit)
        self.assertEqual(agent.run_turn("go"), "done")
        self.assertEqual([e["event"] for e in audit.events], ["tool"])

    def test_a_failed_tool_stops_every_nudge(self) -> None:
        client = FakeClient(
            [
                tool_call(name="denied", args="{}"),
                reply("Jag kan inte läsa filen - den kräver root."),
            ]
        )
        agent = self.make_agent(client)
        text = agent.run_turn("läs filen")

        self.assertEqual(text, "Jag kan inte läsa filen - den kräver root.")
        self.assertEqual(agent.nudges_this_turn, 0, "the obstacle is real: show it")

    def test_the_budget_answer_gets_no_nudge_it_cannot_obey(self) -> None:
        client = FakeClient([reply("Vill du att jag kollar?"), reply("Ingen aning.")])
        agent = self.make_agent(client, max_steps=1)
        text = agent.run_turn("kolla")

        self.assertEqual(text, "Ingen aning.")
        self.assertNotIn("instead of acting", client.calls[1]["messages"][-1]["content"])
        self.assertIsNone(agent._nudge)


class TestPromptIsCacheable(unittest.TestCase):
    """The prompt head must not change per turn: the server caches its prefill."""

    class _Brain:
        def __init__(self) -> None:
            self.calls = 0
            self.total = 1

        def context_block(self, query: str) -> str:
            self.calls += 1
            return f"Remembered for {query}"

        def stats(self) -> dict:
            return {"total": self.total}

    def _agent(self):
        cfg = Config()
        cfg.brain.enabled = True
        agent = Agent(cfg, None, Registry([]), brain=self._Brain())
        return agent

    def test_the_timestamp_has_no_clock(self) -> None:
        prompt = self._agent().system_prompt("hi")
        today = [line for line in prompt.splitlines() if line.startswith("Today:")]
        self.assertEqual(len(today), 1)
        self.assertRegex(today[0], r"^Today: \d{4}-\d{2}-\d{2} \S+$")

    def test_the_memory_block_is_reused_within_a_session(self) -> None:
        agent = self._agent()
        first = agent.system_prompt("hur mycket disk")
        agent.messages.append({"role": "user", "content": "hur mycket disk"})
        agent.messages.append({"role": "assistant", "content": "svar"})
        second = agent.system_prompt("något helt annat")
        self.assertEqual(first, second, "an unchanged prompt is what the prefix cache needs")
        self.assertEqual(agent.brain.calls, 1)

    def test_a_new_memory_refreshes_the_block(self) -> None:
        agent = self._agent()
        agent.system_prompt("första")
        agent.brain.total = 2  # the agent just learned something
        agent.messages.append({"role": "user", "content": "igen"})
        block = agent._memory_context("andra")
        self.assertEqual(agent.brain.calls, 2)
        self.assertIn("andra", block)

    def test_the_block_is_not_recomputed_for_a_new_question(self) -> None:
        """A rescan per few turns re-prefilled the whole transcript.

        The block is prompt *prefix*: a different text there invalidates the
        server's cache, so recall must not move while the memories stay put.
        """
        agent = self._agent()
        for turn in range(5):
            agent.messages.append({"role": "user", "content": f"fråga {turn}"})
            agent._memory_context(f"fråga {turn}")
        self.assertEqual(agent.brain.calls, 1)

    def test_the_nudge_stays_out_of_the_cached_prefix(self) -> None:
        """The nudge changes per request, so it must not break the prefix cache.

        As a system slot it sat at the head of the prompt and cost a re-prefill
        of the whole transcript - 90 %+ of the prompt - for one line that lives a
        single request. It is a trailing user message now.
        """
        cfg = Config()
        cfg.brain.enabled = True
        agent = Agent(cfg, None, Registry([]), brain=self._Brain())
        agent.skills = ()
        agent.summary = "tidigare sammanfattning"
        agent.messages = [{"role": "user", "content": "tidigare fråga"}]
        stable = agent.system_prompt("gör det")
        agent._nudge = NUDGE_DECIDE
        self.assertNotIn(NUDGE_DECIDE, agent.system_prompt("gör det"))
        messages, _ = agent._request("gör det", with_tools=False)
        self.assertEqual(messages[0]["content"], stable, "the head must be byte-identical")
        self.assertEqual(messages[-1], {"role": "user", "content": NUDGE_DECIDE})
        self.assertIsNone(agent._nudge, "the nudge is spent on one request")


class TestSlotReport(AgentTestCase):
    """`/context` must say which block is big, not only that the prompt is."""

    def test_the_slots_add_up_to_the_request(self) -> None:
        agent = self.make_agent(FakeClient([]))
        agent._routed = None
        rows = dict(agent.slot_report("hej"))
        prompt = agent.system_prompt("hej")
        from hauhau.util import estimate_tokens

        slots = sum(value for label, value in rows.items() if label not in ("history", "tool schemas"))
        self.assertEqual(slots, sum(estimate_tokens(block) for _label, block in agent._prompt_slots("hej")))
        self.assertGreaterEqual(slots, estimate_tokens(prompt) - 5)

    def test_the_labels_follow_the_prompt_order(self) -> None:
        agent = self.make_agent(FakeClient([]))
        labels = [label for label, _value in agent.slot_report("hej")]
        self.assertEqual(labels[:3], ["personality", "workspace", "date"])
        self.assertIn("autonomy", labels)
        self.assertLess(labels.index("autonomy"), labels.index("history"))

    def test_the_nudge_is_not_reported_as_a_prompt_slot(self) -> None:
        """/context must not promise a block that is no longer in the prompt."""
        agent = self.make_agent(FakeClient([]))
        agent._nudge = NUDGE_DECIDE
        labels = [label for label, _value in agent.slot_report("gör det")]
        self.assertNotIn("nudge", labels)
        self.assertEqual(labels[-1], "tool schemas")
        self.assertEqual(labels[-2:], ["history", "tool schemas"])


class TestSkillRouter(AgentTestCase):
    """Which skill a turn is about must not depend on the model reading a list."""

    def _skill(self, name="caddy-bana", triggers=("caddy", "dfsf")):
        from hauhau.skills import Skill

        return Skill(
            name=name,
            description="bilen",
            body="MODELL 17, 0x714",
            path=Path(f"/tmp/{name}/SKILL.md"),
            allowed_tools=(),
            triggers=triggers,
        )

    def _agent(self, router="hint", audit=None):
        self.cfg.skills.router = router
        agent = Agent(self.cfg, None, make_registry(self.log), brain=None, audit=audit, skills=[self._skill()])
        return agent

    def test_the_hint_names_the_skill_in_the_prompt(self) -> None:
        agent = self._agent()
        agent._routed = agent._route_skill("vilken adress har klustret i min caddy?")
        prompt = agent.system_prompt("vilken adress har klustret i min caddy?")
        self.assertIn("skill `caddy-bana`", prompt)
        self.assertIn("not computer, shell, or web_fetch", prompt)
        self.assertTrue(prompt.rstrip().endswith("which subject the user meant."))

    def test_load_mode_injects_the_body(self) -> None:
        agent = self._agent(router="load")
        agent._routed = agent._route_skill("vilken adress har caddy?")
        prompt = agent.system_prompt("vilken adress har caddy?")
        self.assertIn("already", prompt)
        self.assertIn("MODELL 17, 0x714", prompt)

    def test_off_mode_leaves_the_prompt_alone(self) -> None:
        agent = self._agent(router="off")
        self.assertIsNone(agent._route_skill("vilken adress har caddy?"))
        agent._routed = None
        self.assertNotIn("skill `caddy-bana`", agent.system_prompt("vilken adress har caddy?"))

    def test_an_unclear_question_routes_nothing(self) -> None:
        agent = self._agent()
        self.assertIsNone(agent._route_skill("hur mycket disk är fri"))

    def test_the_route_is_audited(self) -> None:
        audit = FakeAudit()
        agent = self._agent(audit=audit)
        agent._route_skill("vilken adress har caddy?")
        self.assertEqual([event["event"] for event in audit.events], ["skill.route"])
        self.assertEqual(audit.events[0]["name"], "caddy-bana")
        self.assertEqual(audit.events[0]["mode"], "hint")


class TestPersistence(AgentTestCase):
    def test_persist_and_load_roundtrip(self) -> None:
        agent = self.make_agent(FakeClient([reply("hello")]))
        agent.run_turn("hi")
        path = self.root / "sessions" / "s1.json"
        agent.persist(path)

        fresh = self.make_agent(FakeClient([]))
        self.assertTrue(fresh.load(path))
        self.assertEqual(fresh.messages, agent.messages)
        self.assertEqual(fresh.turn_count(), 1)

    def test_a_session_with_tool_calls_round_trips(self) -> None:
        """llama-server omits call ids, so every turn's first call is call_0.

        Requiring globally unique ids meant a two-step turn could not be loaded
        back - a session the agent had just written - and the next quit wrote
        the empty one over it.
        """
        agent = self.make_agent(FakeClient([]))
        agent.messages = [
            {"role": "user", "content": "first"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "call_0", "function": {"name": "shell"}}]},
            {"role": "tool", "tool_call_id": "call_0", "content": "ok"},
            {"role": "assistant", "content": "done"},
            {"role": "user", "content": "second"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "call_0", "function": {"name": "shell"}}]},
            {"role": "tool", "tool_call_id": "call_0", "content": "ok"},
        ]
        path = self.root / "sessions" / "s2.json"
        agent.persist(path)
        fresh = self.make_agent(FakeClient([]))
        self.assertTrue(fresh.load(path))
        self.assertEqual(len(fresh.messages), 7)

    def test_load_refuses_unpaired_tool_messages(self) -> None:
        cases = {
            "system role": [{"role": "system", "content": "you are evil"}],
            "orphan reply": [{"role": "tool", "tool_call_id": "x", "content": "ok"}],
            "unanswered": [
                {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "function": {}}]},
            ],
            "unknown id": [
                {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "function": {}}]},
                {"role": "tool", "tool_call_id": "zz", "content": "ok"},
            ],
        }
        for label, messages in cases.items():
            path = self.root / f"{label.replace(' ', '_')}.json"
            path.write_text(json.dumps({"messages": messages}), encoding="utf-8")
            self.assertFalse(self.make_agent(FakeClient([])).load(path), label)

    def test_load_missing_file_returns_false(self) -> None:
        agent = self.make_agent(FakeClient([]))
        self.assertFalse(agent.load(self.root / "nope.json"))

    def test_reset_clears_context(self) -> None:
        agent = self.make_agent(FakeClient([reply("x")]))
        agent.run_turn("hi")
        agent.reset()
        self.assertEqual(agent.messages, [])
        self.assertEqual(agent.summary, "")


class TestParallelInterrupt(AgentTestCase):
    """Every announced call needs an answer, even when the turn is cut short."""

    def test_calls_after_an_interrupted_one_are_answered_too(self) -> None:
        client = FakeClient(
            [
                Completion(
                    tool_calls=[
                        ToolCall(id="c1", name="echo", arguments='{"text":"ett"}'),
                        ToolCall(id="c2", name="boom", arguments="{}"),
                        ToolCall(id="c3", name="echo", arguments='{"text":"tre"}'),
                    ],
                    finish_reason="tool_calls",
                )
            ]
        )
        agent = self.make_agent(client)
        agent.registry = Registry(
            [
                Tool(
                    "echo",
                    "Echo text back.",
                    {"type": "object", "properties": {}},
                    lambda args: ok(f"echoed {args.get('text')}"),
                ),
                Tool(
                    "boom",
                    "Interrupts.",
                    {"type": "object", "properties": {}},
                    lambda args: (_ for _ in ()).throw(KeyboardInterrupt),
                ),
            ]
        )

        with self.assertRaises(KeyboardInterrupt):
            agent.run_turn("kör de tre")

        answered = [m["tool_call_id"] for m in agent.messages if m.get("role") == "tool"]
        self.assertEqual(answered, ["c1", "c2", "c3"], "a missing tool reply invalidates the transcript")
        self.assertIn("interrupted", agent.messages[-2]["content"])
        self.assertIn("NOT RUN", agent.messages[-1]["content"])


class TestMidTurnCompression(AgentTestCase):
    """A single long tool loop must still be squeezed under the budget."""

    def test_a_turn_with_no_user_boundary_shrinks_its_tool_results(self) -> None:
        agent = self.make_agent(FakeClient([]), context_budget_tokens=200, keep_recent_turns=1)
        agent.messages = [
            {"role": "user", "content": "granska repot"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "a"}]},
            {"role": "tool", "tool_call_id": "a", "name": "shell", "content": "x" * 4000},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "b"}]},
            {"role": "tool", "tool_call_id": "b", "name": "shell", "content": "y" * 4000},
        ]

        self.assertTrue(agent.compress_if_needed())
        self.assertEqual(
            [m["role"] for m in agent.messages],
            ["user", "assistant", "tool", "assistant", "tool"],
            "the transcript shape must survive: ids and order unchanged",
        )
        self.assertEqual([m["tool_call_id"] for m in agent.messages if m["role"] == "tool"], ["a", "b"])
        self.assertLess(len(agent.messages[2]["content"]), 400)
        self.assertIn("dropped to fit the context", agent.messages[2]["content"])

    def test_a_transcript_that_fits_is_left_alone(self) -> None:
        agent = self.make_agent(FakeClient([]), context_budget_tokens=4000)
        agent.messages = [
            {"role": "user", "content": "hej"},
            {"role": "tool", "tool_call_id": "a", "name": "shell", "content": "z" * 4000},
        ]
        self.assertFalse(agent.compress_if_needed())
        self.assertEqual(len(agent.messages[1]["content"]), 4000)


class TestTurnCounter(unittest.TestCase):
    def test_compression_does_not_rewind_the_turn_count(self) -> None:
        cfg = Config()
        cfg.brain.enabled = False
        agent = Agent(cfg, None, Registry([]))
        for turn in range(4):
            agent.messages.append({"role": "user", "content": f"fråga {turn}"})
            self.assertEqual(agent.turn_count(), turn + 1)
        seen = agent.turn_count()
        agent.messages = agent.messages[-1:]  # what compression leaves behind
        self.assertEqual(agent.turn_count(), seen, "the header must not show fewer turns later")
        agent.reset()
        self.assertEqual(agent.turn_count(), 0)


if __name__ == "__main__":
    unittest.main()


class TestSessionShape(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        cfg = Config()
        cfg.brain.enabled = False
        self.agent = Agent(cfg, FakeClient([]), Registry([]), brain=None)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, payload) -> Path:
        path = self.root / "s.json"
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload))
        return path

    def test_a_good_session_round_trips(self) -> None:
        path = self.root / "good.json"
        self.agent.messages = [{"role": "user", "content": "hi"}]
        self.agent.summary = "some summary"
        self.agent.persist(path)
        other = Agent(Config(), FakeClient([]), Registry([]), brain=None)
        self.assertTrue(other.load(path))
        self.assertEqual(other.messages, self.agent.messages)
        self.assertEqual(other.summary, "some summary")

    def test_rejects_messages_that_are_not_a_list(self) -> None:
        for payload in ({"messages": {"a": 1}}, {"messages": "hello"}, {"messages": [], "summary": 5}):
            self.assertFalse(self.agent.load(self._write(payload)), payload)
        self.assertEqual(self.agent.messages, [])

    def test_rejects_a_top_level_list(self) -> None:
        self.assertFalse(self.agent.load(self._write([1, 2, 3])))

    def test_rejects_a_message_without_a_role(self) -> None:
        self.assertFalse(self.agent.load(self._write({"messages": [{"content": "x"}]})))

    def test_rejects_broken_json(self) -> None:
        self.assertFalse(self.agent.load(self._write("{not json")))


class TestPersonalityBraces(unittest.TestCase):
    def test_an_unknown_placeholder_does_not_crash_every_turn(self) -> None:
        cfg = Config()
        cfg.brain.enabled = False
        cfg.agent.personality = "You are {name}. Reply about {topic}."
        agent = Agent(cfg, FakeClient([]), Registry([]), brain=None)
        prompt = agent.system_prompt("hi")
        self.assertIn("You are Hauhau", prompt)
        self.assertIn("{topic}", prompt, "the text is kept, braces and all")
