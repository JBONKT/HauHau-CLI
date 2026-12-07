"""Physical RAM. Windows only; Darwin and Linux stay on their own probes.

``GlobalMemoryStatusEx`` is in kernel32. No extra package.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from .caps import Capability, current


class MEMORYSTATUSEX(ctypes.Structure):
    """The Win32 ``MEMORYSTATUSEX`` layout. ``dwLength`` must be set first."""

    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def total_physical_bytes(kernel32: ctypes.CDLL | ctypes.WinDLL) -> int:
    """``ullTotalPhys`` from ``GlobalMemoryStatusEx``, or 0 when the call fails."""
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ok = kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    if not ok:
        return 0
    return int(status.ullTotalPhys)


def windows_ram_gb() -> float:
    """Total physical RAM in gigabytes, rounded to one decimal.

    Zero when this is not Windows or the call fails. Callers treat 0 as
    "could not be read" and keep the conservative context.
    """
    if not current().has(Capability.WINDOWS):
        return 0.0
    try:
        total = total_physical_bytes(ctypes.windll.kernel32)
    except (AttributeError, OSError):
        return 0.0
    if total <= 0:
        return 0.0
    return round(total / 1024**3, 1)
