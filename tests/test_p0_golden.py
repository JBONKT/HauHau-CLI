"""Freeze the M1 8 GB spawn line, the 8/16 GB profiler advice, and the shell argv.

The values are built in the test. Nothing here reads config.toml or a home
directory path, so a later /tune of the checked-in config cannot turn the
test red for the wrong reason.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hauhau.audit import Audit
from hauhau.config import Config
from hauhau.profiler import HardwareProfile, recommend
from hauhau.server import ServerManager
from hauhau.tools.shell import build


def m1_config(data_dir: str) -> Config:
    """The shipped M1 Air 8 GB tune, without a machine-specific model path.

    16k context, 4 threads, ``n_gpu_layers=-8``, ``-cram 2048``. Cache types
    stay f16, so the spawn line omits ``-ctk`` and ``-ctv``.
    """
    cfg = Config()
    cfg.logging.data_dir = data_dir
    cfg.model.llama_server = "llama-server"
    cfg.model.gguf = "model.gguf"
    cfg.model.server_url = "http://127.0.0.1:8080"
    cfg.model.n_ctx = 16384
    cfg.model.n_threads = 4
    cfg.model.n_gpu_layers = -8
    cfg.model.extra_args = ["-cram", "2048"]
    cfg.model.cache_type_k = "f16"
    cfg.model.cache_type_v = "f16"
    cfg.model.slot_save_path = ""
    return cfg


M1_SPAWN = [
    "llama-server",
    "-m",
    "model.gguf",
    "-c",
    "16384",
    "-ngl",
    "-8",
    "-t",
    "4",
    "--host",
    "127.0.0.1",
    "--port",
    "8080",
    "-cram",
    "2048",
]


class M1SpawnArgsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.manager = ServerManager(m1_config(self._tmp.name), audit=None)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_m1_8gb_spawn_args_are_frozen(self) -> None:
        self.assertEqual(self.manager._spawn_args(), M1_SPAWN)

    def test_f16_cache_types_are_not_passed(self) -> None:
        args = self.manager._spawn_args()
        self.assertNotIn("-ctk", args)
        self.assertNotIn("-ctv", args)


def _apple_silicon(**kwargs: object) -> HardwareProfile:
    base: dict[str, object] = {
        "os_name": "Darwin",
        "arch": "arm64",
        "cpu": "Apple M1",
        "cores": 8,
        "ram_gb": 8.0,
        "gpu": "Apple Silicon (Metal, unified memory)",
        "metal": True,
        "disk_free_gb": 100.0,
        "llama_server": "llama-server",
        "llama_version": "12359",
        "notes": [],
    }
    base.update(kwargs)
    return HardwareProfile(**base)  # type: ignore[arg-type]


def _values(rec: dict) -> dict:
    return {key: value for key, (value, _reason) in rec.items()}


class RecommendGoldenTests(unittest.TestCase):
    def test_8gb_apple_silicon_profile_is_frozen(self) -> None:
        rec = recommend(_apple_silicon(ram_gb=8.0))
        self.assertEqual(
            _values(rec),
            {
                "n_gpu_layers": 99,
                "n_threads": 4,
                "n_ctx": 8192,
                "extra_args": ["-np", "1", "-fa", "on"],
            },
        )

    def test_16gb_apple_silicon_profile_is_frozen(self) -> None:
        rec = recommend(_apple_silicon(ram_gb=16.0))
        self.assertEqual(
            _values(rec),
            {
                "n_gpu_layers": 99,
                "n_threads": 4,
                "n_ctx": 16384,
                "extra_args": ["-np", "1", "-fa", "on"],
            },
        )

    def test_8gb_with_the_shipped_model_size_streams_weights(self) -> None:
        # 3.2 GB GGUF on 8 GB is the M1 Air case. The model path is not needed.
        rec = recommend(_apple_silicon(ram_gb=8.0), model_bytes=int(3.2 * 1024**3))
        self.assertEqual(rec["extra_args"][0], ["-lm", "none", "-np", "1", "-fa", "on"])
        self.assertEqual(rec["n_ctx"][0], 8192)
        self.assertNotIn("warn_quant", rec)


class ShellArgvGoldenTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.cfg = Config()
        self.cfg.logging.data_dir = str(root / "data")
        self.cfg.tools.workspace = str(root)
        self.audit = Audit(self.cfg.audit_path, "golden-shell")
        self.tools = {tool.name: tool for tool in build(self.cfg, self.audit)}

    def tearDown(self) -> None:
        self.audit.close()
        self._tmp.cleanup()

    def test_shell_argv_is_bash_lc(self) -> None:
        captured: dict[str, object] = {}

        def fake_popen(argv, **kwargs):
            captured["argv"] = list(argv)
            captured["kwargs"] = kwargs
            raise RuntimeError("stop-after-argv")

        with (
            mock.patch("hauhau.tools.shell.subprocess.Popen", side_effect=fake_popen),
            self.assertRaises(RuntimeError),
        ):
            self.tools["shell"].run({"cmd": "df -h /"})

        self.assertEqual(captured["argv"], ["bash", "-lc", "df -h /"])
        self.assertTrue(captured["kwargs"].get("start_new_session"))
