from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from io import StringIO
from pathlib import Path
from unittest import mock

from rich.console import Console

from hauhau.agent import Agent
from hauhau.audit import Audit
from hauhau.brain import Brain
from hauhau.brain.learn import Learner
from hauhau.cli import Repl, RichUI, Runtime, apply_active_prompt
from hauhau.config import Config
from hauhau.evolve import PromptStore, SuiteResult
from hauhau.llm import Completion, LLMError
from hauhau.tools import build_registry
from hauhau.tools.base import ToolResult
from hauhau.util import snapshot_file


class FakeClient:
    def __init__(self, replies: list[str] | None = None) -> None:
        self.replies = list(replies or [])

    def chat(self, messages, tools=None, **kwargs) -> Completion:
        return Completion(content=self.replies.pop(0) if self.replies else "[]", finish_reason="stop")


class FakeManager:
    def status(self) -> dict:
        return {
            "url": "http://127.0.0.1:8080",
            "managed": True,
            "running": True,
            "gguf": "model.gguf",
            "n_ctx": 8192,
            "n_threads": 4,
            "n_gpu_layers": 99,
            "log": "/tmp/server.log",
        }

    def stop(self) -> None:
        pass

    def restart(self):
        return self


class ReplTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg = Config()
        self.cfg.logging.data_dir = str(self.root / "data")
        self.cfg.tools.workspace = str(self.root)
        self.out = StringIO()
        self.console = Console(file=self.out, width=120, force_terminal=False)
        self.ui = RichUI(self.console)
        self.audit = Audit(self.cfg.audit_path, "test")
        self.brain = Brain(self.cfg)
        self.client = FakeClient()
        registry = build_registry(self.cfg, self.audit, self.brain)
        self.agent = Agent(self.cfg, self.client, registry, self.brain, self.audit, self.ui)
        self.session_path = self.cfg.sessions_dir / "s.json"
        self.repl = Repl(
            self.cfg,
            self.client,
            FakeManager(),
            self.brain,
            Learner(self.cfg, self.client, self.brain),
            self.agent,
            self.audit,
            self.ui,
            self.session_path,
        )

    def tearDown(self) -> None:
        self.audit.close()
        self.brain.close()
        self._tmp.cleanup()

    def text(self) -> str:
        return self.out.getvalue()


class TestCommands(ReplTestCase):
    def test_help_lists_commands(self) -> None:
        self.repl.handle("/help")
        self.assertIn("/mem", self.text())
        self.assertIn("/learn", self.text())
        self.assertIn("/version", self.text())

    def test_version_prints_package_version(self) -> None:
        from hauhau import __version__

        self.repl.handle("/version")
        self.assertIn(f"hauhau {__version__}", self.text())

    def test_unknown_command_says_so(self) -> None:
        self.repl.handle("/nonsense")
        self.assertIn("unknown command", self.text())

    def test_tools_lists_registry(self) -> None:
        self.repl.handle("/tools")
        output = self.text()
        self.assertIn("shell", output)
        self.assertIn("rag_query", output)
        self.assertIn("edit_file", output)

    def test_remember_then_search(self) -> None:
        self.repl.handle("/remember the user's editor is helix")
        self.assertIn("stored", self.text())
        self.repl.handle("/mem helix editor")
        self.assertIn("helix", self.text())

    def test_mem_without_argument_shows_stats(self) -> None:
        self.repl.handle("/mem")
        self.assertIn("total", self.text())

    def test_forget_removes_memory(self) -> None:
        self.repl.handle("/remember a throwaway fact to delete")
        self.repl.handle("/forget 1")
        self.assertIn("forgotten", self.text())

    def test_forget_rejects_bad_id(self) -> None:
        self.repl.handle("/forget notanumber")
        self.assertIn("usage", self.text())

    def test_forget_reports_when_memory_is_off(self) -> None:
        self.repl.brain = None
        self.repl.handle("/forget 1")
        self.assertIn("memory is disabled", self.text())

    def test_context_reports_turns(self) -> None:
        self.agent.messages = [{"role": "user", "content": "hi"}]
        self.repl.handle("/context")
        self.assertIn("turns", self.text())

    def test_save_writes_session_file(self) -> None:
        self.agent.messages = [{"role": "user", "content": "persist me"}]
        self.repl.handle("/save")
        self.assertTrue(self.session_path.exists())
        self.assertIn("persist me", self.session_path.read_text())

    def test_clear_resets_context(self) -> None:
        self.agent.messages = [{"role": "user", "content": "hi"}]
        self.repl.handle("/clear")
        self.assertEqual(self.agent.messages, [])
        self.assertIn("cleared", self.text())

    def test_model_shows_backend_table(self) -> None:
        self.repl.handle("/model")
        self.assertIn("model.gguf", self.text())
        self.assertIn("8192", self.text())

    def test_config_shows_policy(self) -> None:
        self.repl.handle("/config")
        output = self.text()
        self.assertIn("shell confirm", output)
        self.assertIn("False", output)

    def test_audit_tails_log(self) -> None:
        self.audit.log("shell", cmd="echo hi")
        self.repl.handle("/audit 5")
        self.assertIn("echo hi", self.text())

    def test_compact_merges_duplicates(self) -> None:
        import time as _time

        now = _time.time()
        for text in (
            "The model files are in /Users/johan/modeller/gguf.",
            "The model files are in /Users/johan/modeller/gguf right now.",
        ):
            self.brain.store.db.execute(
                "INSERT INTO memories (kind, text, tags, norm_hash, importance, uses, created_at, last_used_at)"
                " VALUES ('semantic', ?, '', ?, 0.5, 0, ?, ?)",
                (text, text, now, now),
            )
        self.brain.store.db.commit()
        self.repl.handle("/compact")
        self.assertIn("merged 1 duplicate", self.text())
        self.assertEqual(self.brain.stats()["total"], 1)

    def test_prune_removes_stale_memories(self) -> None:
        import time as _time

        old_ts = _time.time() - 86400 * 400
        self.brain.store.db.execute(
            "INSERT INTO memories (kind, text, tags, norm_hash, importance, uses, created_at, last_used_at)"
            " VALUES ('episodic', 'a throwaway note', '', 'h', 0.1, 0, ?, ?)",
            (old_ts, old_ts),
        )
        self.brain.store.db.commit()
        self.repl.handle("/prune")
        self.assertIn("pruned 1 stale memories", self.text())
        self.assertEqual(self.brain.stats()["total"], 0)

    def test_prune_keeps_used_memories(self) -> None:
        row_id, _ = self.brain.remember("semantic", "Deploy uses make release.", importance=0.9)
        self.brain.store.db.execute("UPDATE memories SET uses = 3 WHERE id = ?", (row_id,))
        self.brain.store.db.commit()
        self.repl.handle("/prune")
        self.assertIn("pruned 0 stale memories", self.text())
        self.assertEqual(self.brain.stats()["total"], 1)

    def test_prune_rejects_a_bad_weight(self) -> None:
        self.repl.handle("/prune abc")
        self.assertIn("usage: /prune", self.text())

    def test_prune_reports_when_memory_is_off(self) -> None:
        self.repl.brain = None
        self.repl.handle("/prune")
        self.assertIn("memory is disabled", self.text())

    def test_quit_stops_loop(self) -> None:
        self.assertTrue(self.repl.running)
        self.repl.handle("/quit")
        self.assertFalse(self.repl.running)

    def test_learn_with_nothing_durable(self) -> None:
        self.agent.messages = [{"role": "user", "content": "hello there friend"}]
        self.repl.handle("/learn")
        self.assertIn("too thin", self.text())
        self.assertEqual(self.brain.stats()["total"], 0)

    def test_learn_stores_extracted_memories(self) -> None:
        self.client.replies = [
            '[{"kind":"preference","text":"The user prefers helix as their editor.","importance":0.8}]'
        ]
        self.agent.messages = [
            {"role": "user", "content": "I always use helix as my editor and never vim, remember that"},
            {"role": "tool", "name": "shell", "content": "helix --version\nhelix 25.01"},
        ]
        self.repl.handle("/learn")
        self.assertIn("helix", self.text())
        self.assertEqual(self.brain.stats()["total"], 1)


class TestEvolveCommands(ReplTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.repl.prompts = PromptStore(self.cfg.data_dir / "evolve" / "prompts")

    def test_prompt_without_versions_explains_itself(self) -> None:
        self.repl.handle("/prompt")
        self.assertIn("no prompt versions yet", self.text())

    def test_prompt_lists_and_activates_a_version(self) -> None:
        version = self.repl.prompts.add(self.cfg.agent.personality, score=0.5)
        self.repl.handle("/prompt")
        self.assertIn("v1", self.text())
        self.repl.handle("/prompt v1")
        output = self.text()
        self.assertIn("activated prompt v1", output)
        self.assertEqual(self.cfg.agent.personality, self.repl.prompts.text(1))
        self.assertTrue((self.cfg.data_dir / "config.toml").is_file(), "activation persists the config")
        self.assertTrue(version)

    def test_prompt_rejects_a_missing_version(self) -> None:
        self.repl.prompts.add(self.cfg.agent.personality)
        self.repl.handle("/prompt v9")
        self.assertIn("no prompt version v9", self.text())

    def test_prompt_rejects_garbage_argument(self) -> None:
        self.repl.prompts.add(self.cfg.agent.personality)
        self.repl.handle("/prompt later")
        self.assertIn("usage", self.text())

    def test_eval_reports_score_and_failures(self) -> None:
        self.repl.handle("/eval")
        output = self.text()
        self.assertIn("Eval", output)
        self.assertIn("tasks", output)

    def test_eval_reports_a_dead_backend(self) -> None:
        class Dead:
            def chat(self, *_args, **_kwargs):
                raise LLMError("connection refused")

        self.repl.client = Dead()
        self.repl.handle("/eval")
        self.assertIn("eval failed", self.text())

    def test_evolve_adopts_a_better_prompt(self) -> None:
        candidate = "You are {name}. Act first. " + "z" * 260
        scores = [SuiteResult(passed=3, total=12), SuiteResult(passed=8, total=12)]
        with (
            mock.patch("hauhau.cli.run_suite", side_effect=scores),
            mock.patch.object(self.repl.client, "chat", return_value=Completion(content=candidate)),
        ):
            self.repl.handle("/evolve")
        output = self.text()
        self.assertIn("adopted v2", output)
        self.assertEqual(self.repl.prompts.active_number(), 2)
        self.assertEqual(self.cfg.agent.personality.strip(), candidate.strip())
        self.assertTrue((self.cfg.data_dir / "config.toml").is_file())

    def test_evolve_keeps_the_prompt_on_a_regression(self) -> None:
        scores = [SuiteResult(passed=8, total=12), SuiteResult(passed=5, total=12)]
        with (
            mock.patch("hauhau.cli.run_suite", side_effect=scores),
            mock.patch.object(self.repl.client, "chat", return_value=Completion(content="y" * 400)),
        ):
            self.repl.handle("/evolve")
        self.assertIn("kept the current prompt", self.text())
        self.assertEqual(self.repl.prompts.active_number(), 1, "only the seeded baseline exists")

    def test_tune_refuses_an_external_backend(self) -> None:
        self.cfg.model.manage_server = False
        self.repl.handle("/tune")
        self.assertIn("cannot restart it", self.text())

    def test_tune_rejects_a_bad_budget(self) -> None:
        self.repl.handle("/tune many")
        self.assertIn("usage: /tune", self.text())

    def test_tune_restores_every_tunable_value_after_a_run(self) -> None:
        # Whatever the trials did to the config, the finally-block puts all
        # TUNABLE values back (plus whatever was adopted).
        from hauhau.evolve import TUNABLE
        from hauhau.evolve.tune import get_value

        before = {key: get_value(self.cfg, key) for key in TUNABLE}
        with (
            mock.patch("hauhau.cli.benchmark", side_effect=lambda client: 30.0),
            mock.patch("hauhau.cli.benchmark_prompt", side_effect=lambda client: 30.0),
        ):
            self.repl.handle("/tune 3")
        after = {key: get_value(self.cfg, key) for key in TUNABLE}
        self.assertEqual(before, after, "no candidate beat the baseline, so nothing may change")
        self.assertIn("kept the current settings", self.text())

    def test_tune_reports_a_backend_without_timings(self) -> None:
        # FakeClient returns no usage, so the benchmark cannot compare anything.
        self.repl.handle("/tune 2")
        self.assertIn("benchmark failed", self.text())


class TestSkillsCommand(ReplTestCase):
    def setUp(self) -> None:
        super().setUp()
        import hauhau.skills as skills_mod

        self.skills_mod = skills_mod
        self.skill = skills_mod.Skill(
            "demo", "a demo skill", "# demo\n\nstep one", self.root / "skills" / "demo" / "SKILL.md"
        )

    def test_no_skills_says_where_to_put_them(self) -> None:
        self.repl.handle("/skills")
        self.assertIn("no skills installed", self.text())
        self.assertIn("/skills reload", self.text())

    def test_lists_names_and_descriptions(self) -> None:
        self.repl.skills = [self.skill]
        self.repl.handle("/skills")
        self.assertIn("demo", self.text())
        self.assertIn("a demo skill", self.text())

    def test_one_skill_shows_the_body(self) -> None:
        self.repl.skills = [self.skill]
        self.repl.handle("/skills demo")
        self.assertIn("step one", self.text())

    def test_a_mistyped_name_is_guessed(self) -> None:
        self.repl.skills = [self.skill]
        self.repl.handle("/skills dem")
        self.assertIn("did you mean /skills demo", self.text())

    def test_reload_picks_up_a_new_folder(self) -> None:
        folder = self.cfg.data_dir / "skills" / "fresh"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            "---\nname: fresh\ndescription: arrived while running\n---\nbody\n", encoding="utf-8"
        )
        self.repl.handle("/skills reload")
        names = [s.name for s in self.repl.skills]
        self.assertIn("fresh", names, "a folder added while running is picked up")
        self.assertEqual([s.name for s in self.agent.skills], names, "the prompt sees it too")
        self.assertRegex(self.text(), r"added .*\bfresh\b")

    def test_reload_reports_removed_skills(self) -> None:
        self.repl.skills = [self.skill]
        self.repl.handle("/skills reload")
        self.assertNotIn("demo", [s.name for s in self.repl.skills])
        self.assertIn("removed demo", self.text())

    def test_reload_builds_the_skill_tool_that_startup_never_had(self) -> None:
        self.repl.registry_factory = lambda skills: build_registry(self.cfg, self.audit, self.brain, skills=skills)
        self.assertNotIn("skill", self.agent.registry.names())
        folder = self.cfg.data_dir / "skills" / "later"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            "---\nname: later\ndescription: arrived while running\n---\nbody\n", encoding="utf-8"
        )
        self.repl.handle("/skills reload")
        self.assertIn("skill", self.agent.registry.names(), "a reload must reach the registry")

    def test_reload_honours_a_disabled_skills_config(self) -> None:
        self.cfg.skills.enabled = False
        self.repl.skills = [self.skill]
        self.repl.handle("/skills reload")
        self.assertEqual(self.repl.skills, [], "disabled skills must not come back")
        self.assertIn("disabled", self.text())


class TestInterfaceCommands(ReplTestCase):
    def test_status_shows_the_essentials_on_one_screen(self) -> None:
        self.repl.handle("/status")
        output = self.text()
        for label in ("model", "backend", "memory", "prompt", "workspace", "session"):
            self.assertIn(label, output)

    def test_status_reports_a_missing_brain(self) -> None:
        self.repl.brain = None
        self.repl.handle("/status")
        self.assertIn("--no-brain", self.text())

    def test_show_without_tool_output_explains_itself(self) -> None:
        self.repl.handle("/show")
        self.assertIn("no tool output", self.text())

    def test_show_replays_the_last_result(self) -> None:
        self.repl.ui.tool_result("shell", ToolResult(True, "first line\nsecond line\nthird line"))
        self.repl.handle("/show")
        output = self.text()
        self.assertIn("first line", output)
        self.assertIn("third line", output, "the whole output, not a preview")
        self.assertIn("shell", output)

    def test_show_indexes_backwards(self) -> None:
        self.repl.ui.tool_result("shell", ToolResult(True, "older result"))
        self.repl.ui.tool_result("grep", ToolResult(True, "newer result"))
        self.repl.handle("/show 2")
        self.assertIn("older result", self.text())

    def test_show_rejects_an_index_that_does_not_exist(self) -> None:
        self.repl.ui.tool_result("shell", ToolResult(True, "only one"))
        self.repl.handle("/show 4")
        self.assertIn("only 1 tool results", self.text())

    def test_show_rejects_a_non_number(self) -> None:
        self.repl.ui.tool_result("shell", ToolResult(True, "x"))
        self.repl.handle("/show last")
        self.assertIn("usage: /show", self.text())

    def test_help_for_one_command(self) -> None:
        self.repl.handle("/help show")
        output = self.text()
        self.assertIn("/show 2", output)
        self.assertNotIn("/prune", output)

    def test_unknown_command_suggests_the_closest(self) -> None:
        self.repl.handle("/modle")
        self.assertIn("did you mean /model?", self.text())


class TestApplyActivePrompt(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = Config()
        self.cfg.logging.data_dir = str(Path(self._tmp.name) / "data")
        self.prompts = PromptStore(self.cfg.data_dir / "evolve" / "prompts")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_stored_version_wins_over_the_config(self) -> None:
        evolved = "Evolved instructions. " + "e" * 250
        version = self.prompts.add(evolved)
        self.prompts.activate(version.number)
        self.cfg.agent.personality = "the old config prompt"
        self.assertEqual(apply_active_prompt(self.cfg, self.prompts), version.number)
        self.assertEqual(self.cfg.agent.personality, evolved)

    def test_no_versions_leaves_the_config_alone(self) -> None:
        self.cfg.agent.personality = "config prompt"
        self.assertIsNone(apply_active_prompt(self.cfg, self.prompts))
        self.assertEqual(self.cfg.agent.personality, "config prompt")

    def test_a_broken_store_is_not_fatal(self) -> None:
        version = self.prompts.add("x" * 300)
        self.prompts.activate(version.number)
        version.path.unlink()
        self.assertIsNone(apply_active_prompt(self.cfg, self.prompts))


class TestSessionPath(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile

        from hauhau.config import Config

        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = Config()
        self.cfg.logging.data_dir = str(Path(self._tmp.name) / "data")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_new_session_gets_a_timestamped_json_path(self) -> None:
        from hauhau.cli import _session_path

        path, warning = _session_path(self.cfg, None)
        self.assertTrue(path.name.endswith(".json"))
        self.assertIsNone(warning)

    def test_last_picks_the_newest_existing_session(self) -> None:
        from hauhau.cli import _session_path

        self.cfg.sessions_dir.mkdir(parents=True, exist_ok=True)
        for name in ("20260101T000000", "20260202T000000"):
            (self.cfg.sessions_dir / f"{name}.json").write_text("{}")
        path, warning = _session_path(self.cfg, "last")
        self.assertEqual(path.stem, "20260202T000000")
        self.assertIsNone(warning)

    def test_last_with_no_sessions_starts_fresh(self) -> None:
        from hauhau.cli import _session_path

        path, warning = _session_path(self.cfg, "last")
        self.assertTrue(path.name.endswith(".json"))
        self.assertIsNone(warning)

    def test_named_session_is_resolved(self) -> None:
        from hauhau.cli import _session_path

        self.cfg.sessions_dir.mkdir(parents=True, exist_ok=True)
        target = self.cfg.sessions_dir / "abc.json"
        target.write_text("{}")
        self.assertEqual(_session_path(self.cfg, "abc"), (target, None))

    def test_name_with_extension_is_accepted(self) -> None:
        from hauhau.cli import _session_path

        self.cfg.sessions_dir.mkdir(parents=True, exist_ok=True)
        target = self.cfg.sessions_dir / "abc.json"
        target.write_text("{}")
        self.assertEqual(_session_path(self.cfg, "abc.json"), (target, None))

    def test_unknown_name_warns_and_does_not_create_a_stray_file(self) -> None:
        # Regression: this used to return <dir>/does-not-exist and then persist to it.
        from hauhau.cli import _session_path

        path, warning = _session_path(self.cfg, "does-not-exist")
        self.assertTrue(path.name.endswith(".json"))
        self.assertIn("no session named", warning)
        self.assertFalse((self.cfg.sessions_dir / "does-not-exist").exists())


class TestUI(ReplTestCase):
    def test_streamed_tokens_reach_the_console(self) -> None:
        self.ui.token("hello ")
        self.ui.token("world")
        self.ui.newline()
        self.assertIn("hello world", self.text())

    def test_tool_result_marks_failure(self) -> None:
        from hauhau.tools.base import fail, ok

        self.ui.tool_call("shell", '{"cmd":"ls"}')
        self.ui.tool_result("shell", ok("exit=0\nfile.txt"))
        self.ui.tool_result("shell", fail("boom"))
        output = self.text()
        self.assertIn("shell", output)
        self.assertIn("file.txt", output)
        self.assertIn("boom", output)


class TestMemoryCountCache(unittest.TestCase):
    """The toolbar redraws on every keystroke, so its memory total is on a timer.

    Regression: ``toolbar()`` used to call ``brain.stats()`` per frame, which is
    a SQLite aggregate inside every keystroke of the prompt.
    """

    class _Brain:
        def __init__(self, total: int = 7) -> None:
            self.total = total
            self.queries = 0

        def stats(self) -> dict:
            self.queries += 1
            return {"total": self.total, "embeddings_enabled": True}

    def _runtime(self) -> Runtime:
        runtime = Runtime.__new__(Runtime)
        runtime.cfg = Config()
        runtime.brain = self._Brain()
        runtime.profile = mock.Mock(ram_gb=8.0)
        runtime.prompts = mock.Mock()
        runtime.prompts.active_number.return_value = None
        runtime.ui = mock.Mock(busy=False)
        runtime._memory_cache = {"at": 0.0, "total": None}
        return runtime

    def test_redrawing_the_toolbar_does_not_query_per_frame(self) -> None:
        runtime = self._runtime()
        for _ in range(30):
            self.assertIn("7 mem", runtime.toolbar())
        self.assertEqual(runtime.brain.queries, 1)

    def test_the_header_and_the_panel_share_the_same_reading(self) -> None:
        runtime = self._runtime()
        runtime.screen_stats()
        runtime.toolbar()
        runtime.memory_count()
        self.assertEqual(runtime.brain.queries, 1)

    def test_the_total_is_refreshed_after_the_two_second_window(self) -> None:
        runtime = self._runtime()
        start = time.monotonic()
        runtime.memory_count()
        runtime.brain.total = 9
        with mock.patch("time.monotonic", return_value=start + 2.5):
            self.assertEqual(runtime.memory_count(), 9)
        self.assertEqual(runtime.brain.queries, 2)

    def test_a_failing_brain_is_cached_too(self) -> None:
        # A closed brain.db raises; retrying per keystroke would turn the prompt
        # into an exception storm instead of a blank field.
        runtime = self._runtime()

        def boom() -> dict:
            runtime.brain.queries += 1
            raise RuntimeError("closed")

        runtime.brain.stats = boom
        self.assertIsNone(runtime.memory_count())
        self.assertIsNone(runtime.memory_count())
        self.assertEqual(runtime.brain.queries, 1)
        self.assertIn("no memory", runtime.toolbar())

    def test_a_submitted_line_refreshes_the_count_at_once(self) -> None:
        runtime = self._runtime()
        runtime.repl = mock.Mock()
        runtime.memory_count()
        runtime.submit("/remember disk is tight")
        self.assertEqual(runtime._memory_cache["at"], 0.0)
        runtime.brain.total = 8
        self.assertEqual(runtime.memory_count(), 8)


class TestVersionFlag(unittest.TestCase):
    """``hauhau --version`` is the fastest path in the program; keep it that way.

    Measured floor is the interpreter itself (``python -c pass`` ~23 ms), and
    the flag already lands within 0.2 ms of it. Reading the version out of
    pyproject.toml instead of importing the package was tried and timed, and it
    is *slower* (28 ms) because it parses TOML on every call, so the import of
    the three-line package stays.
    """

    def run_module(self, *args: str) -> subprocess.CompletedProcess[str]:
        root = Path(__file__).resolve().parents[1]
        return subprocess.run(
            [sys.executable, "-m", "hauhau", *args],
            capture_output=True,
            text=True,
            cwd=root,
            check=False,
        )

    def test_flag_prints_the_package_version_and_exits_clean(self) -> None:
        from hauhau import __version__

        result = self.run_module("--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"hauhau {__version__}")

    def test_short_flag_matches_the_long_one(self) -> None:
        self.assertEqual(self.run_module("-V").stdout, self.run_module("--version").stdout)

    def test_flag_does_not_import_the_tui_stack(self) -> None:
        # -X importtime lists every module the run imports. Reaching the flag
        # only needs the package's __init__, so anything from the TUI, the HTTP
        # client or the tool registry showing up here is a startup regression.
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, "-X", "importtime", "-m", "hauhau", "--version"],
            capture_output=True,
            text=True,
            cwd=root,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        for module in ("prompt_toolkit", "rich", "urllib.request", "hauhau.cli"):
            self.assertNotIn(f" {module}", result.stderr, f"--version imported {module}")

    def test_pyproject_version_matches_the_package(self) -> None:
        # Two files carry the version; a release that bumps one only is a bug
        # the flag cannot reveal on its own.
        from hauhau import __version__

        root = Path(__file__).resolve().parents[1]
        project = tomllib.loads((root / "pyproject.toml").read_text())
        self.assertEqual(project["project"]["version"], __version__)


if __name__ == "__main__":
    unittest.main()


class TestAlignContext(unittest.TestCase):
    """A server started with an older -c must not have turns refused."""

    class _Client:
        def __init__(self, props) -> None:
            self._props = props

        def props(self):
            if isinstance(self._props, Exception):
                raise self._props
            return self._props

    def _runtime(self, cfg, client):
        runtime = Runtime.__new__(Runtime)  # no backend, no brain: one method under test
        runtime.cfg = cfg
        runtime.client = client
        runtime.console = Console(file=StringIO(), width=80)
        runtime.audit = mock.Mock()
        return runtime

    def test_a_smaller_server_window_lowers_the_budget(self) -> None:
        cfg = Config()
        cfg.model.n_ctx = 12288
        cfg.agent.context_budget_tokens = 6000
        runtime = self._runtime(cfg, self._Client({"default_generation_settings": {"n_ctx": 8192}}))
        runtime._align_context()
        self.assertLess(cfg.agent.context_budget_tokens, 6000)
        runtime.audit.log.assert_called_once()

    def test_a_matching_server_logs_nothing(self) -> None:
        cfg = Config()
        cfg.model.n_ctx = 12288
        cfg.agent.context_budget_tokens = 6000
        runtime = self._runtime(cfg, self._Client({"default_generation_settings": {"n_ctx": 12288}}))
        runtime._align_context()
        self.assertEqual(cfg.agent.context_budget_tokens, 6000)
        runtime.audit.log.assert_not_called()

    def test_an_unreadable_props_file_is_not_fatal(self) -> None:
        cfg = Config()
        cfg.agent.context_budget_tokens = 6000
        runtime = self._runtime(cfg, self._Client(RuntimeError("no /props")))
        runtime._align_context()
        self.assertEqual(cfg.agent.context_budget_tokens, 6000)


class TestUndo(unittest.TestCase):
    """Every write is snapshotted; /undo is what makes that worth the disk."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg = Config()
        self.cfg.logging.data_dir = str(self.root / "data")
        self.audit = Audit(self.root / "audit.jsonl", "undo-test")
        self.target = self.root / "notes.txt"
        self.target.write_text("first version\n", encoding="utf-8")
        self.copy = snapshot_file(self.target, self.cfg.snapshots_dir)
        self.audit.log("snapshot", path=str(self.target), copy=str(self.copy))
        self.target.write_text("second version\n", encoding="utf-8")
        console = Console(file=StringIO(), width=100)
        self.repl = Repl.__new__(Repl)  # one command under test, no backend
        self.repl.cfg = self.cfg
        self.repl.audit = self.audit
        self.repl.console = console

    def tearDown(self) -> None:
        self.audit.close()
        self._tmp.cleanup()

    def test_undo_puts_the_previous_version_back(self) -> None:
        self.repl.cmd_undo("")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "first version\n")

    def test_the_version_that_was_there_is_kept(self) -> None:
        self.repl.cmd_undo("")
        copies = sorted(p.name for p in self.cfg.snapshots_dir.iterdir())
        self.assertTrue(any("notes.txt" in name for name in copies))
        restored = [p for p in self.cfg.snapshots_dir.iterdir() if p.read_text(encoding="utf-8") == "second version\n"]
        self.assertTrue(restored, "the overwritten version must still exist")

    def test_the_restore_is_audited(self) -> None:
        self.repl.cmd_undo("")
        events = [entry["event"] for entry in self.audit.tail(6)]
        self.assertIn("snapshot.restore", events)

    def test_listing_does_not_touch_the_file(self) -> None:
        self.repl.cmd_undo("--list")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "second version\n")

    def test_a_bad_index_is_refused(self) -> None:
        self.repl.cmd_undo("9")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "second version\n")


class TestSkillIndexBudget(unittest.TestCase):
    """A growing index costs every turn, so startup has to say when it grew."""

    class _Console:
        is_terminal = True

    def _runtime(self, skills):
        runtime = Runtime.__new__(Runtime)
        runtime.cfg = Config()
        runtime.skills = skills
        runtime.console, _note = self._console()
        runtime.audit = mock.Mock()
        return runtime

    def _console(self):
        console = self._Console()
        console.messages = []

        def note(_console, message, *_args, **_kwargs):
            console.messages.append(message)

        return console, note

    def _skill(self, index: int):
        from hauhau.skills import Skill

        return Skill(
            name=f"s-{index:02d}",
            description="A skill about something specific. Use when the thing comes up.",
            body="body",
            path=Path(f"/tmp/s-{index:02d}/SKILL.md"),
            triggers=("thing",),
        )

    def test_a_big_index_is_reported_and_audited(self) -> None:
        console, note = self._console()
        runtime = self._runtime([self._skill(i) for i in range(40)])
        runtime.console = console
        with mock.patch("hauhau.cli.note", note):
            runtime._warn_skill_index(budget_chars=200)
        self.assertTrue(console.messages)
        self.assertIn("skill index is", console.messages[0])
        runtime.audit.log.assert_called_once()

    def test_a_small_index_says_nothing(self) -> None:
        console, note = self._console()
        runtime = self._runtime([self._skill(1)])
        runtime.console = console
        with mock.patch("hauhau.cli.note", note):
            runtime._warn_skill_index()
        self.assertEqual(console.messages, [])
        runtime.audit.log.assert_not_called()
