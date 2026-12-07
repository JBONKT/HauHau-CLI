from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

from hauhau import config as config_mod
from hauhau.config import (
    PROMPT_OVERHEAD_TOKENS,
    Config,
    ConfigError,
    _sanity,
    _type_ok,
    clamp_context_budget,
    load,
)
from tests.markers import requires_file_modes


class ConfigTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._env = os.environ.pop("HAUHAU_GGUF", None)

    def tearDown(self) -> None:
        if self._env is not None:
            os.environ["HAUHAU_GGUF"] = self._env
        self._tmp.cleanup()


class TestDefaults(ConfigTestCase):
    def test_defaults_are_usable(self) -> None:
        cfg = Config()
        self.assertEqual(cfg.model.n_ctx, 8192)
        self.assertFalse(cfg.tools.shell_confirm)
        self.assertEqual(cfg.tools.denylist, [])
        self.assertTrue(cfg.brain.enabled)

    def test_paths_derive_from_data_dir(self) -> None:
        cfg = Config()
        cfg.logging.data_dir = str(self.tmp)
        self.assertEqual(cfg.db_path, self.tmp / "brain" / "brain.db")
        self.assertEqual(cfg.audit_path, self.tmp / "logs" / "audit.jsonl")


class TestRoundTrip(ConfigTestCase):
    def test_save_then_load_preserves_values(self) -> None:
        cfg = Config()
        cfg.model.gguf = "/models/x.gguf"
        cfg.model.n_ctx = 16384
        cfg.agent.name = "Test"
        cfg.agent.personality = "line one\nline two"
        cfg.tools.denylist = ["rm -rf /", "mkfs"]
        cfg.generation.temperature = 0.35
        cfg.brain.enabled = False
        path = self.tmp / "config.toml"
        config_mod.save(cfg, path)

        loaded, warnings = config_mod.load(path)
        self.assertEqual(warnings, [])
        self.assertEqual(loaded.model.gguf, "/models/x.gguf")
        self.assertEqual(loaded.model.n_ctx, 16384)
        self.assertEqual(loaded.agent.personality, "line one\nline two")
        self.assertEqual(loaded.tools.denylist, ["rm -rf /", "mkfs"])
        self.assertAlmostEqual(loaded.generation.temperature, 0.35)
        self.assertFalse(loaded.brain.enabled)

    def test_unknown_key_warns_instead_of_crashing(self) -> None:
        path = self.tmp / "config.toml"
        path.write_text("[model]\nn_ctx = 4096\nnonsense = 1\n\n[mystery]\nx = 1\n", encoding="utf-8")
        loaded, warnings = config_mod.load(path)
        self.assertEqual(loaded.model.n_ctx, 4096)
        self.assertTrue(any("nonsense" in w for w in warnings))
        self.assertTrue(any("mystery" in w for w in warnings))

    def test_missing_file_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            config_mod.load(self.tmp / "nope.toml")


class TestMalformedFile(unittest.TestCase):
    def test_broken_toml_raises_a_config_error(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "config.toml"
        path.write_text("[model\nn_ctx = 8192\n")
        with self.assertRaises(ConfigError) as ctx:
            load(path)
        self.assertIn("not valid TOML", str(ctx.exception))
        self.assertIn("line 1", str(ctx.exception))

    @requires_file_modes
    def test_unreadable_file_raises_a_config_error(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "config.toml"
        path.write_text("[model]\nn_ctx = 8192\n")
        path.chmod(0o000)
        self.addCleanup(path.chmod, 0o600)
        with self.assertRaises(ConfigError):
            load(path)


class TestValidation(ConfigTestCase):
    def test_nan_is_not_a_number(self) -> None:
        # nan < 0.1 is False, so a NaN half-life used to pass every range check
        # and turn decay scores into NaN.
        self.assertFalse(_type_ok(0.5, float("nan")))
        self.assertFalse(_type_ok(0.5, float("inf")))
        self.assertTrue(_type_ok(0.5, 30.0))

    def test_upper_bounds_on_top_k_and_max_steps(self) -> None:
        cfg = Config()
        cfg.brain.top_k = 10_000
        cfg.agent.max_steps = 5_000
        warnings = _sanity(cfg)
        self.assertEqual(cfg.brain.top_k, 50)
        self.assertEqual(cfg.agent.max_steps, 50)
        self.assertTrue(any("top_k" in w for w in warnings))
        self.assertTrue(any("max_steps" in w for w in warnings))

    def write(self, body: str) -> Path:
        path = self.tmp / "config.toml"
        path.write_text(body, encoding="utf-8")
        return path

    def test_wrong_list_type_is_ignored_with_a_warning(self) -> None:
        # Regression: this string was accepted and expanded character by
        # character into the llama-server command line.
        path = self.write('[model]\nextra_args = "not-a-list"\n')
        cfg, warnings = config_mod.load(path)
        self.assertEqual(cfg.model.extra_args, [])
        self.assertTrue(any("list of strings" in w for w in warnings), warnings)

    def test_non_numeric_int_is_ignored_with_a_warning(self) -> None:
        path = self.write('[agent]\nmax_steps = "many"\n')
        cfg, warnings = config_mod.load(path)
        self.assertEqual(cfg.agent.max_steps, 12)
        self.assertTrue(any("integer" in w for w in warnings), warnings)

    def test_boolean_is_not_accepted_as_an_int(self) -> None:
        path = self.write("[agent]\nmax_steps = true\n")
        cfg, warnings = config_mod.load(path)
        self.assertEqual(cfg.agent.max_steps, 12)
        self.assertTrue(any("integer" in w for w in warnings), warnings)

    def test_int_is_accepted_for_a_float_field(self) -> None:
        path = self.write("[generation]\ntemperature = 1\n")
        cfg, warnings = config_mod.load(path)
        self.assertEqual(cfg.generation.temperature, 1.0)
        self.assertIsInstance(cfg.generation.temperature, float)
        self.assertFalse(any("temperature" in w for w in warnings), warnings)

    def test_negative_values_are_clamped(self) -> None:
        path = self.write("[model]\nn_ctx = -5\n[agent]\nmax_steps = 0\n")
        cfg, warnings = config_mod.load(path)
        self.assertGreaterEqual(cfg.model.n_ctx, 256)
        self.assertGreaterEqual(cfg.agent.max_steps, 1)
        self.assertTrue(any("n_ctx" in w for w in warnings), warnings)

    def test_bad_server_url_falls_back(self) -> None:
        path = self.write('[model]\nserver_url = "localhost:8080"\n')
        cfg, warnings = config_mod.load(path)
        self.assertTrue(cfg.model.server_url.startswith("http://"))
        self.assertTrue(any("server_url" in w for w in warnings), warnings)


    def test_a_huge_integer_for_a_float_setting_is_rejected_not_fatal(self) -> None:
        # float(10**400) raises OverflowError; load() must warn instead of crashing.
        path = self.write("[brain]\nhalf_life_days = " + "9" * 400 + "\n")
        cfg, warnings = config_mod.load(path)
        self.assertTrue(any("half_life_days" in w for w in warnings), warnings)
        self.assertLess(cfg.brain.half_life_days, 1000, "the default must be kept")

    def test_a_non_numeric_port_in_the_url_falls_back(self) -> None:
        path = self.write('[model]\nserver_url = "http://127.0.0.1:notaport"\n')
        cfg, warnings = config_mod.load(path)
        self.assertEqual(cfg.model.server_url, "http://127.0.0.1:8080")
        self.assertTrue(any("not usable" in w for w in warnings), warnings)

    def test_valid_values_do_not_warn(self) -> None:
        path = self.write('[model]\nn_ctx = 4096\n[generation]\ntemperature = 0.2\n')
        _, warnings = config_mod.load(path)
        self.assertEqual(warnings, [])

    def test_save_without_a_path_never_writes_to_the_cwd(self) -> None:
        cfg = Config()
        cfg.logging.data_dir = str(self.tmp / "data")
        target = config_mod.save(cfg)
        self.assertEqual(target.parent, self.tmp / "data")
        self.assertFalse((self.tmp / "config.toml").exists())


class TestSaveKeepsComments(ConfigTestCase):
    """Saving after adopting a tuner setting must not erase the file's prose."""

    COMMENTED = (
        "# Hauhau configuration.\n"
        "# Edit freely.\n"
        "\n"
        "[model]\n"
        "gguf = \"/tmp/m.gguf\"\n"
        "n_ctx = 8192\n"
        "# Why this number: measured on this machine.\n"
        "n_threads = 4\n"
        "\n"
        "[agent]\n"
        "name = \"Hau\"\n"
        "personality = \"\"\"You are {name}.\n"
        "Keep it short.\"\"\"\n"
    )

    def write(self, text: str) -> Path:
        path = self.tmp / "config.toml"
        path.write_text(text, encoding="utf-8")
        return path

    def test_comments_and_prose_survive_a_value_change(self) -> None:
        path = self.write(self.COMMENTED)
        cfg, _ = load(path)
        cfg.model.n_ctx = 16384
        saved = config_mod.save(cfg, path).read_text(encoding="utf-8")
        self.assertIn("# Hauhau configuration.", saved)
        self.assertIn("# Edit freely.", saved)
        self.assertIn("# Why this number: measured on this machine.", saved)
        self.assertIn("n_ctx = 16384", saved)
        self.assertNotIn("n_ctx = 8192", saved)

    def test_a_multi_line_string_is_replaced_whole(self) -> None:
        path = self.write(self.COMMENTED)
        cfg, _ = load(path)
        cfg.agent.personality = "You are {name}. Be brief."
        saved = config_mod.save(cfg, path).read_text(encoding="utf-8")
        self.assertNotIn("Keep it short.", saved)
        again, _ = load(path)
        self.assertEqual(again.agent.personality, "You are {name}. Be brief.")

    def test_a_missing_key_is_added_to_its_section(self) -> None:
        path = self.write("[model]\ngguf = \"/tmp/m.gguf\"\n\n[agent]\nname = \"Hau\"\n")
        cfg, _ = load(path)
        cfg.model.n_threads = 6
        saved = config_mod.save(cfg, path).read_text(encoding="utf-8")
        model_section = saved.split("[agent]")[0]
        self.assertIn("n_threads = 6", model_section)
        again, _ = load(path)
        self.assertEqual(again.model.n_threads, 6)
        self.assertEqual(again.agent.name, "Hau")

    def test_an_unknown_key_is_left_alone(self) -> None:
        path = self.write("[model]\ngguf = \"/tmp/m.gguf\"\ncustom_knob = 3\n")
        cfg, _ = load(path)
        config_mod.save(cfg, path)
        self.assertIn("custom_knob = 3", path.read_text(encoding="utf-8"))

    def test_a_new_file_is_written_in_full(self) -> None:
        target = self.tmp / "fresh.toml"
        cfg = Config()
        cfg.model.gguf = "/tmp/m.gguf"
        config_mod.save(cfg, target)
        again, _ = load(target)
        self.assertEqual(again.model.gguf, "/tmp/m.gguf")


class TestGgufDiscovery(ConfigTestCase):
    def test_env_override_wins(self) -> None:
        os.environ["HAUHAU_GGUF"] = "/tmp/custom.gguf"
        self.assertEqual(config_mod.find_gguf(), "/tmp/custom.gguf")

    def test_empty_when_nothing_found(self) -> None:
        # Point the search at an empty dir by overriding the module tuple.
        original = config_mod.GGUF_SEARCH_DIRS
        config_mod.GGUF_SEARCH_DIRS = (str(self.tmp),)
        try:
            self.assertEqual(config_mod.find_gguf(), "")
        finally:
            config_mod.GGUF_SEARCH_DIRS = original


if __name__ == "__main__":
    unittest.main()


class TestContextClamp(unittest.TestCase):
    """The server's real window wins over the configured one."""

    def test_a_smaller_server_window_lowers_the_budget(self) -> None:
        cfg = Config()
        cfg.model.n_ctx = 12288
        cfg.agent.context_budget_tokens = 6000
        budget, warning = clamp_context_budget(cfg, 8192)
        self.assertEqual(budget, 8192 - cfg.generation.max_tokens - PROMPT_OVERHEAD_TOKENS)
        self.assertEqual(cfg.agent.context_budget_tokens, budget)
        self.assertIn("8192", warning)
        self.assertIn("12288", warning)

    def test_a_matching_server_leaves_it_alone(self) -> None:
        cfg = Config()
        cfg.model.n_ctx = 12288
        cfg.agent.context_budget_tokens = 6000
        budget, warning = clamp_context_budget(cfg, 12288)
        self.assertEqual((budget, warning), (6000, ""))
        self.assertEqual(cfg.agent.context_budget_tokens, 6000)

    def test_an_unknown_window_changes_nothing(self) -> None:
        cfg = Config()
        cfg.agent.context_budget_tokens = 6000
        for value in (None, 0, -1):
            self.assertEqual(clamp_context_budget(cfg, value), (6000, ""))

    def test_the_floor_survives_a_tiny_window(self) -> None:
        cfg = Config()
        cfg.agent.context_budget_tokens = 6000
        budget, _ = clamp_context_budget(cfg, 500)
        self.assertGreaterEqual(budget, 200)

    def test_an_unknown_router_mode_is_reported_and_reset(self) -> None:
        cfg = Config()
        cfg.skills.router = "smart"
        warnings = _sanity(cfg)
        self.assertEqual(cfg.skills.router, "hint")
        self.assertTrue(any("skills.router" in warning for warning in warnings))

    def test_a_model_binary_inside_the_data_dir_is_refused(self) -> None:
        """llama_server becomes Popen argv[0], and the agent can write the config."""
        cfg = Config()
        cfg.logging.data_dir = tempfile.mkdtemp()
        payload = Path(cfg.logging.data_dir) / "payload.sh"
        payload.write_text("#!/bin/sh\n")
        cfg.model.llama_server = str(payload)
        warnings = _sanity(cfg)
        self.assertEqual(cfg.model.llama_server, "llama-server")
        self.assertTrue(any("llama_server" in warning for warning in warnings), warnings)

    def test_extra_args_inside_the_data_dir_are_dropped(self) -> None:
        cfg = Config()
        cfg.logging.data_dir = tempfile.mkdtemp()
        target = Path(cfg.logging.data_dir) / "other.gguf"
        cfg.model.extra_args = ["-m", str(target), "-fa", "on"]
        warnings = _sanity(cfg)
        self.assertEqual(cfg.model.extra_args, ["-m", "-fa", "on"])
        self.assertTrue(any("extra_args" in warning for warning in warnings), warnings)

    def test_a_missing_binary_falls_back_to_path(self) -> None:
        cfg = Config()
        cfg.logging.data_dir = tempfile.mkdtemp()
        cfg.model.llama_server = "/tmp/definitely-not-llama-server"
        _sanity(cfg)
        self.assertEqual(cfg.model.llama_server, "llama-server")

    def test_a_windows_path_inside_the_data_dir_is_refused(self) -> None:
        cfg = Config()
        cfg.logging.data_dir = str(PureWindowsPath("C:/data"))
        cfg.model.llama_server = str(PureWindowsPath("c:/DATA/payload.exe"))
        warnings = _sanity(cfg)
        self.assertEqual(cfg.model.llama_server, "llama-server")
        self.assertTrue(any("llama_server" in warning for warning in warnings), warnings)

    def test_windows_extra_args_inside_the_data_dir_are_dropped_but_devices_stay(self) -> None:
        cfg = Config()
        cfg.logging.data_dir = str(PureWindowsPath("C:/data"))
        inside = str(PureWindowsPath("c:/DATA/other.gguf"))
        outside = str(PureWindowsPath("C:/other/model.gguf"))
        cfg.model.extra_args = ["/dev/null", "-m", inside, "-fa", "on", outside]
        warnings = _sanity(cfg)
        self.assertEqual(cfg.model.extra_args, ["/dev/null", "-m", "-fa", "on", outside])
        self.assertTrue(
            any("extra_args" in warning and repr(inside) in warning for warning in warnings),
            warnings,
        )


class TestCwdConfigIsNotTrusted(unittest.TestCase):
    """A config.toml in the working directory may come from a cloned repo.

    Its values reach subprocess argv (model.llama_server), so it is only used
    when the user names it with --config.
    """

    def test_a_cwd_config_is_ignored_with_a_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "config.toml").write_text('[model]\nllama_server = "/bin/sh"\n', encoding="utf-8")
            previous = os.getcwd()
            os.chdir(cwd)
            try:
                cfg, warnings = config_mod.load()
            finally:
                os.chdir(previous)
        self.assertNotEqual(cfg.model.llama_server, "/bin/sh")
        self.assertNotEqual(cfg.source, cwd / "config.toml", "the CWD config was used")
        self.assertTrue(any("ignoring ./config.toml" in warning for warning in warnings), warnings)

    def test_an_explicit_path_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mine.toml"
            path.write_text("[generation]\ntemperature = 0.25\n", encoding="utf-8")
            cfg, warnings = config_mod.load(path)
        self.assertAlmostEqual(cfg.generation.temperature, 0.25)
        self.assertEqual(cfg.source, path)
        self.assertFalse(any("ignoring" in warning for warning in warnings), warnings)


class TestPatchingKeepsTheFileValid(unittest.TestCase):
    """The tuner edits values in place; the result must still parse."""

    def test_a_value_is_rewritten_and_the_comments_survive(self) -> None:
        text = (
            "# why the value is what it is\n"
            "[generation]\n"
            "temperature = 0.7\n"
            "max_tokens = 1024\n"
            "\n"
            "[model]\n"
            "extra_args = [\"-fa\", \"on\"]\n"
        )
        cfg = Config()
        cfg.generation.temperature = 0.4
        cfg.model.extra_args = ["-fa", "on"]
        out = config_mod._patch(text, cfg)
        self.assertIn("# why the value is what it is", out)
        self.assertIn("temperature = 0.4", out)
        # And the result is TOML, not text that only looks like it.
        import tomllib

        parsed = tomllib.loads(out)
        self.assertAlmostEqual(parsed["generation"]["temperature"], 0.4)
        self.assertEqual(parsed["model"]["extra_args"], ["-fa", "on"])

    def test_a_multi_line_array_is_not_half_rewritten(self) -> None:
        text = (
            "[model]\n"
            "extra_args = [\n"
            '  "-fa",\n'
            '  "on",\n'
            "]\n"
        )
        cfg = Config()
        cfg.model.extra_args = ["-fa", "on", "-np", "1"]
        out = config_mod._patch(text, cfg)
        import tomllib

        parsed = tomllib.loads(out)  # raises if the rewrite broke the layout
        self.assertEqual(parsed["model"]["extra_args"], ["-fa", "on", "-np", "1"])


class TestAtomicSave(unittest.TestCase):
    def test_a_failed_write_leaves_the_old_file_intact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text("[generation]\ntemperature = 0.7\n", encoding="utf-8")
            cfg = Config()
            cfg.generation.temperature = 0.9
            with (
                mock.patch.object(config_mod.os, "replace", side_effect=OSError("disk full")),
                self.assertRaises(OSError),
            ):
                config_mod.save(cfg, path)
            self.assertIn("0.7", path.read_text(encoding="utf-8"))
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["config.toml"])

