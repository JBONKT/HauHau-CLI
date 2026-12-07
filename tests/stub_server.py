"""Stdlib stand-in for llama-server.

The UI checks import :class:`ScreenStub` and :class:`TuiStub` and serve them
in-process. The server manager can only launch a single argv[0], so
:func:`write_launcher` writes a ``.sh`` or ``.cmd`` wrapper that execs this
file with the current interpreter (``sys.executable``), not ``python3`` from
``PATH``.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from hauhau.platform import Capability, current

# The dashboard check asserts this exact answer, including the first chunk.
ANSWER = "Disken är 11% full."


class ScreenStub(BaseHTTPRequestHandler):
    """llama-server lookalike: one shell tool call, then a plain answer."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        body = b'{"status":"ok"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        request = json.loads(self.rfile.read(length) or b"{}")
        seen_tool_result = any(m.get("role") == "tool" for m in request.get("messages", []))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()

        def emit(event: dict) -> None:
            self.wfile.write(b"data: " + json.dumps(event).encode() + b"\n\n")
            self.wfile.flush()

        if seen_tool_result:
            emit({"choices": [{"index": 0, "delta": {"content": "The shell tool printed stub-tool-ran."}}]})
            emit({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
        else:
            emit(
                {
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "c1",
                                        "type": "function",
                                        "function": {
                                            "name": "shell",
                                            "arguments": json.dumps({"cmd": "echo stub-tool-ran"}),
                                        },
                                    }
                                ]
                            },
                        }
                    ]
                }
            )
            emit({"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]})
        emit(
            {
                "choices": [],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                "timings": {"predicted_per_second": 42.0},
            }
        )
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


class TuiStub(BaseHTTPRequestHandler):
    """One shell tool call, then a short Markdown answer."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        body = b'{"status":"ok"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        request = json.loads(self.rfile.read(length) or b"{}")
        seen_tool = any(m.get("role") == "tool" for m in request.get("messages", []))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()

        def emit(event: dict) -> None:
            self.wfile.write(b"data: " + json.dumps(event).encode() + b"\n\n")
            self.wfile.flush()

        if seen_tool:
            # Three chunks, so a flush that carries only the newest one would
            # show up as a truncated answer.
            for chunk in (ANSWER[:12], ANSWER[12:] + "\n\n", "- 109 GB ledigt\n"):
                emit({"choices": [{"index": 0, "delta": {"content": chunk}}]})
                time.sleep(0.05)
            emit({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
        else:
            emit(
                {
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "c1",
                                        "type": "function",
                                        "function": {
                                            "name": "shell",
                                            "arguments": json.dumps(
                                                {"cmd": "df -h / && du -sh ~/* | sort -rh | head -3"}
                                            ),
                                        },
                                    }
                                ]
                            },
                        }
                    ]
                }
            )
            emit({"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]})
        emit(
            {
                "choices": [],
                "usage": {"prompt_tokens": 812, "completion_tokens": 46},
                "timings": {"predicted_per_second": 38.0},
            }
        )
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


def write_launcher(
    dest: Path,
    *,
    mode: str = "block",
    pidfile: Path | None = None,
    kind: str | None = None,
) -> Path:
    """Write a single-argv launcher for the server manager.

    ``kind`` is ``"sh"`` or ``"cmd"``. The default follows this process.
    The wrapper's first token is :data:`sys.executable`, quoted, so a path
    with spaces is one argument and ``PATH`` is never searched for ``python3``.
    """
    if kind is None:
        kind = "cmd" if current().has(Capability.WINDOWS) else "sh"
    if kind not in ("sh", "cmd"):
        raise ValueError(f"launcher kind must be sh or cmd, not {kind!r}")
    if mode != "block":
        raise ValueError(f"launcher mode must be block, not {mode!r}")
    if pidfile is None:
        raise ValueError("block mode needs a pidfile")

    script = Path(__file__).resolve()
    argv = [sys.executable, str(script), "block", "--pidfile", str(pidfile)]
    if kind == "sh":
        path = dest if dest.suffix == ".sh" else dest.with_suffix(".sh")
        quoted = " ".join(shlex.quote(part) for part in argv)
        path.write_text(f"#!/bin/sh\nexec {quoted} \"$@\"\n", encoding="utf-8")
        path.chmod(path.stat().st_mode | 0o755)
        return path

    path = dest if dest.suffix == ".cmd" else dest.with_suffix(".cmd")

    def cmd_quote(value: str) -> str:
        return '"' + value.replace('"', '""') + '"'

    line = " ".join(cmd_quote(part) for part in argv)
    # newline="" keeps the CRLF in the string. The default text mode would
    # translate the LF and, on Windows, turn it into CR CR LF.
    path.write_text(f"@echo off\r\n{line} %*\r\n", encoding="utf-8", newline="")
    return path


def _block(pidfile: Path) -> int:
    """Record this pid and wait. The server manager kills the process."""
    pidfile.parent.mkdir(parents=True, exist_ok=True)
    pidfile.write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(30)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stub llama-server")
    parser.add_argument("mode", choices=["block"])
    parser.add_argument("--pidfile", type=Path)
    args, _unknown = parser.parse_known_args(argv)
    if args.pidfile is None:
        parser.error("block mode needs --pidfile")
    return _block(args.pidfile)


if __name__ == "__main__":
    raise SystemExit(main())
