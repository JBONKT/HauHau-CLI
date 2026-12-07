"""OS differences live in this package.

Other modules ask for a capability or a facet. They do not read
``sys.platform``, ``os.name`` or ``platform.system()`` themselves.
"""

from __future__ import annotations

from .caps import Capability, Platform, current
from .fs import secure_create
from .proc import exit_signals, install_exit_handlers, kill_process_group

__all__ = [
    "Capability",
    "Platform",
    "current",
    "exit_signals",
    "install_exit_handlers",
    "kill_process_group",
    "secure_create",
]
