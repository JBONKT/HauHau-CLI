"""Whether one path is inside another.

Lexical comparison uses ``PureWindowsPath`` / ``PurePosixPath``, so Linux can
judge ``C:\\...`` and ``C:foo`` without a Windows kernel. ``..``, a different
drive or UNC root, and ``C:foo`` are refused before ``resolve`` runs.

Anything else is inside when the spelling says so, or when both sides resolve
and the resolved target is still inside the resolved root. That second arm is
what keeps a workspace reached through ``/var`` (a symlink to ``/private/var``)
writable. A symlink whose target leaves the root is still outside.

POSIX paths are case-sensitive on Linux and case-insensitive on macOS and
Windows, because that is how APFS (the default) and NTFS compare names.
``os.path.normcase`` does not fold case on Darwin, so the fold comes from
``caps.current()``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from . import caps

# stat.FILE_ATTRIBUTE_REPARSE_POINT. Junctions set it; os.path.islink does not.
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400
# winnt.h IO_REPARSE_TAG_MOUNT_POINT. A directory junction, not a symlink.
_IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003


@dataclass(frozen=True)
class _Loc:
    kind: str
    key: str
    parts: tuple[str, ...]
    fold: bool


def is_absolute_path(path: str | os.PathLike[str]) -> bool:
    """True when ``path`` must not be joined onto a workspace.

    POSIX absolutes, UNC paths, drive-absolutes (``C:\\...`` and ``C:/...``)
    and drive-relatives (``C:foo``, a letter, a colon and no slash) all count.
    Drive-relatives name the current directory of that drive, which is not the
    workspace.
    """
    text = os.fspath(path)
    if text.startswith(("/", "\\\\")):
        return True
    if len(text) >= 2 and text[0].isalpha() and text[1] == ":":
        return True
    return text.startswith("\\")


def is_inside(path: str | os.PathLike[str], root: str | os.PathLike[str]) -> bool:
    """True when ``path`` is ``root`` or a descendant of it.

    ``..``, ``C:foo`` and a different drive or UNC root are outside before
    ``resolve``. Otherwise the path is inside when the spelling matches, or
    when both sides resolve to a target that is still inside the root. A
    resolved target that leaves the root (a symlink or junction escape) is
    outside. ``OSError`` from resolve fails closed.
    """
    path_s = os.path.expanduser(os.fspath(path))
    root_s = os.path.expanduser(os.fspath(root))
    if _blocked_before_resolve(path_s, root_s):
        return False
    lexical = _lexically_inside(path_s, root_s)
    state = _resolve_state(path_s, root_s)
    if state == "error":
        return False
    if state == "inside":
        return True
    if state == "foreign":
        return lexical
    return False


def is_link_like(path: str | os.PathLike[str]) -> bool:
    """True for a symlink or, on Windows, a directory junction.

    ``Path.is_symlink`` is false for junctions on older Python, and a junction
    is enough to point a slot directory or a skill file at somewhere else.
    """
    try:
        if os.path.islink(path):
            return True
    except (OSError, ValueError):
        return False
    if os.name != "nt":
        return False
    is_junction = getattr(os.path, "isjunction", None)
    if is_junction is not None:
        try:
            return bool(is_junction(path))
        except (OSError, ValueError):
            return False
    try:
        info = os.lstat(path)
    except OSError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    if (attributes & _FILE_ATTRIBUTE_REPARSE_POINT) == 0:
        return False
    return getattr(info, "st_reparse_tag", 0) == _IO_REPARSE_TAG_MOUNT_POINT


def _casefold_host() -> bool:
    """APFS (default) and Windows compare names without case. Linux does not."""
    host = caps.current()
    return host.has(caps.Capability.MACOS) or host.has(caps.Capability.WINDOWS)


def _is_windows_syntax(text: str) -> bool:
    if text.startswith(("\\\\", "//")):
        return True
    if len(text) >= 2 and text[0].isalpha() and text[1] == ":":
        return True
    return "\\" in text


def _foreign(text: str) -> bool:
    """A Windows path on a POSIX host. ``Path.resolve`` would misread it."""
    return os.name != "nt" and _is_windows_syntax(text)


def _collapse(parts: tuple[str, ...] | list[str], *, absolute: bool) -> tuple[str, ...]:
    out: list[str] = []
    for part in parts:
        if part in ("", "."):
            continue
        if part == "..":
            if out and out[-1] != "..":
                out.pop()
            elif not absolute:
                out.append("..")
            continue
        out.append(part)
    return tuple(out)


def _parse(text: str) -> _Loc:
    if _is_windows_syntax(text):
        return _parse_windows(text)
    return _parse_posix(text)


def _parse_windows(text: str) -> _Loc:
    parsed = PureWindowsPath(text)
    parts = parsed.parts
    # UNC shares a drive letter with ordinary drives (``\\server\share``).
    # It has to be recognised before the drive-absolute branch.
    if parsed.drive.startswith("\\\\"):
        return _Loc("unc", parsed.drive.casefold(), _collapse(parts[1:], absolute=True), True)
    if parsed.drive and not parsed.root:
        # ``C:foo`` is relative to the current directory *on C:*, not to root.
        return _Loc("drive_rel", parsed.drive.casefold(), _collapse(parts[1:], absolute=False), True)
    if parsed.drive and parsed.root:
        return _Loc("drive", parsed.drive.casefold(), _collapse(parts[1:], absolute=True), True)
    if parsed.root:
        return _Loc("win_root", "\\", _collapse(parts[1:], absolute=True), True)
    return _Loc("relative", "", _collapse(parts, absolute=False), True)


def _parse_posix(text: str) -> _Loc:
    parsed = PurePosixPath(text)
    fold = _casefold_host()
    if parsed.is_absolute():
        return _Loc("posix", "/", _collapse(parsed.parts[1:], absolute=True), fold)
    return _Loc("relative", "", _collapse(parsed.parts, absolute=False), fold)


def _same(left: str, right: str, *, fold: bool) -> bool:
    if fold:
        return left.casefold() == right.casefold()
    return left == right


def _prefixed(path_parts: tuple[str, ...], root_parts: tuple[str, ...], *, fold: bool) -> bool:
    if len(path_parts) < len(root_parts):
        return False
    return all(_same(got, want, fold=fold) for got, want in zip(path_parts, root_parts, strict=False))


def _lexically_inside(path_s: str, root_s: str) -> bool:
    left = _parse(path_s)
    base = _parse(root_s)
    # A drive-relative path has no workspace to join onto. A relative root is
    # not an anchor either: containment needs a drive, a UNC share or ``/``.
    if left.kind == "drive_rel" or base.kind in ("drive_rel", "relative"):
        return False
    fold = left.fold or base.fold
    if left.kind == "relative":
        parts = _collapse((*base.parts, *left.parts), absolute=True)
        return _prefixed(parts, base.parts, fold=fold)
    if left.kind != base.kind or not _same(left.key, base.key, fold=fold):
        return False
    return _prefixed(left.parts, base.parts, fold=fold)


def _has_dotdot(text: str) -> bool:
    parts = PureWindowsPath(text).parts if _is_windows_syntax(text) else PurePosixPath(text).parts
    return ".." in parts


def _roots_differ(left: _Loc, base: _Loc) -> bool:
    if left.kind != base.kind:
        return True
    return not _same(left.key, base.key, fold=True)


def _blocked_before_resolve(path_s: str, root_s: str) -> bool:
    """``..``, ``C:foo`` and a foreign root never get a resolve second chance.

    ``/var`` versus ``/private/var`` is the same POSIX root with a different
    spelling, so it is not blocked here. A drive letter against ``/work`` is.
    """
    left = _parse(path_s)
    base = _parse(root_s)
    if left.kind == "drive_rel" or base.kind in ("drive_rel", "relative"):
        return True
    if left.kind != "relative" and _roots_differ(left, base):
        return True
    return _has_dotdot(path_s) and not _lexically_inside(path_s, root_s)


def _casefold_contains(path_s: str, root_s: str) -> bool:
    left = _parse(path_s)
    base = _parse(root_s)
    if left.kind == "relative" or base.kind == "relative":
        return False
    if _roots_differ(left, base):
        return False
    return _prefixed(left.parts, base.parts, fold=True)


def _resolve_state(path_s: str, root_s: str) -> str:
    """``inside``, ``outside``, ``foreign`` (no kernel path), or ``error``."""
    if _foreign(path_s) or _foreign(root_s):
        return "foreign"
    try:
        candidate = Path(path_s) if is_absolute_path(path_s) else Path(root_s) / path_s
        resolved = candidate.resolve()
        resolved_root = Path(root_s).resolve()
    except OSError:
        return "error"
    if resolved == resolved_root or resolved.is_relative_to(resolved_root):
        return "inside"
    if _casefold_host() and _casefold_contains(str(resolved), str(resolved_root)):
        return "inside"
    return "outside"
