"""Process helpers that differ by OS.

P0 ships exit handlers and a thin process-group signal. A Windows job object,
``spawn_isolated`` and a threaded pipe reader are a later change: the POSIX
calls below stay the ones the suite already measures.
"""

from __future__ import annotations

import contextlib
import os
import signal
from collections.abc import Callable

# atexit does not run for these. SIGHUP is missing on Windows (naming it
# raises AttributeError). SIGBREAK is the console close signal there, and
# does not exist on POSIX, so a POSIX handler set stays SIGTERM + SIGHUP.
_EXIT_SIGNAL_NAMES = ("SIGTERM", "SIGHUP", "SIGBREAK")


def exit_signals() -> tuple[int, ...]:
    """Signals that should stop a managed child when the CLI is killed.

    Only names the platform actually has are included. Order is stable:
    SIGTERM, then SIGHUP, then SIGBREAK.
    """
    found: list[int] = []
    for name in _EXIT_SIGNAL_NAMES:
        value = getattr(signal, name, None)
        if isinstance(value, int):
            found.append(value)
    return tuple(found)


def install_exit_handlers(handler: Callable[[int, object], object]) -> None:
    """Register ``handler`` for every signal from :func:`exit_signals`.

    ``ValueError`` and ``OSError`` are suppressed: signal handlers can only
    be installed from the main thread, which is the same rule the server
    manager already lived with.
    """
    for sig in exit_signals():
        with contextlib.suppress(ValueError, OSError):
            signal.signal(sig, handler)


def kill_process_group(pid: int, sig: int) -> None:
    """Send ``sig`` to the process group of ``pid``.

    POSIX is ``os.killpg(os.getpgid(pid), sig)``, including the same
    ``OSError`` subclasses (``ProcessLookupError`` among them). Windows has
    neither call; this raises ``OSError`` so a caller that already suppresses
    it can fall through to killing the direct child. The job object that
    replaces the group lives in a later change.
    """
    getpgid = getattr(os, "getpgid", None)
    killpg = getattr(os, "killpg", None)
    if getpgid is None or killpg is None:
        raise OSError("process groups are not available on this platform")
    killpg(getpgid(pid), sig)
