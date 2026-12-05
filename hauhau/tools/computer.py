"""Mouse and keyboard on the Mac in front of the user.

One call is one action. Nothing records keys in the background. System Events
needs Accessibility for the terminal that runs hauhau, or macOS returns a
permission error and the call fails in the open.
"""

from __future__ import annotations

import ctypes
import subprocess

from .args import integer, text
from .base import Tool, ToolResult, fail, ok

_TYPE_LIMIT = 2000
_SEE_LIMIT = 25

_KEYS = {
    "return": 36,
    "enter": 36,
    "tab": 48,
    "escape": 53,
    "esc": 53,
    "space": 49,
    "delete": 51,
    "backspace": 51,
    "up": 126,
    "down": 125,
    "left": 123,
    "right": 124,
}

_MODIFIERS = {
    "cmd": "command",
    "command": "command",
    "opt": "option",
    "option": "option",
    "alt": "option",
    "shift": "shift",
    "ctrl": "control",
    "control": "control",
}

_SEE = r'''
tell application "System Events"
  set p to first process whose frontmost is true
  set pname to name of p
  set wname to ""
  try
    set wname to name of front window of p
  end try
  set out to pname & " | " & wname & linefeed
  set n to 0
  try
    set elems to UI elements of front window of p
    repeat with e in elems
      if n ≥ 25 then exit repeat
      set n to n + 1
      set r to ""
      try
        set r to role of e
      end try
      set t to ""
      try
        set t to title of e
      end try
      if t is "" then
        try
          set t to name of e
        end try
      end if
      set where to ""
      try
        set pos to position of e
        set sz to size of e
        set cx to (item 1 of pos) + ((item 1 of sz) / 2)
        set cy to (item 2 of pos) + ((item 2 of sz) / 2)
        set where to " @ " & (cx as integer) & "," & (cy as integer)
      end try
      set out to out & n & ". " & r & " " & t & where & linefeed
    end repeat
  end try
  return out
end tell
'''


class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class _Size(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


class _Rect(ctypes.Structure):
    _fields_ = [("origin", _Point), ("size", _Size)]


def _framework():
    return ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")


def _screen() -> tuple[int, int]:
    # CGDisplayPixelsWide is pixels. Clicks from System Events are points, and
    # on a retina display those differ by the scale factor.
    cg = _framework()
    cg.CGMainDisplayID.restype = ctypes.c_uint32
    cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
    cg.CGDisplayBounds.restype = _Rect
    rect = cg.CGDisplayBounds(cg.CGMainDisplayID())
    return int(rect.size.width), int(rect.size.height)


def _post_mouse(kind: int, x: int, y: int, button: int) -> None:
    cg = _framework()
    cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
    cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, _Point, ctypes.c_uint32]
    cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    event = cg.CGEventCreateMouseEvent(None, kind, _Point(x, y), button)
    if not event:
        raise OSError("could not create a mouse event")
    cg.CGEventPost(0, event)
    cg.CFRelease(event)


def _move(x: int, y: int) -> None:
    _post_mouse(5, x, y, 0)


def _click(x: int, y: int, button: str, count: int) -> None:
    down, up, code = (1, 2, 0) if button != "right" else (3, 4, 1)
    for _ in range(count):
        _post_mouse(down, x, y, code)
        _post_mouse(up, x, y, code)


def _wheel(lines: int) -> None:
    cg = _framework()
    cg.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p
    cg.CGEventCreateScrollWheelEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32]
    cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    event = cg.CGEventCreateScrollWheelEvent(None, 1, 1, lines)
    if not event:
        raise OSError("could not create a scroll event")
    cg.CGEventPost(0, event)
    cg.CFRelease(event)


def _osascript(source: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["osascript", "-e", source],
        capture_output=True,
        text=True,
        timeout=8,
        check=False,
    )
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    return proc.returncode, out if proc.returncode == 0 else err or out


def _quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _denied(message: str) -> bool:
    low = message.lower()
    return "not allowed" in low or "1002" in low or "-1743" in low or "accessibility" in low


def _permission(message: str) -> ToolResult:
    if _denied(message):
        return fail(
            "computer: macOS blocked this. Allow Accessibility for the terminal that runs "
            "hauhau (System Settings → Privacy & Security → Accessibility), then retry."
        )
    return fail(f"computer: {message}")


def _on_screen(x: int, y: int) -> ToolResult | None:
    width, height = _screen()
    if width <= 0 or height <= 0:
        return None
    if x < 0 or y < 0 or x >= width or y >= height:
        return fail(f"computer: {x},{y} is outside the screen ({width}x{height})")
    return None


def _see() -> ToolResult:
    code, body = _osascript(_SEE)
    if code != 0:
        return _permission(body or "could not read the front window")
    text_out = body.strip() or "front window had no readable elements"
    lines = text_out.splitlines()
    if len(lines) > _SEE_LIMIT + 1:
        text_out = "\n".join(lines[: _SEE_LIMIT + 1])
    return ok(text_out)


def _type(value: str) -> ToolResult:
    if not value:
        return fail("computer: type needs text")
    if len(value) > _TYPE_LIMIT:
        return fail(f"computer: text is {len(value)} chars; the cap is {_TYPE_LIMIT}")
    # A raw newline would close the AppleScript string.
    value = value.replace("\r", " ").replace("\n", " ")
    code, body = _osascript(f'tell application "System Events" to keystroke "{_quote(value)}"')
    if code != 0:
        return _permission(body or "could not type")
    return ok(f"typed {len(value)} chars into the front app")


def _key(spec: str) -> ToolResult:
    parts = [part.strip().lower() for part in spec.replace("+", " ").split() if part.strip()]
    if not parts:
        return fail("computer: key needs a name, for example return or cmd+c")
    mods = [_MODIFIERS[part] for part in parts if part in _MODIFIERS]
    names = [part for part in parts if part not in _MODIFIERS]
    if len(names) != 1:
        return fail("computer: key takes modifiers plus one key, for example cmd+c")
    name = names[0]
    using = ""
    if mods:
        using = " using {" + ", ".join(f"{mod} down" for mod in mods) + "}"
    if name in _KEYS:
        script = f'tell application "System Events" to key code {_KEYS[name]}{using}'
    elif len(name) == 1:
        script = f'tell application "System Events" to keystroke "{_quote(name)}"{using}'
    else:
        known = ", ".join(sorted(set(_KEYS)))
        return fail(f"computer: unknown key {name!r}. Known: {known}, or one character.")
    code, body = _osascript(script)
    if code != 0:
        return _permission(body or "could not press the key")
    return ok(f"pressed {spec}")


def build(cfg, audit) -> list[Tool]:
    del cfg

    def computer(args: dict) -> ToolResult:
        action = text(args, "action", required=True).strip().lower()
        try:
            if action == "see":
                result = _see()
            elif action == "type":
                result = _type(text(args, "text"))
            elif action == "key":
                result = _key(text(args, "text"))
            elif action in ("move", "click"):
                x = integer(args, "x", -1)
                y = integer(args, "y", -1)
                if x < 0 or y < 0:
                    return fail(f"computer: {action} needs x and y")
                off = _on_screen(x, y)
                if off is not None:
                    return off
                if action == "move":
                    _move(x, y)
                    result = ok(f"moved to {x},{y}")
                else:
                    button = text(args, "button", "left").strip().lower() or "left"
                    if button not in ("left", "right"):
                        return fail("computer: button is left or right")
                    count = integer(args, "count", 1, minimum=1, maximum=2)
                    _click(x, y, button, count)
                    result = ok(f"clicked {button} at {x},{y}" + (" twice" if count == 2 else ""))
            elif action == "scroll":
                lines = integer(args, "lines", -3)
                # Missing coordinates used to move the pointer to 0,0 first.
                if "x" in args or "y" in args:
                    x = integer(args, "x", 0, minimum=0)
                    y = integer(args, "y", 0, minimum=0)
                    off = _on_screen(x, y)
                    if off is not None:
                        return off
                    _move(x, y)
                _wheel(lines)
                result = ok(f"scrolled {lines} lines")
            else:
                return fail("computer: action is see, move, click, type, key, or scroll")
        except OSError as exc:
            return fail(f"computer: {exc}")
        if audit:
            audit.log("computer", action=action, ok=result.ok)
        return result

    return [
        Tool(
            name="computer",
            description=(
                "Drive the Mac in front of Johan. Only when he asks to click, type, press a key, "
                "or look at the screen. action=see lists the front window and click points. "
                "move and click take x and y. type takes text. key takes return, tab, escape, "
                "arrows, or cmd+c. scroll takes lines (negative is up). Do not use this to look "
                "up files or facts."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "description": "see, move, click, type, key, or scroll"},
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "text": {"type": "string"},
                    "button": {"type": "string", "description": "left or right"},
                    "count": {"type": "integer", "description": "1 or 2"},
                    "lines": {"type": "integer", "description": "scroll lines, negative is up"},
                },
                "required": ["action"],
            },
            fn=computer,
        )
    ]
