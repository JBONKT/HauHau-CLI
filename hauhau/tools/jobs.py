"""A checklist that lives on disk, so a long task does not have to fit in the prompt.

The model does one step, writes the result here, and asks for the next step.
The raw page or the whole plan stays in the file. The next call only sees the
open step and a short tail of the notes.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .args import text
from .base import Tool, ToolResult, fail, ok

_NOTE_CHARS = 600
_TAIL_CHARS = 1500
_MAX_NOTES = 40


def _root(cfg) -> Path:
    return Path(cfg.data_dir).expanduser() / "jobs"


def _path(cfg) -> Path:
    return _root(cfg) / "current.json"


def _load(cfg) -> dict | None:
    path = _path(cfg)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("steps"), list):
        return None
    return data


def _save(cfg, data: dict) -> None:
    root = _root(cfg)
    root.mkdir(parents=True, exist_ok=True)
    _path(cfg).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


_MARKER = re.compile(r"^(?:[-*]|\d+[.)])\s+")


def _steps(raw: str) -> list[dict]:
    steps = []
    for line in raw.splitlines():
        # Only a list marker. lstrip of every digit turned "340 Nm" into "Nm".
        item = _MARKER.sub("", line.strip()).strip()
        if item:
            steps.append({"text": item, "done": False})
    return steps


def _open_index(data: dict) -> int | None:
    for index, step in enumerate(data["steps"]):
        if not step.get("done"):
            return index
    return None


def _tail(data: dict) -> str:
    notes = [str(note) for note in data.get("notes") or [] if str(note).strip()]
    if not notes:
        return ""
    body = "\n".join(notes)
    if len(body) <= _TAIL_CHARS:
        return body
    return body[-_TAIL_CHARS:]


def _render_next(data: dict) -> str:
    index = _open_index(data)
    total = len(data["steps"])
    done = sum(1 for step in data["steps"] if step.get("done"))
    title = data.get("title") or "job"
    if index is None:
        lines = [f"{title}: all {total} steps are done. Answer from the notes. Do not start the work again."]
    else:
        lines = [
            f"{title}: step {index + 1} of {total} ({done} done).",
            data["steps"][index]["text"],
            "Do this step only. Then job finish with the result.",
        ]
    tail = _tail(data)
    if tail:
        lines.append("Notes so far:")
        lines.append(tail)
    return "\n".join(lines)


def build(cfg, audit) -> list[Tool]:
    def job(args: dict) -> ToolResult:
        action = text(args, "action", required=True).strip().lower()
        if action == "start":
            steps = _steps(text(args, "steps", required=True))
            if not steps:
                return fail("job: steps is one line per step")
            previous = _load(cfg)
            if previous and _open_index(previous) is not None:
                stamp = time.strftime("%Y%m%d-%H%M%S")
                archive = _root(cfg) / f"archive-{stamp}.json"
                _root(cfg).mkdir(parents=True, exist_ok=True)
                archive.write_text(json.dumps(previous, ensure_ascii=False, indent=2), encoding="utf-8")
            data = {
                "title": text(args, "title").strip() or "job",
                "steps": steps,
                "notes": [],
                "created": time.time(),
            }
            _save(cfg, data)
            if audit:
                audit.log("job", action="start", steps=len(steps))
            return ok(f"Started {data['title']} with {len(steps)} steps.\n" + _render_next(data))
        data = _load(cfg)
        if data is None:
            return fail("job: no current job. job start with a title and one step per line.")
        if action == "status" or action == "next":
            return ok(_render_next(data))
        if action == "finish":
            note = " ".join(text(args, "text").split())
            if note:
                notes = list(data.get("notes") or [])
                notes.append(note[:_NOTE_CHARS])
                data["notes"] = notes[-_MAX_NOTES:]
            index = _open_index(data)
            if index is not None:
                data["steps"][index]["done"] = True
            _save(cfg, data)
            return ok(_render_next(data))
        return fail("job: action is start, finish, next, or status")

    return [
        Tool(
            name="job",
            description=(
                "Keep a long task on disk and do it one step at a time. Only when Johan asked for "
                "research or a checklist. Not for a story, a joke, or one answer. "
                "start takes title and steps (one step per line). Then finish with the result "
                "of that step; it stores the note, closes the step, and returns the next one. "
                "Not for a single lookup."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "description": "start, finish, next, or status"},
                    "title": {"type": "string"},
                    "steps": {"type": "string", "description": "One step per line"},
                    "text": {"type": "string", "description": "The result of the step, for action=finish"},
                },
                "required": ["action"],
            },
            fn=job,
        )
    ]
