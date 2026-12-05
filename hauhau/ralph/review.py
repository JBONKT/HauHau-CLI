"""Accept a step, or say what has to change. Budgets match the Ralph loop."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import CLASSES

# Three fixes, then the review takes over. Five tries and the step is reported.
MAX_RETRIES = 3
MAX_ATTEMPTS = 5

_ADVICE = {
    "syntax": "fix the arguments and retry",
    "permissions": "stop, or use a path you can actually write",
    "resources": "use a smaller input or free space, then retry once",
    "data": "check the path or the row, then read it before writing",
    "tool": "use a different tool or different arguments",
    "unknown": "change approach; do not repeat this call",
}


def _advice(kind: str) -> str:
    if kind not in _ADVICE:
        return _ADVICE["unknown"]
    return _ADVICE[kind]


@dataclass(frozen=True)
class Verdict:
    accept: bool
    kind: str
    attempts: int
    note: str


def judge(kind: str, attempts: int, tool: str) -> Verdict:
    """A failed call. ``accept`` means stop retrying and report it."""
    if kind not in CLASSES:
        kind = "unknown"
    advice = _advice(kind)
    if attempts <= MAX_RETRIES:
        return Verdict(
            False,
            kind,
            attempts,
            f"ralph: {kind} ({attempts}/{MAX_ATTEMPTS}) — {advice}",
        )
    if attempts <= MAX_ATTEMPTS:
        return Verdict(
            False,
            kind,
            attempts,
            f"ralph: self-review after {attempts} {kind} failures on {tool} — stop this call and change approach",
        )
    return Verdict(
        True,
        kind,
        attempts,
        f"ralph: step budget spent on {tool} ({kind}) — report the failure",
    )
