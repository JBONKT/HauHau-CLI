"""Ownership of the llama-server child process.

The agent starts the server itself (with profiler-derived parameters) so that
config changes are applied to a process it owns and can restart. If a server is
already listening on the configured URL, it is reused untouched.
"""

from __future__ import annotations

import atexit
import contextlib
import os
import signal
import subprocess
import time
import urllib.parse
from pathlib import Path

from .llm import LlamaClient, LLMError
from .platform import install_exit_handlers
from .platform.fs import is_inside, is_link_like


def _slot_path(cfg) -> Path | None:
    """Where llama-server may keep KV caches on disk, or None when disabled.

    The folder lives under the data dir so it is cleaned up with the rest of the
    agent's state; a cache from a different model is useless and only wastes
    disk, so it is trimmed to the newest few files.
    """
    raw = getattr(cfg.model, "slot_save_path", "")
    if not raw:
        return None
    raw_path = Path(os.path.expanduser(raw))
    if is_link_like(raw_path):
        return None
    # The folder is trimmed below, so it must be a dedicated cache directory
    # inside the agent's own data dir - never a user directory like ~ or a
    # project folder, and never reached through a symlink or junction. A
    # mispointed or agent-edited config must not be able to delete arbitrary
    # files.
    data_root = Path(cfg.data_dir)
    if not is_inside(raw_path, data_root):
        return None
    try:
        path = raw_path.resolve()
        rel = path.relative_to(data_root.resolve())
    except (OSError, ValueError):
        return None
    # Check the components *below* the data dir on the raw path: resolve() has
    # already flattened any symlink, so testing the resolved path proved
    # nothing. Stop at the data dir, because "~" itself may be a link (/var on
    # macOS is) and refusing that would disable the cache for everybody.
    # is_symlink() misses a junction; is_link_like does not.
    probe = data_root
    for part in rel.parts:
        probe = probe / part
        if is_link_like(probe):
            return None
    path.mkdir(parents=True, exist_ok=True)
    # Disk is cheap, but not free: a cache per model per context size adds up,
    # and a stale cache for a model that is no longer used can never be read.
    # Keep the newest few and delete the rest - only llama-server's own cache
    # files, nothing else that happens to live there.
    keep = int(getattr(cfg.model, "slot_keep", 4))
    try:
        entries = sorted(
            (item for item in path.iterdir() if item.is_file() and item.name.startswith("slot-")),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )
    except OSError:
        return path
    for stale in entries[keep:]:
        with contextlib.suppress(OSError):
            stale.unlink()
    return path


class ServerManager:
    def __init__(self, cfg, audit=None) -> None:
        self.cfg = cfg
        self.audit = audit
        self._proc: subprocess.Popen | None = None
        self._log = None  # kept so stop() can close the server.log handle
        self._observed_n_ctx: int | None = None  # what the live server reports
        self._log_path = cfg.data_dir / "logs" / "server.log"
        atexit.register(self.stop)
        self._install_signal_handlers()

    def _install_signal_handlers(self) -> None:
        """Stop the server when the CLI is killed, not only when it exits.

        atexit does not run on SIGTERM or SIGHUP, and the child is detached on
        purpose (start_new_session), so without this it would outlive the CLI and
        hold the port and the RAM. Which of those signals exist is decided in
        platform: Windows has no SIGHUP, and naming it raises.
        """
        install_exit_handlers(self._signal_stop)

    # --- helpers -------------------------------------------------------
    def client(self) -> LlamaClient:
        return LlamaClient(self.cfg.model.server_url)

    def _host_port(self) -> tuple[str, int]:
        parsed = urllib.parse.urlparse(self.cfg.model.server_url)
        try:
            port = parsed.port
        except ValueError as exc:
            raise LLMError(f"invalid port in [model] server_url {self.cfg.model.server_url!r}") from exc
        return parsed.hostname or "127.0.0.1", port or 8080

    def _spawn_args(self) -> list[str]:
        m = self.cfg.model
        host, port = self._host_port()
        args = [
            m.llama_server,
            "-m", os.path.expanduser(m.gguf),
            "-c", str(m.n_ctx),
            "-ngl", str(m.n_gpu_layers),
            "-t", str(m.n_threads),
            "--host", host,
            "--port", str(port),
        ]
        if m.cache_type_k and m.cache_type_k != "f16":
            args += ["-ctk", m.cache_type_k]
        if m.cache_type_v and m.cache_type_v != "f16":
            args += ["-ctv", m.cache_type_v]
        slot_path = _slot_path(self.cfg)
        if slot_path:
            args += ["--slot-save-path", str(slot_path)]
        args.extend(m.extra_args)
        return args

    # --- lifecycle -----------------------------------------------------
    def observe(self) -> int | None:
        """What window the answering server actually has, or None.

        ``status()`` reported ``model.n_ctx`` - the value this build *would*
        start - so a server left running from before a config change made
        ``/status`` claim 16 384 while the server refused anything past 12 288.
        """
        client = self.client()
        try:
            props = client.props()
        except Exception:  # /props is optional; a silent server is not fatal
            return self._observed_n_ctx
        settings = props.get("default_generation_settings") or {}
        value = settings.get("n_ctx") or props.get("n_ctx")
        try:
            self._observed_n_ctx = int(value)
        except (TypeError, ValueError):
            return self._observed_n_ctx
        return self._observed_n_ctx

    def _ready_client(self, client: LlamaClient, deadline: float) -> LlamaClient | None:
        """Reuse ``client`` when something is already on the port.

        Returns None when the port is free and the caller should spawn. A poll
        that uses up its own short timeout (``_health_timed_out``) is not a free
        port: keep polling until ``deadline`` and do not start a second server.
        """
        while True:
            if client.health():
                # /props is best-effort inside observe(); it must not fail startup.
                self.observe()
                return client
            # health() sets this to True only after its own socket budget runs out.
            # Any other value means the port did not accept.
            if getattr(client, "_health_timed_out", False) is not True:
                return None
            if time.monotonic() >= deadline:
                raise LLMError(
                    f"llama-server did not become healthy in {self.cfg.model.startup_timeout}s; "
                    f"see {self._log_path}"
                )
            time.sleep(0.5)

    def ensure(self) -> LlamaClient:
        client = self.client()
        deadline = time.monotonic() + self.cfg.model.startup_timeout
        ready = self._ready_client(client, deadline)
        if ready is not None:
            return ready
        if not self.cfg.model.manage_server:
            raise LLMError(
                f"no llama-server at {self.cfg.model.server_url} and manage_server is off. "
                f"Start one manually: {' '.join(self._spawn_args())}"
            )
        if not self.cfg.model.gguf:
            raise LLMError("no model configured: set [model] gguf in config.toml or $HAUHAU_GGUF")
        if not os.path.isfile(os.path.expanduser(self.cfg.model.gguf)):
            raise LLMError(f"model file not found: {self.cfg.model.gguf}")

        # A previous managed process (e.g. after a failed revive) must not be
        # orphaned: stop() terminates it and closes its log handle first.
        if self._proc is not None:
            self.stop()
        # The port may have come up while the checks above ran. Spawning then
        # would bind a second llama-server to it.
        ready = self._ready_client(client, deadline)
        if ready is not None:
            return ready
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        args = self._spawn_args()
        if self.audit:
            self.audit.log("server.start", argv=args)
        log = self._log_path.open("a", encoding="utf-8")
        log.write(f"\n=== {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} starting ===\n")
        log.flush()
        self._log = log
        try:
            self._proc = self._popen(args, log)
        except OSError as exc:
            # A missing llama-server binary must not leak the log fd or escape
            # as a raw FileNotFoundError the CLI does not catch.
            log.close()
            self._log = None
            raise LLMError(
                f"could not start {args[0]!r}: {exc}. Install llama.cpp or set "
                f"[model] llama_server to an absolute path."
            ) from exc

        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                # A half-started server must not survive the error path: the CLI
                # exits, so nobody would ever stop the process.
                code = self._proc.returncode
                self.stop()
                raise LLMError(f"llama-server exited with code {code}; see {self._log_path}")
            if client.health():
                self.observe()
                return client
            # A poll that times out is "not yet", same as connection refused
            # while the child is still binding. Keep the one process we started.
            time.sleep(0.5)
        self.stop()
        raise LLMError(
            f"llama-server did not become healthy in {self.cfg.model.startup_timeout}s; see {self._log_path}"
        )

    def _popen(self, args: list[str], log) -> subprocess.Popen:
        """Start the server in its own session.

        Without ``start_new_session`` the child sits in the terminal's foreground
        process group, so Ctrl-C during a long answer killed the model server and
        every later turn failed with "Connection refused".
        """
        return subprocess.Popen(
            args,
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )

    def restart(self) -> LlamaClient:
        """Replace the running server, if this process started it.

        A backend started elsewhere - by a previous run, by hand, or by another
        window - cannot be restarted from here: ``stop()`` has nothing to kill
        and ``ensure()`` returns the healthy old one. Reporting that as a
        restart made ``/model`` and ``/tune`` claim the new settings were live
        while the old server kept answering.
        """
        owned = self._proc is not None and self._proc.poll() is None
        self.stop()
        if not owned and self._port_is_taken():
            raise LLMError(
                f"a llama-server Hauhau did not start is answering at "
                f"{self.cfg.model.server_url}, so it cannot be restarted from here. "
                "Restart it yourself for this to take effect, or let Hauhau own it "
                "by stopping it and running with --manage-server."
            )
        return self.ensure()

    def _port_is_taken(self) -> bool:
        """True when /health is ok, or the poll timed out after the port accepted.

        A timeout is not "nothing is listening": spawning would put a second
        llama-server on the same port.
        """
        client = self.client()
        if client.health():
            return True
        return getattr(client, "_health_timed_out", False) is True

    def _signal_stop(self, signum, _frame) -> None:
        self.stop()
        signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self._proc.wait(timeout=5)
        self._proc = None
        self._close_log()

    def _close_log(self) -> None:
        """Drop the append handle; one descriptor leaked per start otherwise."""
        if self._log is not None:
            with contextlib.suppress(OSError):
                self._log.close()
            self._log = None

    def status(self) -> dict:
        return {
            "url": self.cfg.model.server_url,
            "managed": self._proc is not None,
            "running": bool(self._proc and self._proc.poll() is None),
            "gguf": os.path.basename(os.path.expanduser(self.cfg.model.gguf)),
            "n_ctx": self._observed_n_ctx or self.cfg.model.n_ctx,
            "n_threads": self.cfg.model.n_threads,
            "n_gpu_layers": self.cfg.model.n_gpu_layers,
            "log": str(Path(self._log_path)),
        }
