"""The platform package: capabilities, private file create, exit signals."""

from __future__ import annotations

import ctypes
import os
import signal
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from hauhau.platform import (
    Capability,
    Platform,
    current,
    exit_signals,
    install_exit_handlers,
    secure_create,
)
from hauhau.platform.fs import normalize_file_url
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
