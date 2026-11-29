"""Repository-wide search: regex grep and glob find, implemented without deps."""

from __future__ import annotations

import fnmatch
import os
import re
import time
from pathlib import Path

from ..util import clip_text
from .args import flag, integer, text
from .base import Tool, ToolResult, fail, ok

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", "dist", "build", ".tox"}
MAX_FILE_BYTES = 2 * 1024 * 1024
# How much of one line is matched. A match on a minified bundle line is not
# readable output, and an unbounded line is where a slow pattern costs most.
MAX_LINE_CHARS = 4000
# A repetition nested inside another - "(a+)+", "(a*)*", "(a|a)+" - is the shape
# that makes a single re.search() take minutes, and re holds the GIL for the whole
# match: a watchdog thread cannot interrupt it (measured; the process hangs
# instead of returning). So the pattern is refused before it is compiled.
_NESTED_QUANTIFIER = re.compile(r"\((?:[^()\\]|\\.)*[*+](?:[^()\\]|\\.)*\)\s*[*+{]")
_DOUBLE_QUANTIFIER = re.compile(r"(?<!\\)[*+]\s*[*+]")
_QUANTIFIED_GROUP = re.compile(r"\(([^()]*)\)\s*[*+{]")


def _is_catastrophic(pattern: str) -> bool:
    """True for the classic exponential-backtracking shapes.

    A guard, not a proof: it refuses the forms that are never what somebody
    meant and that cannot be bounded from here.
    """
    if _NESTED_QUANTIFIER.search(pattern) or _DOUBLE_QUANTIFIER.search(pattern):
        return True
    for group in _QUANTIFIED_GROUP.finditer(pattern):
        parts = [part.strip() for part in group.group(1).split("|")]
        if len(parts) > 1 and len(set(parts)) != len(parts):
            return True  # (a|a)+ : two ways to match the same text
    return False


def build(cfg, audit) -> list[Tool]:
    max_chars = cfg.tools.max_output_chars

    def grep(args: dict) -> ToolResult:
        pattern = text(args, "pattern", required=True)
        if not pattern:
            return fail("grep: 'pattern' must not be empty")
        root = Path(os.path.expanduser(text(args, "path", str(cfg.workspace))))
        if not root.is_dir():
            return fail(f"grep: not a directory: {root}")
        flags = re.IGNORECASE if flag(args, "ignore_case") else 0
        if len(pattern) > 200:
            return fail("grep: 'pattern' over 200 chars is refused (ReDoS guard)")
        try:
            regex = re.compile(pattern, flags)
        except re.error as exc:
            return fail(f"grep: bad regex: {exc}")
        if _is_catastrophic(pattern):
            return fail(
                "grep: this pattern nests one repetition inside another ('(a+)+', '(a*)*'), "
                "which can take minutes on a single line. Rewrite it without the nested "
                "group, e.g. 'a+'."
            )
        glob = text(args, "glob", "*")
        max_results = integer(args, "max_results", 60, minimum=1, maximum=500)
        timeout = float(getattr(cfg.tools, "grep_timeout", 10))
        deadline = time.monotonic() + timeout
        hits: list[str] = []
        scanned = 0
        stopped = False
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for name in filenames:
                if not fnmatch.fnmatch(name, glob):
                    continue
                if len(hits) >= max_results or time.monotonic() > deadline:
                    stopped = True
                    break
                fpath = Path(dirpath) / name
                try:
                    if fpath.stat().st_size > MAX_FILE_BYTES:
                        continue
                    with fpath.open("r", encoding="utf-8", errors="strict") as fh:
                        scanned += 1
                        for lineno, line in enumerate(fh, 1):
                            # Long lines are matched up to a cap: a match on a
                            # minified 60 KB line is not readable output anyway,
                            # and an unbounded line is where a bad pattern costs
                            # the most.
                            if regex.search(line[:MAX_LINE_CHARS]):
                                rel = fpath.relative_to(root)
                                hits.append(f"{rel}:{lineno}: {line.rstrip()[:300]}")
                                if len(hits) >= max_results:
                                    break
                            if lineno % 512 == 0 and time.monotonic() > deadline:
                                stopped = True
                                break
                except (OSError, UnicodeDecodeError):
                    continue
                if len(hits) >= max_results:
                    break
            if len(hits) >= max_results or (stopped and time.monotonic() > deadline):
                break
        timed_out = stopped and time.monotonic() > deadline and len(hits) < max_results
        audit.log("grep", pattern=str(pattern), root=str(root), hits=len(hits), scanned=scanned,
                  timed_out=timed_out)
        if not hits:
            if timed_out:
                return ok(f"grep timed out after {scanned} files; no matches for {pattern!r} under {root}")
            return ok(f"no matches for {pattern!r} under {root} ({scanned} files scanned)")
        body = clip_text("\n".join(hits), max_chars)
        if timed_out:
            body += f"\n[incomplete: stopped after {timeout:g}s; narrow the pattern or raise tools.grep_timeout]"
        return ok(body, hits=len(hits))


    def find(args: dict) -> ToolResult:
        pattern = text(args, "pattern", "*") or "*"
        root = Path(os.path.expanduser(text(args, "path", str(cfg.workspace))))
        if not root.is_dir():
            return fail(f"find: not a directory: {root}")
        max_results = integer(args, "max_results", 200, minimum=1, maximum=2000)
        found: list[str] = []
        for dirpath, dirnames, filenames in os.walk(root):
            # grep skips hidden trees; walking them here made the same search
            # return different files depending on which tool was used.
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for name in filenames + dirnames:
                if fnmatch.fnmatch(name, pattern):
                    found.append(str((Path(dirpath) / name).relative_to(root)))
                    if len(found) >= max_results:
                        break
            if len(found) >= max_results:
                break
        audit.log("find", pattern=pattern, root=str(root), hits=len(found))
        if not found:
            return ok(f"no files matching {pattern!r} under {root}")
        return ok(clip_text("\n".join(found), max_chars), hits=len(found))

    return [
        Tool(
            name="grep",
            description="Regex search across a directory tree, returning file:line matches.",
            parameters={
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "regex"},
                    "path": {"type": "string", "description": "root directory (default: workspace)"},
                    "glob": {"type": "string", "description": "filename filter, e.g. '*.py'"},
                    "ignore_case": {"type": "boolean"},
                    "max_results": {"type": "integer"},
                },
                "required": ["pattern"],
            },
            fn=grep,
        ),
        Tool(
            name="find",
            description="Find files or directories by glob pattern under a root.",
            parameters={
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "glob, e.g. '*.toml'"},
                    "path": {"type": "string"},
                    "max_results": {"type": "integer"},
                },
                "required": ["pattern"],
            },
            fn=find,
        ),
    ]
