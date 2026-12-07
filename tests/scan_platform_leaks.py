"""Fail when hauhau/ reaches outside hauhau/platform/ for OS details.

The gate covers attribute reads (``sys.platform``, ``platform.system``,
``os.name``, ``os.O_CLOEXEC``, ``signal.SIGHUP``, ``os.killpg``,
``os.getpgid``) anywhere in the package, and module-level imports of
``pty``, ``termios``, ``fcntl`` and ``resource``. An import inside a
function is allowed: ``term.py`` loads ``pty`` only when a shell starts,
because a module-level import raises ``ModuleNotFoundError`` on Windows.

``tests/`` and ``scripts/`` are out of scope. Comments and docstrings are
ignored because the scan walks the AST.
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path

ALLOWED_PREFIX = "hauhau/platform"
LEAK_ATTRS = {
    ("os", "O_CLOEXEC"),
    ("os", "killpg"),
    ("os", "getpgid"),
    ("os", "name"),
    ("signal", "SIGHUP"),
    ("sys", "platform"),
    ("platform", "system"),
}
MODULE_IMPORTS = {"pty", "termios", "fcntl", "resource"}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str


def _rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _is_allowed(rel: str) -> bool:
    return rel == ALLOWED_PREFIX or rel.startswith(ALLOWED_PREFIX + "/")


def _name_of(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return None


def _module_level_statements(nodes: list[ast.stmt]) -> list[ast.stmt]:
    """Statements that run at import time, not bodies of functions or classes."""
    found: list[ast.stmt] = []
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        found.append(node)
        nested: list[list[ast.stmt]] = []
        if isinstance(node, ast.Try):
            nested.extend([node.body, node.orelse, node.finalbody])
            nested.extend(handler.body for handler in node.handlers)
        elif isinstance(node, (ast.If, ast.With, ast.AsyncWith)):
            nested.append(node.body)
            orelse = getattr(node, "orelse", None)
            if orelse:
                nested.append(orelse)
        for body in nested:
            found.extend(_module_level_statements(body))
    return found


def _import_findings(tree: ast.AST, rel: str) -> list[Finding]:
    found: list[Finding] = []
    for node in _module_level_statements(tree.body if isinstance(tree, ast.Module) else []):
        names: list[tuple[int, str]] = []
        if isinstance(node, ast.Import):
            names = [(node.lineno, alias.name.split(".")[0]) for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [(node.lineno, node.module.split(".")[0])]
        for line, root in names:
            if root in MODULE_IMPORTS:
                found.append(Finding(rel, line, f"import {root}"))
    return found


def scan_source(source: str, rel: str) -> list[Finding]:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [Finding(rel, exc.lineno or 1, f"syntax: {exc.msg}")]
    found = _import_findings(tree, rel)
    call_funcs: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            call_funcs.add(id(node.func))
            owner = _name_of(node.func.value)
            if owner and (owner, node.func.attr) in LEAK_ATTRS:
                found.append(Finding(rel, node.func.lineno, f"{owner}.{node.func.attr}()"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and id(node) not in call_funcs:
            owner = _name_of(node.value)
            if owner and (owner, node.attr) in LEAK_ATTRS:
                found.append(Finding(rel, node.lineno, f"{owner}.{node.attr}"))
    return found


def scan_file(path: Path, root: Path) -> list[Finding]:
    return scan_source(path.read_text(encoding="utf-8"), _rel(root, path))


def scan_tree(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[tuple[str, int, str]] = set()
    base = root / "hauhau"
    if not base.is_dir():
        return findings
    for path in sorted(base.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        for item in scan_file(path, root):
            key = (item.path, item.line, item.kind)
            if key in seen:
                continue
            seen.add(key)
            findings.append(item)
    return findings


def package_leaks(findings: list[Finding]) -> list[Finding]:
    """Leaks inside hauhau/ that are not in the platform package."""
    return [
        item
        for item in findings
        if item.path.startswith("hauhau/") and not _is_allowed(item.path)
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    root = args.root.resolve()
    leaks = package_leaks(scan_tree(root))
    if not leaks:
        print(f"No platform leaks in {root / 'hauhau'}")
        return 0
    for item in leaks:
        print(f"{item.path}:{item.line}: {item.kind}")
    print(f"{len(leaks)} platform leak(s) in hauhau/", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
