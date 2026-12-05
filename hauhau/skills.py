"""Agent skills: SKILL.md directories discovered at startup, loaded on demand.

Follows the open Agent Skills convention (agentskills.io): a skill is a folder
whose entrypoint is ``SKILL.md`` - YAML frontmatter with ``name`` and
``description``, then a markdown body. Progressive disclosure keeps the resident
context tiny: only name and description enter the system prompt, the body is
returned by the ``skill`` tool when the model judges the skill relevant, and
scripts bundled in the skill folder run through the ordinary ``shell`` tool so
only their output enters the conversation.
"""

from __future__ import annotations

import difflib
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

# The resident prompt carries one line per skill, so a description copied from a
# long document must not push the conversation out of a small context window.
DESCRIPTION_CHARS = 180
# The resident index is a routing hint, not a manual: a long description reads
# like an answer to a small model, which then skips the tool call that would have
# produced the fact.
TRIGGER_CHARS = 130
# What one skill costs in the prompt, all in: name, routing words and cue. The
# line stays short on purpose. Full descriptions at ~990 tokens dropped /eval
# from 14/15 to 7/15. Eighty of these 80-character lines fit in ~2000 tokens,
# which is the ceiling the 32k context was raised to hold.
INDEX_LINE_CHARS = 80
MAX_LISTED = 80

# The sentence a description ends with - "Use when …" - is the routing cue the
# index exists for, so a clip keeps it and shortens the front instead.
_TRIGGER_MARKERS = ("use ", "använd ")


def _clip_words(text: str, limit: int) -> str:
    """``text`` cut to ``limit`` characters at a word boundary, no ellipsis."""
    text = text.rstrip(" ,;-")
    if len(text) <= limit:
        return text
    cut = text[:limit].rstrip(" ,;-")
    space = cut.rfind(" ")
    if space > 0 and len(cut) - space <= 12:
        cut = cut[:space].rstrip(" ,;-")
    return cut or text[:limit]


def _trigger_clause(line: str) -> str:
    """The trailing "Use when …" sentence of a description, or ''."""
    lowered = line.lower()
    for marker in _TRIGGER_MARKERS:
        if lowered.startswith(marker):
            return line
        index = lowered.rfind(". " + marker)
        if index != -1:
            return line[index + 2 :]
    return ""


class SkillError(ValueError):
    """A SKILL.md that cannot be used, described for the maintainer."""


@dataclass
class Skill:
    name: str
    description: str
    body: str
    path: Path  # the SKILL.md file; its folder holds any bundled scripts
    allowed_tools: tuple[str, ...] = field(default=())
    # Words that route a question to this skill without asking the model to
    # judge 27 descriptions ("dfsf", "mq250", "can-id"). Optional; a skill
    # without them is only reachable through its description, as before.
    triggers: tuple[str, ...] = field(default=())

    @property
    def folder(self) -> Path:
        return self.path.parent

    def summary(self, width: int = DESCRIPTION_CHARS) -> str:
        """One prompt line's worth of the description, cue intact.

        Clipping from the end cut "Use when …" off every built-in, which is the
        one sentence the prompt tells the model to route on: the budget goes to
        the cue and the head is shortened instead.
        """
        line = " ".join(self.description.split())
        if len(line) <= width:
            return line
        cue = _trigger_clause(line)
        head_room = 30  # the line has to say what the skill is about, too
        if cue and head_room + len(cue) >= width * 0.6:
            cue = _clip_words(cue, width - head_room)
            head = _clip_words(line[: width - len(cue) - 2], width - len(cue) - 2)
            return f"{head}… {cue}"
        return _clip_words(line, width - 1) + "…"

    def index_line(self, width: int = INDEX_LINE_CHARS) -> str:
        """The resident line: routing words first, then the cue, clipped hard.

        A description is written for a human reading `/skills`; the index only
        has to let the model connect a question to a name. Measured here: 27
        full descriptions cost ~990 prompt tokens and dropped `/eval` from 14/15
        to 7/15, because the model answered from the index instead of calling a
        tool. The triggers are the same words the router uses, so the line and
        the routing agree.
        """
        cue = _trigger_clause(" ".join(self.description.split())) or ""
        clue = ", ".join(self.triggers[:4])
        room = width - len(self.name) - 4
        if clue and cue:
            head = _clip_words(clue, max(12, room // 2))
            rest = _clip_words(cue, max(12, room - len(head) - 1))
            return f"{self.name}: {head} — {rest}".rstrip(" —")
        text = clue or cue or " ".join(self.description.split())
        clipped = _clip_words(text, room)
        return f"{self.name}: {clipped}{'' if len(clipped) >= len(text) else '…'}"


def _scalar(value: str) -> str:
    return value.strip().strip("\"'").strip()


def _frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Split ``---``-fenced frontmatter from the body.

    The spec's required fields are plain scalars, but real skills written for
    other products use ``>``/``|`` block scalars and quoted lists, and a skill
    that loads elsewhere should load here unchanged. Unknown keys are ignored
    rather than rejected.
    """
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise SkillError("SKILL.md must start with a '---' frontmatter fence")
    # A line-based scan, not a split on '---': a value or a body containing
    # '---' used to end the frontmatter early and mangle both halves.
    closing = next((i for i, line in enumerate(lines) if i > 0 and line.strip() == "---"), None)
    if closing is None:
        raise SkillError("SKILL.md frontmatter is not closed with a second '---'")
    fence_lines, body = lines[1:closing], "\n".join(lines[closing + 1 :]).strip("\n")

    meta: dict[str, str] = {}
    key = ""
    block: list[str] = []
    style = ""  # ">" folds, "|" keeps line breaks

    def flush() -> None:
        nonlocal key, block, style
        if key:
            if style == ">":
                meta[key] = " ".join(part.strip() for part in block if part.strip())
            elif style == "|":
                meta[key] = "\n".join(block)
            else:
                meta[key] = _scalar(" ".join(part.strip() for part in block))
        key, block, style = "", [], ""

    for raw in fence_lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if raw[:1] in (" ", "\t") and key:
            # A continuation line belongs to the key above it.
            block.append(stripped)
            continue
        name, sep, value = raw.partition(":")
        if not sep:
            continue
        flush()
        key = name.strip()
        value = value.strip()
        if value in (">", ">+", ">-", "|", "|+", "|-"):
            style = value[0]
        elif value:
            meta[key] = _scalar(value)
            key = ""
    flush()
    return meta, body


def _tool_list(value: str) -> tuple[str, ...]:
    """``allowed-tools`` as names: JSON, YAML or comma separated, all tolerated."""
    text = value.strip().lstrip("[").rstrip("]")
    # A YAML block list puts "- read_file" on its own line; splitting on
    # whitespace left a tool literally named "-" in the header.
    names: list[str] = []
    for part in re.split(r"[,\s]+", text):
        name = part.strip().strip("\"'").lstrip("-").strip()
        if name and name not in names:
            names.append(name)
    return tuple(names)


def _trigger_list(value: str) -> tuple[str, ...]:
    """``triggers`` as phrases: split on commas only.

    Splitting on whitespace turned the phrase "hur fungerar du" into three
    triggers, and "hur" then routed almost every Swedish question to that skill.
    """
    text = value.strip().lstrip("[").rstrip("]")
    items: list[str] = []
    for part in text.split(","):
        phrase = " ".join(part.strip().strip("\"'").split())
        if phrase and phrase not in items:
            items.append(phrase)
    return tuple(items)


def parse_skill(text: str, path: Path) -> Skill:
    meta, body = _frontmatter(text)
    name = meta.get("name", "").strip()
    description = " ".join(meta.get("description", "").split())
    if not _SLUG.match(name):
        raise SkillError(f"name {name!r} must be a lowercase slug (letters, digits, hyphens)")
    if not description:
        raise SkillError("frontmatter needs a non-empty 'description'")
    folder = path.parent.name
    if name != folder:
        raise SkillError(f"name {name!r} does not match its folder {folder!r}")
    return Skill(
        name=name,
        description=description,
        body=body,
        path=path,
        allowed_tools=_tool_list(meta.get("allowed-tools", "")),
        triggers=_trigger_list(meta.get("triggers", "")),
    )


def load_skill(skill_dir: Path) -> Skill:
    """Read one skill folder, or raise SkillError naming the problem."""
    entry = skill_dir / "SKILL.md"
    if not entry.is_file():
        raise SkillError(f"{skill_dir} has no SKILL.md")
    if entry.is_symlink():
        raise SkillError(f"{entry} is a symlink; skills must be real files")
    try:
        if entry.stat().st_size > 1_000_000:
            raise SkillError(f"{entry} is over 1 MB; a skill body is clipped when shown, not stored")
        text = entry.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SkillError(f"cannot read {entry}: {exc}") from exc
    return parse_skill(text, entry)


def builtin_dir() -> Path:
    """Skills shipped inside the package, below any user skill of the same name."""
    return Path(__file__).resolve().parent / "builtin_skills"


def skill_dirs(cfg) -> list[Path]:
    """Where to look, highest priority first: extra dirs, the workspace's own
    ``skills/``, then the user dir, then the bundled skills. The first folder
    with a given name wins, so a copy in the project overrides the user dir, and
    either overrides a built-in."""
    dirs = [Path(os.path.expanduser(d)) for d in getattr(cfg.skills, "dirs", [])]
    # A project can ship its own skills next to its code; keeping them in the
    # repository rather than in a data dir means they are versioned with it.
    dirs.append(Path(cfg.workspace) / "skills")
    dirs.append(cfg.data_dir / "skills")
    dirs.append(builtin_dir())
    return dirs


def discover(dirs: list[Path]) -> tuple[list[Skill], list[str]]:
    """Scan skill folders. Returns (skills, warnings); a broken SKILL.md is a
    warning, never a startup failure - one bad file must not hide the rest."""
    skills: list[Skill] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for base in dirs:
        if not base.is_dir():
            continue
        try:
            entries = sorted(base.iterdir())
        except OSError as exc:
            warnings.append(f"cannot list {base}: {exc}")
            continue
        for folder in entries:
            if folder.is_symlink() or not folder.is_dir() or folder.name.startswith(("_", ".")):
                continue  # a cloned repo can carry symlinks; they must not inject skills
            if folder.name in seen:
                continue
            try:
                skill = load_skill(folder)
            except SkillError as exc:
                warnings.append(f"skill {folder.name}: {exc}")
                continue
            seen.add(skill.name)
            skills.append(skill)
    return skills, warnings


def index(skills: list[Skill]) -> dict[str, Skill]:
    return {skill.name: skill for skill in skills}


def for_tool(skills: list[Skill], tool: str) -> list[Skill]:
    """Skills that declare this tool.

    A failing tool is the moment the model most needs the installed procedure
    for it, and ``allowed-tools`` is exactly the declaration that says which
    skill that is.
    """
    return [skill for skill in skills if tool in skill.allowed_tools]


def nearest(name: str, skills: list[Skill]) -> str:
    """Best guess for a mistyped skill name, or '' when nothing is close."""
    matches = difflib.get_close_matches(name, [s.name for s in skills], n=1, cutoff=0.6)
    return matches[0] if matches else ""


def prompt_block(skills: list[Skill]) -> str:
    """The resident context: one line per skill, nothing more.

    The instruction line matters more than the list: a small model tends to
    improvise a procedure it has never seen and only then look for the skill.
    It also tends to answer from the *description* - measured on this machine,
    a 16-skill index without the "a skill says how, only a tool says what" clause
    dropped the eval from 12/12 to 7/12, all failures being prose instead of a
    tool call.
    """
    if not skills:
        return ""
    lines = [
        "Skills: load the matching one with the skill tool *before* acting. "
        "A skill says *how*. Only a tool call says *what*. Never answer a lookup from this list."
    ]
    shown = skills[:MAX_LISTED]
    lines.extend(f"- {s.index_line()}" for s in shown)
    hidden = len(skills) - len(shown)
    if hidden:
        lines.append(f"- ({hidden} more installed; /skills lists every one)")
    return "\n".join(lines)


# --- routing ---------------------------------------------------------------
# Which skill a question is about is a lookup, not a judgement. Measured here: a
# 2B model given 27 one-line descriptions read "Caddy" as the web server and
# loaded no skill at all, then asked the user which Caddy they meant. A keyword
# match over explicit ``triggers`` decides the same question in Python, costs no
# prompt tokens and cannot be talked out of it by a long conversation.
_WORD = re.compile(r"[a-z0-9åäö_][a-z0-9åäö_.-]*")


def _fold(text: str) -> str:
    return (text or "").casefold()


def route(query: str, skills: list[Skill]) -> Skill | None:
    """The skill this question is about, or None when it is not clear-cut.

    A trigger scores ``1 / ln(2 + how many skills also claim it)``, so a word
    that belongs to one skill ("dfsf") outranks a word three skills share
    ("python"). The skill's own name counts double, and the winner must beat
    the runner-up outright: two plausible skills is a question for the model,
    not a coin flip by the router.
    """
    query_fold = _fold(query)
    words = set(_WORD.findall(query_fold))
    if not words:
        return None
    # How many skills claim each trigger, counted once: recomputing the set for
    # every other skill inside the loop made route() quadratic (31.6 ms at 300
    # skills, measured).
    claims_per_skill = [{_fold(term) for term in skill.triggers if term} for skill in skills]
    owners: dict[str, int] = {}
    for claims in claims_per_skill:
        for term in claims:
            owners[term] = owners.get(term, 0) + 1
    scores: list[tuple[float, Skill]] = []
    for skill, claims in zip(skills, claims_per_skill, strict=True):
        if not claims:
            continue
        shared = max(owners.get(term, 0) for term in claims)
        score = 0.0
        for term in claims:
            # Multi-word triggers match as a phrase in the full query, not as a
            # membership test against the list of claim-sets (the old `folded`
            # name was overwritten and made phrase hits impossible).
            hit = term in words if " " not in term else term in query_fold
            if hit:
                score += 1.0 / math.log(2 + max(shared, 1))
        if _fold(skill.name) in words:
            score += 2.0
        if score:
            scores.append((score, skill))
    if not scores:
        return None
    scores.sort(key=lambda pair: pair[0], reverse=True)
    best_score, best = scores[0]
    if len(scores) > 1 and scores[1][0] >= best_score:
        return None  # a tie is an ambiguous question, not a routed one
    return best


def route_hint(skill: Skill) -> str:
    """One line that tells the model which skill this question is about."""
    return (
        f"This question is about skill `{skill.name}`. Your first tool call MUST be the skill tool "
        f"with name `{skill.name}` (and no other tool first — not computer, shell, or web_fetch). "
        "The skill body holds the answer and paths. Answering from the index description is wrong; "
        "do not ask which subject the user meant."
    )
