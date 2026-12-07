"""The platform-leak gate, plus unit tests for the scanner itself."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.scan_platform_leaks import package_leaks, scan_source, scan_tree

REPO = Path(__file__).resolve().parents[1]


class ScannerUnitTests(unittest.TestCase):
    def test_detects_cloexec_and_sighup_but_ignores_comments(self) -> None:
        source = (
            "import os, signal\n"
            "flags = os.O_CREAT | os.O_CLOEXEC\n"
            "sig = signal.SIGHUP\n"
            "# mention of SIGHUP in a comment must not count\n"
        )
        kinds = {item.kind for item in scan_source(source, "sample.py")}
        self.assertEqual(kinds, {"os.O_CLOEXEC", "signal.SIGHUP"})

    def test_detects_sys_platform_and_platform_system(self) -> None:
        source = "import sys, platform\nif sys.platform == 'win32':\n    platform.system()\n"
        kinds = {item.kind for item in scan_source(source, "sample.py")}
        self.assertEqual(kinds, {"sys.platform", "platform.system()"})

    def test_detects_os_name_killpg_and_getpgid(self) -> None:
        source = "import os\nif os.name == 'posix':\n    os.killpg(os.getpgid(1), 9)\n"
        kinds = {item.kind for item in scan_source(source, "sample.py")}
        self.assertEqual(kinds, {"os.name", "os.killpg()", "os.getpgid()"})

    def test_module_level_pty_import_is_a_leak(self) -> None:
        kinds = {item.kind for item in scan_source("import pty\n", "sample.py")}
        self.assertEqual(kinds, {"import pty"})

    def test_a_guarded_module_level_import_is_still_a_leak(self) -> None:
        source = "try:\n    import pty\nexcept ImportError:\n    pty = None\n"
        kinds = {item.kind for item in scan_source(source, "sample.py")}
        self.assertIn("import pty", kinds)

    def test_a_function_level_pty_import_is_allowed(self) -> None:
        source = "def start():\n    import pty\n    return pty.fork()\n"
        kinds = {item.kind for item in scan_source(source, "sample.py")}
        self.assertNotIn("import pty", kinds)

    def test_imports_of_termios_fcntl_and_resource_are_leaks(self) -> None:
        source = "import termios, fcntl\nimport resource\n"
        kinds = {item.kind for item in scan_source(source, "sample.py")}
        self.assertEqual(kinds, {"import termios", "import fcntl", "import resource"})


class PackageGateTests(unittest.TestCase):
    def test_hauhau_has_no_platform_leaks_outside_platform(self) -> None:
        leaks = package_leaks(scan_tree(REPO))
        rendered = [f"{item.path}:{item.line}: {item.kind}" for item in leaks]
        self.assertEqual(rendered, [])

    def test_the_platform_package_itself_is_allowed_to_look(self) -> None:
        # Sanity: the scanner still sees the checks that live in the one
        # package permitted to make them. An empty scan would mean the
        # detector had gone blind.
        findings = scan_tree(REPO)
        kinds = {item.kind for item in findings if item.path.startswith("hauhau/platform/")}
        self.assertIn("sys.platform", kinds)
        self.assertIn("platform.system()", kinds)
        self.assertIn("os.name", kinds)


class ScannerFindsAPlantedLeak(unittest.TestCase):
    def test_a_file_outside_platform_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "hauhau"
            package.mkdir()
            (package / "leak.py").write_text("import sys\nprint(sys.platform)\n", encoding="utf-8")
            leaks = package_leaks(scan_tree(root))
            self.assertEqual([item.kind for item in leaks], ["sys.platform"])
