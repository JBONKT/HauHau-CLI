"""The llama-server stand-in launches via this interpreter, not python3 on PATH."""

from __future__ import annotations

import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.markers import requires_posix
from tests.stub_server import write_launcher


class LauncherTests(unittest.TestCase):
    def test_sh_wrapper_execs_this_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = Path(tmp) / "stub.pid"
            path = write_launcher(Path(tmp) / "stub-llama-server", pidfile=pidfile, kind="sh")
            text = path.read_text(encoding="utf-8")
            quoted = shlex.quote(sys.executable)
            self.assertTrue(text.startswith("#!/bin/sh\nexec " + quoted + " "), text)
            self.assertIn(shlex.quote(str(Path(__file__).resolve().parent / "stub_server.py")), text)
            self.assertNotIn(" python3 ", f" {text} ")

    def test_cmd_wrapper_quotes_this_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = Path(tmp) / "stub.pid"
            path = write_launcher(Path(tmp) / "stub-llama-server", pidfile=pidfile, kind="cmd")
            with path.open(encoding="utf-8", newline="") as handle:
                text = handle.read()
            self.assertTrue(text.startswith("@echo off\r\n"), repr(text))
            self.assertIn('"' + sys.executable.replace('"', '""') + '"', text)
            self.assertNotRegex(text, r"(^|[\s])python3([\s]|$)")

    @requires_posix
    def test_sh_launcher_records_its_own_pid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = Path(tmp) / "stub.pid"
            launcher = write_launcher(Path(tmp) / "stub-llama-server", pidfile=pidfile, kind="sh")
            proc = subprocess.Popen([str(launcher)], start_new_session=True)
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and not pidfile.exists():
                    time.sleep(0.05)
                self.assertTrue(pidfile.is_file(), "the stub did not write its pid")
                recorded = int(pidfile.read_text(encoding="utf-8").strip())
                # exec replaces the shell, so the pid the stub writes is the
                # process the server manager would terminate.
                self.assertEqual(recorded, proc.pid)
            finally:
                proc.terminate()
                proc.wait(timeout=5)
