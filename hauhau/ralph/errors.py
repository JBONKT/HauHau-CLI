"""Classify a failed step so the next attempt changes the right thing."""

from __future__ import annotations

import json

CLASSES = ("syntax", "permissions", "resources", "data", "tool", "unknown")

_SYNTAX = ("syntax", "json", "unexpected token", "parse", "invalid argument", "bad argument", "traceback")
_PERMISSIONS = ("permission", "eacces", "operation not permitted", "not permitted", "denied")
_RESOURCES = ("no space", "disk full", "out of memory", "cannot allocate", "too many open", "resource")
_DATA = ("not found", "no such", "empty", "malformed", "schema", "missing")
_TOOL = ("unknown tool", "crashed", "not run", "timed out", "timeout")


def classify(text: str, exc: BaseException | None = None) -> str:
    """One of :data:`CLASSES`. Text is checked after the exception type."""
    if isinstance(exc, SyntaxError | json.JSONDecodeError):
        return "syntax"
    if isinstance(exc, PermissionError):
        return "permissions"
    if isinstance(exc, MemoryError):
        return "resources"
    if isinstance(exc, FileNotFoundError):
        return "data"
    if isinstance(exc, TimeoutError):
        return "tool"
    blob = (text or "").casefold()
    if any(needle in blob for needle in _SYNTAX):
        return "syntax"
    if any(needle in blob for needle in _PERMISSIONS):
        return "permissions"
    if any(needle in blob for needle in _RESOURCES):
        return "resources"
    if any(needle in blob for needle in _DATA):
        return "data"
    if any(needle in blob for needle in _TOOL):
        return "tool"
    return "unknown"
