"""Append-only audit trail for every shell command, write and config change.

The log is a hash chain: each line commits to the one before it, so deleting or
rewriting a record breaks the chain at that point. ``verify()`` re-walks the file
and reports what no longer adds up.

The chain is keyed with HMAC over a key file that lives beside the log (0600,
created on first use). An unkeyed ``sha256`` chain only proves the file is
self-consistent: anybody who can read it can recompute every line after editing
one. With the key, a rewrite needs the key too.

Truncation cannot be seen from the file alone - a cut tail still ends in a
consistent line - so the last seq/hash is also written to ``<log>.anchor`` when
the file is closed and every ``ANCHOR_EVERY`` records. ``verify()`` reports a
truncated tail when the anchor's hash is no longer in the file.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

# How often the anchor is refreshed while the log is open. 100 records is about
# 10 ms of writing spread over a session, and it bounds what a crash can hide.
ANCHOR_EVERY = 100
HASH_CHARS = 16


class Audit:
    def __init__(self, path: Path, session_id: str, enabled: bool = True) -> None:
        self.path = path
        self.session_id = session_id
        self.enabled = enabled
        self._lock = threading.Lock()
        self._seq = 0
        self._prev_hash = ""
        self._closed = False
        self.key_path = path.with_name(path.name + ".key")
        self.anchor_path = path.with_name(path.name + ".anchor")
        self._key = self._load_key() if enabled else b""
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Created 0600 up front: open("a") made it 0644 from the default
            # umask and the chmod below arrived after the first lines were
            # already on disk, world-readable.
            os.close(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_CLOEXEC, 0o600))
            with contextlib.suppress(OSError):
                os.chmod(path.parent, 0o700)
            self._fh = path.open("a", encoding="utf-8")
            # Always, not only on creation: a pre-existing log with loose
            # permissions keeps them forever otherwise.
            os.chmod(path, 0o600)
            # Resume the chain from what is already on disk, so a truncated or
            # forged middle is visible as a hash mismatch, not silently accepted.
            if path.stat().st_size:
                with path.open("rb") as tail:
                    tail.seek(-1, os.SEEK_END)
                    ends_cleanly = tail.read(1) == b"\n"
                if not ends_cleanly:
                    # A crash mid-append leaves half a line. Appending onto it
                    # glued two records into one unparseable line and every
                    # reader then dropped both.
                    self._fh.write("\n")
                    self._fh.flush()
                broken = ""
                with path.open("r", encoding="utf-8") as old:
                    for line in old:
                        try:
                            record = json.loads(line)
                        except json.JSONDecodeError:
                            self._prev_hash = ""
                            self._seq = 0
                            broken = line.strip()[:120]
                            break
                        self._seq = int(record.get("seq") or 0)
                        self._prev_hash = str(record.get("hash") or "")
                if broken:
                    # Say it out loud. Restarting the chain silently made a
                    # truncated or forged log indistinguishable from a fresh one;
                    # this record is the seam a reader can see.
                    self.log("chain.broken", why="unparsable line while resuming", line=broken)

    def _load_key(self) -> bytes:
        """The HMAC key, created 0600 on first use and never reprinted."""
        try:
            existing = self.key_path.read_bytes()
        except FileNotFoundError:
            existing = b""
        except OSError:
            return b""
        if len(existing) >= 32:
            return existing
        key = secrets.token_bytes(32)
        with contextlib.suppress(OSError):
            os.close(os.open(self.key_path, os.O_CREAT | os.O_WRONLY | os.O_CLOEXEC, 0o600))
            with contextlib.suppress(OSError):
                os.chmod(self.key_path, 0o600)
            self.key_path.write_bytes(key)
            os.chmod(self.key_path, 0o600)
        return key

    def _digest(self, previous: str, body: str) -> str:
        """16 hex chars of HMAC(key, previous + body).

        Unkeyed sha256 made the chain self-verifying for an attacker too: editing
        a record only meant recomputing every line after it.
        """
        message = (previous + body).encode()
        if not self._key:
            return hashlib.sha256(message).hexdigest()[:HASH_CHARS]
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()[:HASH_CHARS]

    def _write_anchor(self) -> None:
        """Remember the last seq/hash outside the log, so a cut tail shows."""
        if not self.enabled or not self._prev_hash:
            return
        payload = json.dumps({"seq": self._seq, "hash": self._prev_hash, "bytes": self._size()})
        scratch = self.anchor_path.with_name(self.anchor_path.name + ".tmp")
        try:
            with contextlib.suppress(OSError):
                os.close(os.open(scratch, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600))
            scratch.write_text(payload, encoding="utf-8")
            os.chmod(scratch, 0o600)
            os.replace(scratch, self.anchor_path)
        except OSError:
            with contextlib.suppress(OSError):
                scratch.unlink()

    def _size(self) -> int:
        with contextlib.suppress(OSError):
            return self.path.stat().st_size
        return 0

    def verify(self) -> list[str]:
        """Problems with the log, oldest first; empty when it adds up.

        Checks three things: every line parses, every hash is the one this key
        produces for its record, and the anchor's last hash is still in the file
        (a tail that was cut off leaves a consistent prefix, so the file alone
        cannot tell).
        """
        if not self.enabled or not self.path.exists():
            return []
        problems: list[str] = []
        previous = ""
        seq = 0
        last_hash = ""
        lines = 0
        legacy = 0
        with contextlib.suppress(OSError), self.path.open("r", encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    problems.append(f"line {number}: not JSON")
                    continue
                lines += 1
                digest = str(record.pop("hash", ""))
                body = json.dumps(record, ensure_ascii=False, default=str, sort_keys=True)
                if not digest:
                    # Written before the chain existed at all: nothing to check.
                    legacy += 1
                    previous = digest
                    continue
                if digest != self._digest(previous, body):
                    # A record written before the key existed is self-consistent
                    # but not tamper-evident. Say so once instead of calling the
                    # user's whole history forged.
                    plain = hashlib.sha256((previous + body).encode()).hexdigest()[:HASH_CHARS]
                    if digest == plain:
                        legacy += 1
                    else:
                        problems.append(f"line {number}: hash does not match its record")
                written = record.get("seq")
                if isinstance(written, int) and written != seq + 1:
                    problems.append(f"line {number}: seq {written} after {seq}")
                seq = written if isinstance(written, int) else seq + 1
                previous = digest
                last_hash = digest
        if not lines:
            return problems
        if legacy:
            problems.append(
                f"{legacy} of {lines} records predate the keyed chain (self-consistent, "
                "not tamper-evident); rotate the log to get a fully keyed one"
            )
        anchor: dict[str, Any] = {}
        with contextlib.suppress(OSError, json.JSONDecodeError):
            anchor = json.loads(self.anchor_path.read_text(encoding="utf-8"))
        known = str(anchor.get("hash") or "")
        if known and known not in (last_hash,):
            found = False
            with contextlib.suppress(OSError), self.path.open("r", encoding="utf-8") as handle:
                found = any(known in line for line in handle)
            if not found:
                problems.append(
                    f"tail truncated: the anchor's last record ({known}) is not in the log"
                )
        return problems

    def log(self, event: str, **fields: Any) -> None:
        """Append one JSON line.

        The parameter is ``event``, not ``kind``, so callers can log their own
        ``kind=`` field: ``rag_write`` passed ``kind=`` straight into a
        parameter of the same name and crashed on every call.
        """
        if not self.enabled or self._closed or self._fh.closed:
            return
        # seq, the hash and the append are one critical section. Taking the lock
        # only around the write let two logging threads (a turn thread and the
        # signal handler that logs server.start) fork the chain: measured 91 of
        # 600 lines unverifiable at the default GIL switch interval.
        with self._lock:
            self._seq += 1
            record = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "seq": self._seq,
                "session": self.session_id,
                "event": event,
                **fields,
            }
            # Rolling hash chain: each line commits to the previous one, so
            # deleted or rewritten history breaks the chain at that point.
            body = json.dumps(record, ensure_ascii=False, default=str, sort_keys=True)
            record["hash"] = self._digest(self._prev_hash, body)
            self._prev_hash = record["hash"]
            self._fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            self._fh.flush()
            if self._seq % ANCHOR_EVERY == 0:
                self._write_anchor()

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if not self.enabled:
                return
            self._write_anchor()
            with contextlib.suppress(OSError):
                self._fh.close()

    def __enter__(self) -> Audit:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    @property
    def closed(self) -> bool:
        return not self.enabled or self._fh.closed

    def tail(self, n: int = 10) -> list[dict]:
        if not self.path.exists():
            return []
        # lines[-0:] is the whole file and a negative n slices from the front,
        # so /audit 0 printed the entire log.
        n = max(1, int(n))
        out = []
        for line in self._tail_lines(n):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def _tail_lines(self, n: int) -> list[str]:
        """The last ``n`` lines, read backwards from the end of the file.

        The log only grows, so reading it whole to show twenty lines made
        ``/audit`` slower every week. A UTF-8 character can straddle the window
        edge, which is why the chunk is decoded with ``replace``.
        """
        window = 4096
        with self.path.open("rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            while True:
                start = max(0, size - window)
                handle.seek(start)
                lines = handle.read(size - start).decode("utf-8", "replace").splitlines()
                if start > 0 and lines:
                    lines = lines[1:]  # the first line is probably cut in half
                if start == 0 or len(lines) >= n or window >= size:
                    return lines[-n:]
                window *= 4
