"""Filesystem helpers that differ by OS.

``secure_create`` and file-URL spelling live here. Path containment
(``is_inside``, ``is_absolute_path``, ``is_link_like``) is implemented in
``contain.py`` and re-exported.
"""

from __future__ import annotations

import os
import re
import urllib.parse

from .caps import Capability, current
from .contain import is_absolute_path, is_inside, is_link_like

__all__ = [
    "is_absolute_path",
    "is_inside",
    "is_link_like",
    "normalize_file_url",
    "secure_create",
]

_DRIVE_LETTER = re.compile(r"^/?([A-Za-z]:.*)$")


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


def normalize_file_url(url: str) -> str:
    """The filesystem path a ``file://`` argument names.

    ``file:///tmp/x`` stays ``/tmp/x`` on every OS. ``file://C:/x`` and
    ``file:///C:/x`` stay ``/C:/x`` on POSIX, which is how the tools have
    always spelled a drive letter there. On Windows both spellings are
    ``C:/x``: a leading slash in front of the drive makes pathlib build
    ``C:\\C:\\...``.
    """
    raw = url.strip()
    if raw.startswith("file://"):
        raw = urllib.parse.unquote(raw[len("file://") :])
    normalized = raw.replace("\\", "/")
    drive = _DRIVE_LETTER.match(normalized)
    if drive is not None and current().has(Capability.WINDOWS):
        return drive.group(1)
    if re.match(r"^[A-Za-z]:", normalized):
        return "/" + normalized
    return raw
