"""What this process can do, computed once.

Callers check ``Capability.X in current().capabilities`` (or ``has``).
The raw ``sys.platform`` / ``os.name`` / ``platform.system()`` reads stay here.
"""

from __future__ import annotations

import os
import platform
import sys
from dataclasses import dataclass
from enum import Enum


class Capability(Enum):
    """Facets a later phase can turn on. P0 only fills the ones it needs."""

    POSIX = "posix"
    PTY = "pty"
    MACOS = "macos"
    WINDOWS = "windows"


@dataclass(frozen=True)
class Platform:
    """The host, as probed at startup.

    ``system`` is the same string ``platform.system()`` returns (``Darwin``,
    ``Linux``, ``Windows``), so existing profile code can keep comparing it.
    """

    system: str
    machine: str
    capabilities: frozenset[Capability]

    def has(self, capability: Capability) -> bool:
        return capability in self.capabilities


_current: Platform | None = None


def current() -> Platform:
    """The platform for this process. The probe runs on the first call."""
    global _current
    if _current is None:
        _current = _detect()
    return _current


def _detect() -> Platform:
    capabilities: set[Capability] = set()
    if os.name == "posix":
        capabilities.add(Capability.POSIX)
    if sys.platform == "darwin":
        capabilities.add(Capability.MACOS)
    if sys.platform == "win32":
        capabilities.add(Capability.WINDOWS)
    # Same predicate ``term.supported()`` used before it moved here.
    if sys.platform != "win32" and hasattr(os, "openpty"):
        capabilities.add(Capability.PTY)
    return Platform(
        system=platform.system(),
        machine=platform.machine(),
        capabilities=frozenset(capabilities),
    )
