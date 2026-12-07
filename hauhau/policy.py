"""Which actions need a human before they happen.

Blast radius is a property of the action, not of the model's confidence: writing
a file inside the workspace is undoable (it is snapshotted first), while
``git push``, ``rm -rf`` and ``sudo`` are not. ``--yolo`` is allowed to mean "do
not ask about ordinary work"; it is not allowed to mean "publish or destroy
without asking", because that is the class of mistake nobody can undo.
"""

from __future__ import annotations

import re

from .platform.fs import is_inside

# Commands whose damage outlives the session. Matched on the whole command line,
# because "rm -rf build" and "rm -rf ~" differ by one word and only one of them
# can be repaired from a snapshot.
# Long options count: ``rm --recursive --force ~`` deletes the same home as
# ``rm -rf ~``, and the first spelling slipped past a pattern that only accepted
# ``-[a-zA-Z]``. Global options count too: ``git -C /repo push`` pushes.
_IRREVERSIBLE: tuple[tuple[str, str], ...] = (
    (
        r"\brm\s+(-[a-zA-Z-]*(?:[rf]|recursive|force)[a-zA-Z-]*\s+)+(/|~|\$HOME)/?(\s|$|\*)",
        "deletes a home or root path",
    ),
    (r"\brm\s+-[a-zA-Z-]*r[a-zA-Z-]*\s", "recursive delete"),
    (r"\brm\s+--recursive\b", "recursive delete"),
    (r"\bgit\s+(?:-[Cc]\s+\S+\s+)*push\b", "publishes commits to a remote"),
    (r"\bgit\s+(?:-[Cc]\s+\S+\s+)*reset\s+--hard\b", "discards uncommitted work"),
    (r"\bgit\s+(?:-[Cc]\s+\S+\s+)*clean\s+-[a-zA-Z]*[fd]", "deletes untracked files"),
    (r"\bgit\s+(?:-[Cc]\s+\S+\s+)*stash\s+(drop|clear)\b", "discards stashed work"),
    (r"\bfind\b[^|]*\s-delete\b", "deletes every file it finds"),
    (r"\bdd\s+[^|]*of=/dev/", "overwrites a device"),
    (r"\bmkfs", "formats a filesystem"),
    (r"\bsudo\b", "runs as root"),
    (r"\bkill(all)?\s+-9\b", "kills processes without warning"),
    (r"\blaunchctl\s+(unload|bootout|disable)\b", "stops a system service"),
    (r"\bshutdown\b|\breboot\b", "takes the machine down"),
    (r"\bchmod\s+-R\s+000\b", "removes every permission"),
    (r">\s*/dev/(disk|sda|nvme)", "writes to a raw device"),
)


def _segments(command: str) -> list[str]:
    """The statements a command line runs, in order.

    Matched per statement for the same reason the denylist is: ``echo "git push
    is what I would run"`` runs ``echo``, and refusing it because the words
    appear inside a quoted message taught the agent to stop quoting.
    """
    return [part.strip() for part in re.split(r"&&|\|\||;|\|", command or "") if part.strip()]


_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")


def irreversible_reason(command: str) -> str:
    """Why this command must be confirmed even in an auto-run session, or "".

    Quoted text is dropped before matching: ``echo "git push is what I would
    run"`` runs ``echo``. The cost is that ``bash -c "git push"`` is not caught -
    a command nested in quotes is a deliberate act, and the audit log has it.
    """
    for segment in _segments(command):
        bare = _QUOTED.sub(" ", segment)
        for pattern, reason in _IRREVERSIBLE:
            if re.search(pattern, bare):
                return reason
    return ""


def needs_confirmation(tool: str, args: dict, workspace: str) -> str:
    """Why this call should ask first, or "" when it may run unasked.

    Reads never ask. A write inside the workspace does not either: the previous
    version is snapshotted, so it is one ``/undo`` away from gone. A write
    outside it, or a shell command from :func:`irreversible_reason`, does.
    """
    if tool in ("read_file", "grep", "find", "list_dir"):
        return ""
    if tool in ("write_file", "edit_file"):
        path = str(args.get("path") or "")
        if not path:
            return ""
        # ``startswith("/")`` treated ``C:\...``, ``C:foo`` and ``../x`` as
        # inside. The same helper the file tool uses decides it now.
        if not is_inside(path, workspace):
            return f"writes outside the workspace ({path})"
        return ""
    if tool == "shell":
        return irreversible_reason(str(args.get("cmd") or ""))
    if tool == "ui" and str(args.get("action") or "").strip().lower() in ("press", "set"):
        # Clicking or typing in a real app (Send in Mail, delete in Finder) is
        # not undoable by a snapshot, so it always asks.
        return f"{args.get('action')} on {args.get('app')!r} (index {args.get('index')})"
    return ""
