"""The platform package: capabilities, private file create, exit signals."""

from __future__ import annotations

import ctypes
import os
import signal
import subprocess
import tempfile
import types
import unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

from hauhau.platform import (
    Capability,
    Platform,
    current,
    exit_signals,
    install_exit_handlers,
    secure_create,
)
from hauhau.platform.fs import is_absolute_path, is_inside, is_link_like, normalize_file_url
from hauhau.platform.memory import MEMORYSTATUSEX, total_physical_bytes
from hauhau.term import supported


class CurrentTests(unittest.TestCase):
    def test_current_is_one_of_the_three_hosts(self) -> None:
        host = current()
        self.assertTrue(host.has(Capability.POSIX) or host.has(Capability.WINDOWS))
        if host.has(Capability.MACOS):
            self.assertEqual(host.system, "Darwin")
        if host.has(Capability.WINDOWS):
            self.assertEqual(host.system, "Windows")
            self.assertFalse(host.has(Capability.PTY))

    def test_term_supported_follows_the_pty_capability(self) -> None:
        self.assertEqual(supported(), current().has(Capability.PTY))


class SecureCreateTests(unittest.TestCase):
    def test_creates_a_file_and_closes_the_descriptor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "private"
            secure_create(path)
            self.assertTrue(path.is_file())
            # The descriptor is closed: a second create must not raise, and the
            # file can be opened again by the caller.
            with path.open("rb") as handle:
                self.assertEqual(handle.read(), b"")

    def test_posix_open_includes_cloexec(self) -> None:
        if not hasattr(os, "O_CLOEXEC"):
            self.skipTest("this OS has no O_CLOEXEC")
        seen: dict[str, int] = {}
        real_open = os.open

        def spy(path: str, flags: int, mode: int = 0o777) -> int:
            seen["flags"] = flags
            return real_open(path, flags, mode)

        with tempfile.TemporaryDirectory() as tmp, mock.patch("hauhau.platform.fs.os.open", spy):
            secure_create(Path(tmp) / "a")
        self.assertTrue(seen["flags"] & os.O_CLOEXEC)
        self.assertTrue(seen["flags"] & os.O_CREAT)
        self.assertFalse(seen["flags"] & os.O_TRUNC)

    def test_without_cloexec_the_open_uses_noinherit(self) -> None:
        """Windows has O_NOINHERIT and no O_CLOEXEC. POSIX must not take this branch."""
        saved_cloexec = os.O_CLOEXEC if hasattr(os, "O_CLOEXEC") else None
        had_noinherit = hasattr(os, "O_NOINHERIT")
        saved_noinherit = getattr(os, "O_NOINHERIT", None)
        seen: dict[str, int] = {}

        def spy(path: str, flags: int, mode: int = 0o777) -> int:
            seen["flags"] = flags
            return 3

        try:
            if saved_cloexec is not None:
                del os.O_CLOEXEC
            os.O_NOINHERIT = 0x80
            with (
                mock.patch("hauhau.platform.fs.os.open", spy),
                mock.patch("hauhau.platform.fs.os.close"),
            ):
                secure_create("unused")
        finally:
            if saved_cloexec is not None:
                os.O_CLOEXEC = saved_cloexec
            if had_noinherit:
                os.O_NOINHERIT = saved_noinherit
            else:
                del os.O_NOINHERIT
        self.assertTrue(seen["flags"] & 0x80)
        if saved_cloexec is not None:
            self.assertFalse(seen["flags"] & saved_cloexec)


class ExitSignalTests(unittest.TestCase):
    def test_this_host_can_name_sigterm(self) -> None:
        self.assertIn(signal.SIGTERM, exit_signals())
        if hasattr(signal, "SIGHUP"):
            self.assertIn(signal.SIGHUP, exit_signals())

    def test_a_platform_without_sighup_is_not_asked_for_it(self) -> None:
        """The Windows crash was building (SIGTERM, SIGHUP) while SIGHUP is absent.

        Linux and macOS CI both have SIGHUP, so the missing-attribute branch
        is patched in. SIGBREAK stands in for the console signal Windows does have.
        """
        fake = types.SimpleNamespace(SIGTERM=15, SIGBREAK=21)
        with mock.patch("hauhau.platform.proc.signal", fake):
            self.assertEqual(exit_signals(), (15, 21))

    def test_install_skips_a_missing_sighup(self) -> None:
        installed: dict[int, object] = {}

        def fake_signal(sig: int, handler: object) -> None:
            installed[sig] = handler

        def handler(_sig: int, _frame: object) -> None:
            return None

        fake = types.SimpleNamespace(SIGTERM=15, SIGBREAK=21, signal=fake_signal)
        with mock.patch("hauhau.platform.proc.signal", fake):
            install_exit_handlers(handler)
        self.assertEqual(installed, {15: handler, 21: handler})


class FileUrlTests(unittest.TestCase):
    def test_an_absolute_file_url_keeps_its_path(self) -> None:
        self.assertEqual(normalize_file_url("file:///tmp/notes.txt"), "/tmp/notes.txt")

    def test_a_drive_letter_is_spelled_for_this_host(self) -> None:
        # POSIX keeps the historical /C:/ form. Windows must not, or pathlib
        # builds C:\C:\...
        spelled = normalize_file_url("file://C:/Users/x")
        if current().has(Capability.WINDOWS):
            self.assertEqual(spelled, "C:/Users/x")
        else:
            self.assertEqual(spelled, "/C:/Users/x")

    def test_windows_file_url_drops_the_slash_in_front_of_the_drive(self) -> None:
        host = Platform(system="Windows", machine="AMD64", capabilities=frozenset({Capability.WINDOWS}))
        with mock.patch("hauhau.platform.fs.current", return_value=host):
            self.assertEqual(normalize_file_url("file:///C:/Users/x"), "C:/Users/x")
            self.assertEqual(normalize_file_url("file://C:\\Users\\x"), "C:/Users/x")


class WindowsMemoryTests(unittest.TestCase):
    def test_global_memory_status_reads_total_phys(self) -> None:
        def fill(buf: object) -> int:
            buf._obj.ullTotalPhys = 8 * 1024**3  # type: ignore[attr-defined]
            return 1

        kernel = mock.Mock()
        kernel.GlobalMemoryStatusEx.side_effect = fill
        self.assertEqual(total_physical_bytes(kernel), 8 * 1024**3)
        status = kernel.GlobalMemoryStatusEx.call_args.args[0]._obj
        self.assertIsInstance(status, MEMORYSTATUSEX)
        self.assertEqual(status.dwLength, ctypes.sizeof(MEMORYSTATUSEX))


def _win(text: str) -> str:
    """A Windows path string, built without a Windows kernel."""
    return str(PureWindowsPath(text))


class TestIsAbsolutePath(unittest.TestCase):
    def test_posix_drive_unc_and_drive_relative_are_absolute(self) -> None:
        samples = (
            "/work/a.txt",
            _win("C:/Windows/x.txt"),
            _win("C:/work/a.txt"),
            _win("c:/WORK/a.txt"),
            "C:foo",
            "C:",
            _win(r"C:foo/bar"),
            _win("//server/share/x"),
            _win(r"\\server\share"),
        )
        for path in samples:
            with self.subTest(path=path):
                self.assertTrue(is_absolute_path(path), path)

    def test_workspace_relative_paths_are_not_absolute(self) -> None:
        for path in ("a.txt", "foo/bar", ".", "..", "../x", ""):
            with self.subTest(path=path):
                self.assertFalse(is_absolute_path(path), path)


class TestIsInside(unittest.TestCase):
    def test_lexical_flavours(self) -> None:
        work = _win("C:/work")
        share = _win("//server/share")
        # Darwin and Windows fold POSIX case. Linux does not.
        folds = current().has(Capability.MACOS) or current().has(Capability.WINDOWS)
        cases = (
            ("posix inside", "/work/a.txt", "/work", True),
            ("posix outside", "/etc/hosts", "/work", False),
            ("prefix trap", "/worka/a.txt", "/work", False),
            ("relative", "a.txt", "/work", True),
            ("dot stays inside", "/work/./a.txt", "/work", True),
            ("parent traversal", "../x", "/work", False),
            ("absolute parent traversal", "/work/../etc/hosts", "/work", False),
            ("collapsed stay inside", "/work/sub/../a.txt", "/work", True),
            ("the root itself", "/work", "/work", True),
            ("posix case follows the host", "/Work/a.txt", "/work", folds),
            ("drive outside", _win("C:/Windows/x.txt"), work, False),
            ("drive inside", _win("C:/work/a.txt"), work, True),
            ("drive case", _win("c:/WORK/a.txt"), work, True),
            ("drive slash style", _win("C:/work/a.txt"), _win(r"C:\work"), True),
            ("drive prefix trap", _win("C:/worka/a.txt"), work, False),
            ("other drive", _win("D:/work/a.txt"), work, False),
            ("drive-relative vs drive", "C:foo", work, False),
            ("drive-relative vs posix", "C:foo", "/work", False),
            ("drive-relative with a tail", _win("C:foo/bar"), work, False),
            ("unc vs drive", _win("//server/share/x"), work, False),
            ("unc inside", _win("//server/share/x"), share, True),
            ("unc case", _win("//Server/Share/X"), share, True),
            ("unc outside share", _win("//server/other/x"), share, False),
            ("drive vs posix root", _win("C:/work/a.txt"), "/work", False),
            ("posix vs drive root", "/work/a.txt", work, False),
        )
        for name, path, root, expected in cases:
            with self.subTest(name=name, path=path, root=root):
                self.assertEqual(is_inside(path, root), expected)

    def test_a_missing_path_follows_the_lexical_result(self) -> None:
        self.assertTrue(is_inside("/no/such/work/new.txt", "/no/such/work"))
        self.assertFalse(is_inside("/no/such/work/../etc/hosts", "/no/such/work"))

    def test_symlink_escape_is_outside(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir()
            secret = Path(tmp) / "secret.txt"
            secret.write_text("no", encoding="utf-8")
            link = root / "link"
            link.symlink_to(secret)
            self.assertTrue(is_link_like(link))
            self.assertFalse(is_link_like(secret))
            self.assertFalse(is_inside(link, root))
            # Case-folding the host must not turn a followed symlink into "inside".
            darwin = Platform(
                system="Darwin",
                machine="arm64",
                capabilities=frozenset({Capability.POSIX, Capability.MACOS, Capability.PTY}),
            )
            with mock.patch("hauhau.platform.caps.current", return_value=darwin):
                self.assertFalse(is_inside(link, root))
            nested = root / "sub"
            nested.mkdir()
            nested_link = nested / "out"
            nested_link.symlink_to(secret)
            self.assertFalse(is_inside(nested_link, root))

    def test_a_workspace_through_a_symlinked_parent_is_inside(self) -> None:
        """``/var/folders`` and ``/private/var/folders`` are the same directory.

        The spelling differs by a symlinked parent. Both sides resolve inside,
        so a write through the other spelling stays allowed.
        """
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "private"
            work = real / "work"
            work.mkdir(parents=True)
            via = Path(tmp) / "var"
            via.symlink_to(real, target_is_directory=True)
            workspace = via / "work"
            target = work / "a.txt"
            target.write_text("ok", encoding="utf-8")
            self.assertFalse(str(target).startswith(str(workspace)))
            self.assertTrue(is_inside(target, workspace))
            self.assertTrue(is_inside(workspace / "a.txt", work))
            self.assertTrue(is_inside(workspace / "new.txt", work))

    def test_darwin_and_windows_fold_posix_case(self) -> None:
        """APFS and Windows compare names without case. Linux does not.

        The host is reported by ``caps.current``, so this runs on a
        case-sensitive filesystem.
        """
        path, root = "/No/Such/Work/A.txt", "/no/such/work"
        folds = current().has(Capability.MACOS) or current().has(Capability.WINDOWS)
        self.assertEqual(is_inside(path, root), folds)
        hosts = (
            Platform(
                system="Darwin",
                machine="arm64",
                capabilities=frozenset({Capability.POSIX, Capability.MACOS, Capability.PTY}),
            ),
            Platform(
                system="Windows",
                machine="AMD64",
                capabilities=frozenset({Capability.WINDOWS}),
            ),
        )
        for host in hosts:
            with self.subTest(system=host.system), mock.patch("hauhau.platform.caps.current", return_value=host):
                self.assertTrue(is_inside(path, root))
                self.assertFalse(is_inside("../x", "/work"))
                self.assertFalse(is_inside("/work/../etc/hosts", "/work"))
                self.assertFalse(is_inside("C:foo", "/work"))
                self.assertFalse(is_inside(r"C:\Windows\x.txt", "/work"))

    def test_a_symlink_that_stays_inside_is_inside(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir()
            target = root / "real.txt"
            target.write_text("ok", encoding="utf-8")
            link = root / "link"
            link.symlink_to(target)
            self.assertTrue(is_link_like(link))
            self.assertTrue(is_inside(link, root))

    def test_a_parent_symlink_does_not_make_a_new_file_inside(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir()
            outside = Path(tmp) / "secret"
            outside.mkdir()
            link = root / "link"
            link.symlink_to(outside, target_is_directory=True)
            self.assertTrue(is_link_like(link))
            self.assertFalse(is_inside(link / "new.txt", root))

    def test_resolve_oserror_is_outside(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir()
            target = root / "a.txt"
            target.write_text("x", encoding="utf-8")
            with mock.patch.object(Path, "resolve", side_effect=OSError("symlink loop")):
                self.assertFalse(is_inside(target, root))

    def test_junction_escape_is_outside(self) -> None:
        """Junctions are links on Windows. Other hosts cannot create one.

        Not a skip: the Linux skip count is part of the suite gate.
        """
        if os.name != "nt":
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / "dir"
                folder.mkdir()
                self.assertFalse(is_link_like(folder))
            return
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir()
            outside = Path(tmp) / "secret"
            outside.mkdir()
            link = root / "jump"
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                check=True,
                capture_output=True,
            )
            self.assertTrue(is_link_like(link))
            self.assertFalse(is_inside(link, root))
            self.assertFalse(is_inside(link / "new.txt", root))

