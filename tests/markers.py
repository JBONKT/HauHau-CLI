"""Skip markers for tests that need an OS facility this process lacks.

They are ``unittest.skipUnless`` decorators, so ``python -m unittest`` (the
CI runner) and pytest both skip the test instead of failing it. The
condition is read from :func:`hauhau.platform.current`, not from
``sys.platform`` in the test module.

On Linux and macOS the POSIX and pty markers are true, so they do not add
skips. ``requires_macos`` is the one that skips on Linux, and it is only
applied to a test that already skipped there.
"""

from __future__ import annotations

import unittest

from hauhau.platform import Capability, current

_host = current()

requires_posix = unittest.skipUnless(_host.has(Capability.POSIX), "requires POSIX")
requires_pty = unittest.skipUnless(_host.has(Capability.PTY), "requires a POSIX pty")
requires_macos = unittest.skipUnless(_host.has(Capability.MACOS), "requires macOS")
requires_file_modes = unittest.skipUnless(
    _host.has(Capability.POSIX),
    "POSIX file mode bits; Windows chmod is a no-op and the directory ACL is the privacy boundary",
)
