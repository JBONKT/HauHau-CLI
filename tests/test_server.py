from __future__ import annotations

import contextlib
import os
import signal
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from io import StringIO
from pathlib import Path
from unittest import mock

from hauhau.config import Config
from hauhau.llm import LLMError
from hauhau.server import ServerManager, _slot_path
from tests.markers import requires_posix
from tests.stub_server import write_launcher


def make_cfg(root: Path) -> Config:
    cfg = Config()
    cfg.logging.data_dir = str(root / "data")
    cfg.model.gguf = str(root / "model.gguf")
    cfg.model.n_ctx = 4096
    cfg.model.n_threads = 3
    cfg.model.n_gpu_layers = 99
    return cfg


class ServerTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg = make_cfg(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()


class TestSpawnArgs(ServerTestCase):
    def test_args_include_the_configured_parameters(self) -> None:
        manager = ServerManager(self.cfg)
        args = manager._spawn_args()
        self.assertEqual(args[0], self.cfg.model.llama_server)
        self.assertIn(str(self.root / "model.gguf"), args)
        self.assertIn("4096", args)
        self.assertIn("99", args)
        self.assertIn("3", args)
        self.assertIn("--port", args)
        self.assertIn("8080", args)

    def test_host_and_port_come_from_the_url(self) -> None:
        self.cfg.model.server_url = "http://0.0.0.0:9111"
        args = ServerManager(self.cfg)._spawn_args()
        self.assertEqual(args[args.index("--host") + 1], "0.0.0.0")
        self.assertEqual(args[args.index("--port") + 1], "9111")

    def test_extra_args_are_appended(self) -> None:
        self.cfg.model.extra_args = ["--no-warmup", "--verbose"]
        args = ServerManager(self.cfg)._spawn_args()
        self.assertEqual(args[-2:], ["--no-warmup", "--verbose"])


class TestIsolation(ServerTestCase):
    def test_child_is_started_in_its_own_session(self) -> None:
        # Regression: the child shared the terminal's process group, so Ctrl-C
        # during a long answer killed the model server for the rest of the session.
        manager = ServerManager(self.cfg)
        with mock.patch.object(subprocess, "Popen") as popen:
            manager._popen(["llama-server", "-m", "x.gguf"], StringIO())
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_stdio_is_not_inherited(self) -> None:
        manager = ServerManager(self.cfg)
        with mock.patch.object(subprocess, "Popen") as popen:
            manager._popen(["llama-server"], StringIO())
        kwargs = popen.call_args.kwargs
        self.assertEqual(kwargs["stdout"].__class__.__name__, "StringIO")
        self.assertEqual(kwargs["stderr"], subprocess.STDOUT)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)


class FakeClient:
    def __init__(self, healthy: bool) -> None:
        self.healthy = healthy

    def health(self, timeout: float = 5.0) -> bool:
        return self.healthy


class TestEnsure(ServerTestCase):
    def test_existing_server_is_reused(self) -> None:
        manager = ServerManager(self.cfg)
        client = FakeClient(healthy=True)
        with mock.patch.object(manager, "client", return_value=client), \
                mock.patch.object(manager, "_popen") as popen:
            self.assertIs(manager.ensure(), client)
        popen.assert_not_called()

    def test_refuses_to_spawn_when_manage_server_is_off(self) -> None:
        self.cfg.model.manage_server = False
        manager = ServerManager(self.cfg)
        with (
            mock.patch.object(manager, "client", return_value=FakeClient(healthy=False)),
            self.assertRaises(LLMError) as ctx,
        ):
            manager.ensure()
        self.assertIn("manage_server is off", str(ctx.exception))
        self.assertIn("llama-server", str(ctx.exception), "must show how to start one")

    def test_refuses_when_no_model_is_configured(self) -> None:
        self.cfg.model.gguf = ""
        manager = ServerManager(self.cfg)
        with (
            mock.patch.object(manager, "client", return_value=FakeClient(healthy=False)),
            self.assertRaises(LLMError) as ctx,
        ):
            manager.ensure()
        self.assertIn("no model configured", str(ctx.exception))

    def test_refuses_when_the_model_file_is_missing(self) -> None:
        manager = ServerManager(self.cfg)
        with (
            mock.patch.object(manager, "client", return_value=FakeClient(healthy=False)),
            self.assertRaises(LLMError) as ctx,
        ):
            manager.ensure()
        self.assertIn("model file not found", str(ctx.exception))

    def test_reports_a_child_that_died_during_startup(self) -> None:
        (self.root / "model.gguf").write_text("stub")
        manager = ServerManager(self.cfg)
        dead = mock.Mock()
        dead.poll.return_value = 3
        dead.returncode = 3
        with mock.patch.object(manager, "client", return_value=FakeClient(healthy=False)), \
                mock.patch.object(manager, "_popen", return_value=dead), self.assertRaises(LLMError) as ctx:
            manager.ensure()
        self.assertIn("exited with code 3", str(ctx.exception))
        self.assertIn("server.log", str(ctx.exception))


@requires_posix
class TestFailedStartupLeavesNothingBehind(ServerTestCase):
    def _stub_server(self, name: str = "stub-server") -> tuple[Path, Path]:
        """A fake llama-server that records its pid and then blocks.

        The launcher is this interpreter, not a ``#!/bin/sh`` script and not
        ``python3`` on PATH. The server manager execs that one argv[0].
        """
        pidfile = self.root / f"{name}.pid"
        script = write_launcher(self.root / name, pidfile=pidfile)
        return script, pidfile

    def test_failed_startup_kills_the_child_it_spawned(self) -> None:
        # The CLI exits on a startup error, so an unkilled child is an orphan.
        script, pidfile = self._stub_server()
        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.llama_server = str(script)
        self.cfg.model.startup_timeout = 1.0
        manager = ServerManager(self.cfg)
        with mock.patch.object(manager, "client", return_value=FakeClient(healthy=False)), \
                self.assertRaises(LLMError) as ctx:
            manager.ensure()
        self.assertIn("did not become healthy", str(ctx.exception))
        pid = int(pidfile.read_text().strip())
        with self.assertRaises(OSError, msg=f"orphan llama-server survived startup failure (pid {pid})"):
            os.kill(pid, 0)

    def test_stop_closes_the_log_handle(self) -> None:
        script, _ = self._stub_server("stub-server-2")
        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.llama_server = str(script)
        manager = ServerManager(self.cfg)
        # Unhealthy before the spawn (so ensure() actually starts one), healthy after.
        # The first probe asks "is anything already up?"; the second is the last
        # look immediately before popen. Both are down, then the child answers.
        probe = mock.MagicMock()
        probe.health.side_effect = [False, False, True]
        probe.chat.return_value = "unused"
        with mock.patch.object(manager, "client", return_value=probe):
            manager.ensure()
        handle = manager._log
        self.assertIsNotNone(handle)
        manager.stop()
        self.assertIsNone(manager._log)
        self.assertTrue(handle.closed, "server.log handle leaked")


class TestStop(ServerTestCase):
    def test_stop_terminates_a_running_child(self) -> None:
        manager = ServerManager(self.cfg)
        proc = mock.Mock()
        proc.poll.return_value = None
        manager._proc = proc
        manager.stop()
        proc.terminate.assert_called_once()
        self.assertIsNone(manager._proc)

    def test_stop_escalates_when_the_child_ignores_sigterm(self) -> None:
        manager = ServerManager(self.cfg)
        proc = mock.Mock()
        proc.poll.return_value = None
        proc.wait.side_effect = subprocess.TimeoutExpired("llama-server", 10)
        manager._proc = proc
        manager.stop()
        proc.kill.assert_called_once()

    def test_stop_is_safe_without_a_child(self) -> None:
        ServerManager(self.cfg).stop()

    def test_status_reports_an_external_server(self) -> None:
        status = ServerManager(self.cfg).status()
        self.assertFalse(status["managed"])
        self.assertFalse(status["running"])
        self.assertEqual(status["url"], self.cfg.model.server_url)

class TestRestart(ServerTestCase):
    """A backend Hauhau did not start cannot be restarted - say so."""

    def test_a_foreign_healthy_backend_makes_restart_fail_loudly(self) -> None:
        manager = ServerManager(self.cfg)
        with mock.patch.object(manager, "client", return_value=FakeClient(healthy=True)), \
                self.assertRaises(LLMError) as caught:
            manager.restart()
        self.assertIn("did not start", str(caught.exception))
        self.assertIn(self.cfg.model.server_url, str(caught.exception))

    def test_a_timed_out_foreign_server_is_not_replaced(self) -> None:
        # A poll that accepts and then goes silent is not a free port. Restart
        # must not popen a second llama-server onto it.
        class TimedOut:
            def health(self, timeout: float = 5.0) -> bool:
                self._health_timed_out = True
                return False

        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.startup_timeout = 0.8
        manager = ServerManager(self.cfg)
        with mock.patch.object(manager, "client", return_value=TimedOut()), \
                mock.patch.object(manager, "_popen") as popen, \
                self.assertRaises(LLMError) as caught:
            manager.restart()
        self.assertIn("did not start", str(caught.exception))
        popen.assert_not_called()

    def test_nothing_running_still_starts_a_server(self) -> None:
        manager = ServerManager(self.cfg)
        started = FakeClient(healthy=True)
        with mock.patch.object(manager, "client", return_value=FakeClient(healthy=False)), \
                mock.patch.object(manager, "ensure", return_value=started) as ensure:
            self.assertIs(manager.restart(), started)
        ensure.assert_called_once_with()

    def test_an_owned_child_is_stopped_and_replaced(self) -> None:
        manager = ServerManager(self.cfg)
        child = mock.Mock()
        child.poll.return_value = None
        manager._proc = child
        started = FakeClient(healthy=True)
        with mock.patch.object(manager, "client", return_value=started), \
                mock.patch.object(manager, "ensure", return_value=started) as ensure:
            self.assertIs(manager.restart(), started)
        child.terminate.assert_called_once()
        ensure.assert_called_once_with()



class TestSlotCache(unittest.TestCase):
    """KV caches on disk: free window at restart, bounded disk use."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg = Config()
        self.cfg.logging.data_dir = str(self.root / "data")
        # The slot cache must live inside the data dir: _slot_path trims the
        # folder, so anything outside it is refused.
        self.cfg.model.slot_save_path = str(self.root / "data" / "slots")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_disabled_means_no_folder(self) -> None:
        self.cfg.model.slot_save_path = ""
        self.assertIsNone(_slot_path(self.cfg))

    def test_path_outside_data_dir_is_refused(self) -> None:
        self.cfg.model.slot_save_path = str(self.root / "elsewhere")
        self.assertIsNone(_slot_path(self.cfg))
        self.assertFalse((self.root / "elsewhere").exists(), "a refused path must not even be created")

    def test_non_slot_files_are_never_deleted(self) -> None:
        path = _slot_path(self.cfg)
        victim = path / "important.txt"
        victim.write_text("do not delete")
        for index in range(6):
            item = path / f"slot-{index}.bin"
            item.write_bytes(b"x")
            os.utime(item, (1_600_000_000 + index, 1_600_000_000 + index))
        self.cfg.model.slot_keep = 3
        _slot_path(self.cfg)
        self.assertTrue(victim.exists())
        self.assertEqual(sorted(i.name for i in path.iterdir() if i.name.startswith("slot-")),
                         ["slot-3.bin", "slot-4.bin", "slot-5.bin"])

    def test_parent_traversal_outside_the_data_dir_is_refused(self) -> None:
        self.cfg.model.slot_save_path = str(self.root / "data" / ".." / "elsewhere")
        self.assertIsNone(_slot_path(self.cfg))
        self.assertFalse((self.root / "elsewhere").exists())

    def test_a_symlinked_folder_is_refused(self) -> None:
        """The component check used to run after resolve(), where it was dead.

        resolve() flattens a symlink, so nothing it walked could still report
        is_symlink(); the refusal never fired. Walked on the raw path now.
        """
        data = Path(self.cfg.logging.data_dir)
        data.mkdir(parents=True, exist_ok=True)
        outside = self.root / "outside"
        outside.mkdir()
        (data / "slots").symlink_to(outside)
        self.assertIsNone(_slot_path(self.cfg))

    def test_the_folder_is_created(self) -> None:
        path = _slot_path(self.cfg)
        self.assertTrue(path.is_dir())

    def test_only_the_newest_caches_are_kept(self) -> None:
        path = _slot_path(self.cfg)
        for index in range(6):
            item = path / f"slot-{index}.bin"
            item.write_bytes(b"x")
            os.utime(item, (1_600_000_000 + index, 1_600_000_000 + index))
        self.cfg.model.slot_keep = 3
        _slot_path(self.cfg)
        remaining = sorted(item.name for item in path.iterdir())
        self.assertEqual(remaining, ["slot-3.bin", "slot-4.bin", "slot-5.bin"])

    def test_the_spawn_args_carry_the_new_flags(self) -> None:
        self.cfg.model.n_ctx = 16384
        self.cfg.model.cache_type_k = "q8_0"
        self.cfg.model.cache_type_v = "q8_0"
        args = ServerManager(self.cfg, None)._spawn_args()
        self.assertIn("-ctk", args)
        self.assertIn("q8_0", args)
        self.assertIn("--slot-save-path", args)
        self.assertIn("16384", args)

    def test_f16_kv_is_not_passed(self) -> None:
        args = ServerManager(self.cfg, None)._spawn_args()
        self.assertNotIn("-ctk", args)


class TestObservedWindow(unittest.TestCase):
    """status() must report the window the live server has, not the wish."""

    def test_status_reports_the_server_window(self) -> None:
        cfg = Config()
        cfg.model.n_ctx = 16384
        manager = ServerManager(cfg, None)
        fake = mock.Mock()
        fake.props.return_value = {"default_generation_settings": {"n_ctx": 12288}}
        with mock.patch.object(manager, "client", return_value=fake):
            self.assertEqual(manager.observe(), 12288)
        self.assertEqual(manager.status()["n_ctx"], 12288)

    def test_a_silent_server_leaves_the_config_value(self) -> None:
        cfg = Config()
        cfg.model.n_ctx = 16384
        manager = ServerManager(cfg, None)
        fake = mock.Mock()
        fake.props.side_effect = LLMError("nope")
        with mock.patch.object(manager, "client", return_value=fake):
            self.assertIsNone(manager.observe())
        self.assertEqual(manager.status()["n_ctx"], 16384)

    def test_nonsense_props_are_ignored(self) -> None:
        cfg = Config()
        manager = ServerManager(cfg, None)
        fake = mock.Mock()
        fake.props.return_value = {"n_ctx": "not a number"}
        with mock.patch.object(manager, "client", return_value=fake):
            self.assertIsNone(manager.observe())


class _ScriptedHealth(threading.Thread):
    """127.0.0.1 HTTP stub. Each connection consumes the next script step.

    ``("hold",)`` accepts and stays silent until the client drops.
    ``("ok", delay)`` waits ``delay`` seconds on ``/health``, then answers
    ``{"status": "ok"}``. ``/props`` answers a fixed window so ``observe()``
    can be told apart from ``cfg.model.n_ctx``.
    """

    def __init__(self, steps: list[tuple]) -> None:
        super().__init__(daemon=True)
        self._steps = list(steps)
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(8)
        self._srv.settimeout(0.2)
        self.port = self._srv.getsockname()[1]
        self._halt = threading.Event()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def close(self) -> None:
        self._halt.set()
        with contextlib.suppress(OSError):
            self._srv.close()
        self.join(timeout=2)

    def run(self) -> None:
        while not self._halt.is_set():
            try:
                conn, _ = self._srv.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            step = self._steps.pop(0) if self._steps else ("ok", 0.0)
            try:
                self._handle(conn, step)
            finally:
                with contextlib.suppress(OSError):
                    conn.close()

    def _handle(self, conn: socket.socket, step: tuple) -> None:
        if step[0] == "hold":
            conn.settimeout(0.2)
            while not self._halt.is_set():
                try:
                    data = conn.recv(4096)
                except TimeoutError:
                    continue
                except OSError:
                    return
                if not data:
                    return
            return
        delay = float(step[1]) if len(step) > 1 else 0.0
        conn.settimeout(1.0)
        try:
            request = conn.recv(4096)
        except TimeoutError:
            request = b""
        except OSError:
            return
        path = b""
        bits = request.split(b"\r\n", 1)[0].split()
        if len(bits) >= 2:
            path = bits[1]
        if path == b"/health" and delay:
            end = time.monotonic() + delay
            while time.monotonic() < end:
                if self._halt.is_set():
                    return
                time.sleep(0.05)
        body = (
            b'{"default_generation_settings":{"n_ctx":12288}}'
            if path == b"/props"
            else b'{"status":"ok"}'
        )
        raw = (
            b"HTTP/1.0 200 OK\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: " + str(len(body)).encode("ascii") + b"\r\n"
            b"Connection: close\r\n\r\n" + body
        )
        try:
            conn.sendall(raw)
        except OSError:
            return


class TestStartupHealth(ServerTestCase):
    """A slow or stuck /health must not start a second llama-server."""

    def _alive_child(self) -> mock.Mock:
        proc = mock.Mock()
        proc.poll.return_value = None
        return proc

    def test_health_timeout_argument_stays_optional(self) -> None:
        self.assertTrue(FakeClient(True).health())
        self.assertFalse(FakeClient(False).health(timeout=5))

    def test_reusing_a_healthy_server_observes_its_window(self) -> None:
        self.cfg.model.n_ctx = 4096
        manager = ServerManager(self.cfg)
        probe = mock.Mock()
        probe.health.return_value = True
        probe.props.return_value = {"default_generation_settings": {"n_ctx": 12288}}
        with mock.patch.object(manager, "client", return_value=probe), \
                mock.patch.object(manager, "_popen") as popen:
            self.assertIs(manager.ensure(), probe)
        popen.assert_not_called()
        probe.health.assert_called_with()
        self.assertEqual(manager.status()["n_ctx"], 12288)

    def test_a_spawned_server_is_observed(self) -> None:
        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.n_ctx = 4096
        manager = ServerManager(self.cfg)
        probe = mock.Mock()
        # Down, still down on the pre-spawn recheck, then the child answers.
        probe.health.side_effect = [False, False, True]
        probe.props.return_value = {"default_generation_settings": {"n_ctx": 12288}}
        try:
            with mock.patch.object(manager, "client", return_value=probe), \
                    mock.patch.object(manager, "_popen", return_value=self._alive_child()) as popen:
                self.assertIs(manager.ensure(), probe)
            popen.assert_called_once()
            self.assertEqual(manager.status()["n_ctx"], 12288)
        finally:
            # Windows will not delete server.log while this process still has it open.
            manager.stop()

    def test_a_props_failure_after_spawn_does_not_fail_startup(self) -> None:
        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.n_ctx = 4096
        manager = ServerManager(self.cfg)
        probe = mock.Mock()
        probe.health.side_effect = [False, False, True]
        probe.props.side_effect = LLMError("no /props")
        try:
            with mock.patch.object(manager, "client", return_value=probe), \
                    mock.patch.object(manager, "_popen", return_value=self._alive_child()):
                self.assertIs(manager.ensure(), probe)
            self.assertTrue(probe.props.called)
            self.assertEqual(manager.status()["n_ctx"], 4096)
        finally:
            manager.stop()

    def test_a_server_that_appears_before_spawn_is_reused(self) -> None:
        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.n_ctx = 4096
        manager = ServerManager(self.cfg)
        probe = mock.Mock()
        probe.health.side_effect = [False, True]
        probe.props.return_value = {"default_generation_settings": {"n_ctx": 7000}}
        with mock.patch.object(manager, "client", return_value=probe), \
                mock.patch.object(manager, "_popen", return_value=self._alive_child()) as popen:
            self.assertIs(manager.ensure(), probe)
        popen.assert_not_called()
        self.assertEqual(manager.status()["n_ctx"], 7000)

    def test_a_timed_out_poll_is_not_a_free_port(self) -> None:
        # Instant stand-in for a socket that accepted and then stayed silent.
        # ensure() must keep polling until startup_timeout and must not popen.
        class TimedOut:
            def health(self, timeout: float = 5.0) -> bool:
                self._health_timed_out = True
                return False

        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.startup_timeout = 0.8
        manager = ServerManager(self.cfg)
        started = time.monotonic()
        with mock.patch.object(manager, "client", return_value=TimedOut()), \
                mock.patch.object(manager, "_popen", return_value=self._alive_child()) as popen, \
                self.assertRaises(LLMError) as caught:
            manager.ensure()
        self.assertIn("did not become healthy", str(caught.exception))
        popen.assert_not_called()
        self.assertLess(time.monotonic() - started, 4.0)

    def test_a_timed_out_poll_then_ok_does_not_spawn(self) -> None:
        server = _ScriptedHealth([("hold",), ("ok", 0.0)])
        server.start()
        self.addCleanup(server.close)
        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.server_url = server.url
        self.cfg.model.n_ctx = 4096
        self.cfg.model.startup_timeout = 20
        manager = ServerManager(self.cfg)
        started = time.monotonic()
        with mock.patch.object(manager, "_popen", return_value=self._alive_child()) as popen:
            client = manager.ensure()
        elapsed = time.monotonic() - started
        popen.assert_not_called()
        self.assertEqual(client.base_url, server.url)
        self.assertEqual(manager.status()["n_ctx"], 12288)
        self.assertGreater(elapsed, 4.0)
        self.assertLess(elapsed, 15.0)

    def test_a_slow_health_within_five_seconds_does_not_spawn(self) -> None:
        # 3s is past a 2s budget (false "not ready") and inside the 5s poll.
        server = _ScriptedHealth([("ok", 3.0)])
        server.start()
        self.addCleanup(server.close)
        (self.root / "model.gguf").write_text("stub")
        self.cfg.model.server_url = server.url
        self.cfg.model.n_ctx = 4096
        self.cfg.model.startup_timeout = 8
        manager = ServerManager(self.cfg)
        started = time.monotonic()
        with mock.patch.object(manager, "_popen", return_value=self._alive_child()) as popen:
            manager.ensure()
        elapsed = time.monotonic() - started
        popen.assert_not_called()
        self.assertEqual(manager.status()["n_ctx"], 12288)
        self.assertGreater(elapsed, 2.5)
        self.assertLess(elapsed, 7.0)


if __name__ == "__main__":
    unittest.main()


@requires_posix
class TestSignalHandlers(unittest.TestCase):
    """A killed CLI must not leave llama-server holding the port and the RAM."""

    def setUp(self) -> None:
        self.cfg = Config()
        self.cfg.logging.data_dir = tempfile.mkdtemp()
        self.manager = ServerManager(self.cfg, None)
        self.saved = {
            signal.SIGTERM: signal.getsignal(signal.SIGTERM),
            signal.SIGHUP: signal.getsignal(signal.SIGHUP),
        }

    def tearDown(self) -> None:
        for sig, handler in self.saved.items():
            signal.signal(sig, handler)

    def test_sigterm_and_sighup_are_installed(self) -> None:
        self.manager._install_signal_handlers()
        for sig in (signal.SIGTERM, signal.SIGHUP):
            handler = signal.getsignal(sig)
            # A bound method is recreated on each attribute lookup, so compare
            # what it is bound to rather than the object.
            self.assertEqual(getattr(handler, "__self__", None), self.manager, sig)
            self.assertEqual(getattr(handler, "__func__", None), ServerManager._signal_stop, sig)

    def test_the_handler_stops_the_server_then_re_raises(self) -> None:
        stopped: list[bool] = []
        with (
            mock.patch.object(self.manager, "stop", side_effect=lambda: stopped.append(True)),
            mock.patch("os.kill"),
            mock.patch("signal.signal"),
        ):
            self.manager._signal_stop(signal.SIGTERM, None)
        self.assertEqual(stopped, [True])

