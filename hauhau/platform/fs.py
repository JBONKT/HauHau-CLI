"""Filesystem helpers that differ by OS.

P0 ships ``secure_create``. ``is_inside``, ``atomic_replace`` and
``is_link_like`` belong to a later change.
"""

from __future__ import annotations

import os


def secure_create(path: str | os.PathLike[str], mode: int = 0o600) -> None:
    """Create ``path`` if needed, then close the descriptor.

    On POSIX the flags are ``O_CREAT | O_WRONLY | O_CLOEXEC`` and the mode is
    ``mode`` (still masked by the process umask, as ``os.open`` always does).
    The file is not truncated: an existing audit log or database keeps its
    bytes. Callers that need the mode to stick still ``chmod``, as they do
    today.

    Windows has no ``O_CLOEXEC``. ``O_NOINHERIT`` is the handle-inheritance
    equivalent and is set only when ``O_CLOEXEC`` is absent, so a POSIX open
    stays byte-for-byte the same flags.
    """
    flags = os.O_CREAT | os.O_WRONLY
    cloexec = getattr(os, "O_CLOEXEC", 0)
    if cloexec:
        flags |= cloexec
    else:
        noinherit = getattr(os, "O_NOINHERIT", 0)
        if noinherit:
            flags |= noinherit
    fd = os.open(os.fspath(path), flags, mode)
    os.close(fd)
