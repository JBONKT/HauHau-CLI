"""Configuration: dataclasses, TOML load/save, and GGUF discovery.

Runtime state (brain db, audit log, sessions) lives under ``data_dir`` and is
deliberately separate from the repo so it is git-ignored and survives upgrades.
"""

from __future__ import annotations

import contextlib
import math
import os
import re
import shutil
import tomllib
import urllib.parse
from dataclasses import MISSING, dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any

from .platform.caps import Capability, current
from .platform.fs import is_absolute_path, is_inside

GGUF_SEARCH_DIRS = ("~/modeller/gguf", "~/.cache/llama.cpp", "~/models", "~/.cache/hauhau/models")

DEFAULT_PERSONALITY = """\
You are {name}, a CLI agent running locally on the user's machine. You have a
shell, a filesystem, and a persistent memory. Be direct and concrete: do the
work with tools instead of describing what you would do. Never claim a command
succeeded unless you ran it and saw the output. Prefer one decisive check over
several speculative ones. Keep replies short - the user is watching a terminal."""


@dataclass
class ModelConfig:
    gguf: str = ""
    server_url: str = "http://127.0.0.1:8080"
    manage_server: bool = True
    llama_server: str = "llama-server"
    n_ctx: int = 8192
    n_threads: int = 4
    n_gpu_layers: int = 99
    extra_args: list[str] = field(default_factory=list)
    startup_timeout: float = 120.0
    # The KV cache is the only part of the window that costs RAM per token:
    # measured on this model, 70 KB/token at f16 and 37 KB/token at q8_0, so
    # q8_0 buys twice the window for the same memory. Flash attention is
    # required for a quantised cache, and it is on.
    cache_type_k: str = "f16"
    cache_type_v: str = "f16"
    # llama-server can keep a slot's KV cache on disk and reuse it: the prompt
    # then costs a disk read instead of a full prefill (~4-8 s here). Empty
    # disables it; the manager creates and trims the folder.
    slot_save_path: str = ""
    slot_keep: int = 4
    # Measured for the model in config.toml (35 layers, 1 KV head, 512+512 per
    # layer): 70 KB per token in f16, 37 in q8_0. /context uses it to show what
    # the window costs in RAM, which is the number that decides n_ctx on 8 GB.
    kv_kb_per_token: float = 70.0


@dataclass
class GenerationConfig:
    temperature: float = 0.7
    top_p: float = 0.95
    max_tokens: int = 1024
    think: bool = False


@dataclass
class AgentConfig:
    name: str = "Hauhau"
    max_steps: int = 12
    # Work out what was meant and learn what is missing instead of handing the
    # turn back with a question. Off means the model's answer is final.
    autonomy: bool = True
    context_budget_tokens: int = 5000
    keep_recent_turns: int = 6
    personality: str = DEFAULT_PERSONALITY


@dataclass
class ToolConfig:
    shell_confirm: bool = False
    shell_timeout: float = 120.0
    denylist: list[str] = field(default_factory=list)
    # web_fetch: on by default because reading a page is the difference between
    # answering and guessing; loopback stays refused so a model-written URL
    # cannot reach this machine's own services unless the user says so.
    web: bool = True
    web_timeout: float = 10.0
    web_max_chars: int = 12000
    allow_loopback: bool = False
    max_output_chars: int = 8000
    # Seconds a grep may spend scanning; a single catastrophic regex cannot be
    # interrupted, so the tool returns what it found when this passes.
    grep_timeout: float = 10.0
    workspace: str = ""


@dataclass
class BrainConfig:
    enabled: bool = True
    top_k: int = 5
    half_life_days: float = 30.0
    dedupe_jaccard: float = 0.9
    dedupe_containment: float = 0.8
    inject_max_chars: int = 1500
    embeddings_url: str = ""
    embeddings_model: str = "embeddinggemma-300m"


@dataclass
class JournalConfig:
    """The second-brain journal: mails, messages, calls, events, reminders."""
    enabled: bool = True
    path: str = ""  # empty = <data_dir>/journal/journal.db
    mail_days: int = 7
    calendar_days_back: int = 1
    calendar_days_ahead: int = 14
    messages_limit: int = 500
    calls_limit: int = 300
    brief_lookahead_days: int = 2


@dataclass
class SkillsConfig:
    """Agent skills: SKILL.md folders loaded on demand (progressive disclosure).

    ``dirs`` adds lookups before the default ones; the first folder with a
    given name wins, so a user copy overrides a bundled skill.
    """

    enabled: bool = True
    dirs: list[str] = field(default_factory=list)
    # off: the model picks a skill from the index alone. hint: a deterministic
    # keyword router names the skill in the prompt. load: the routed body is
    # injected whole, so the skill tool round-trip disappears.
    router: str = "hint"


@dataclass
class LoggingConfig:
    data_dir: str = "~/.hauhau"
    audit: bool = True


@dataclass
class Config:
    model: ModelConfig = field(default_factory=ModelConfig)
    generation: GenerationConfig = field(default_factory=GenerationConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    tools: ToolConfig = field(default_factory=ToolConfig)
    brain: BrainConfig = field(default_factory=BrainConfig)
    journal: JournalConfig = field(default_factory=JournalConfig)
    skills: SkillsConfig = field(default_factory=SkillsConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    source: Path | None = None

    # --- derived paths -------------------------------------------------
    @property
    def data_dir(self) -> Path:
        return Path(os.path.expanduser(self.logging.data_dir))

    @property
    def audit_path(self) -> Path:
        return self.data_dir / "logs" / "audit.jsonl"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "brain" / "brain.db"

    @property
    def journal_path(self) -> Path:
        if self.journal.path:
            return Path(os.path.expanduser(self.journal.path))
        return self.data_dir / "journal" / "journal.db"

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def snapshots_dir(self) -> Path:
        return self.data_dir / ".snapshots"

    @property
    def workspace(self) -> Path:
        return Path(os.path.expanduser(self.tools.workspace or "~"))


def find_gguf() -> str:
    """Best-effort discovery of a local model when config leaves gguf empty."""
    override = os.environ.get("HAUHAU_GGUF")
    if override:
        return override
    candidates: list[Path] = []
    for entry in GGUF_SEARCH_DIRS:
        base = Path(os.path.expanduser(entry))
        if base.is_dir():
            candidates.extend(base.glob("*.gguf"))
    if not candidates:
        return ""
    return str(max(candidates, key=lambda p: p.stat().st_size))


def _describe(default: Any) -> str:
    if isinstance(default, bool):
        return "a boolean"
    if isinstance(default, int):
        return "an integer"
    if isinstance(default, float):
        return "a number"
    if isinstance(default, str):
        return "a string"
    if isinstance(default, list):
        return "a list of strings"
    return type(default).__name__


def _type_ok(default: Any, value: Any) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, float) and isinstance(value, (int, float)) and not isinstance(value, bool):
        # nan < 0.1 is False, so a NaN half-life sailed past every range check
        # and turned decay, scores and sorting into NaN. A huge TOML integer
        # made float() raise OverflowError straight out of load().
        try:
            number = float(value)
        except (OverflowError, ValueError):
            return False
        return math.isfinite(number)
    if isinstance(default, int):
        # bool is a subclass of int, but `max_steps = true` is always a mistake.
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default, str):
        return isinstance(value, str)
    if isinstance(default, list):
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    return True


class ConfigError(Exception):
    """A config file that exists but cannot be understood."""


def _apply(obj: Any, table: dict[str, Any], origin: str) -> list[str]:
    """Copy known keys onto a dataclass instance, checking each value's type.

    Without this, `extra_args = "not-a-list"` was accepted and then expanded
    character by character into the llama-server command line, and
    `max_steps = "many"` raised TypeError in the middle of a turn - a failure
    far from the typo that caused it.
    """
    warnings: list[str] = []
    known = {f.name: f for f in fields(obj)}
    for key, value in table.items():
        if key not in known:
            warnings.append(f"unknown setting {origin}{key}")
            continue
        spec = known[key]
        default = spec.default if spec.default is not MISSING else (
            spec.default_factory() if spec.default_factory is not MISSING else None
        )
        if not _type_ok(default, value):
            warnings.append(
                f"{origin}{key} must be {_describe(default)}; ignoring {value!r}"
            )
            continue
        setattr(obj, key, float(value) if isinstance(default, float) and isinstance(value, int) else value)
    return warnings


def _sanity(cfg: Config) -> list[str]:
    """Clamp values whose bad range would only surface as a crash later."""
    warnings: list[str] = []
    checks = [
        ("model.n_ctx", 256),
        ("model.n_threads", 1),
        ("model.startup_timeout", 1.0),
        ("tools.shell_timeout", 0.1),
        ("tools.max_output_chars", 200),
        ("agent.max_steps", 1),
        ("agent.context_budget_tokens", 200),
        ("agent.keep_recent_turns", 1),
        ("brain.top_k", 1),
        ("brain.half_life_days", 0.1),
        ("brain.inject_max_chars", 100),
    ]
    ceilings = [
        ("brain.top_k", 50, "retrieval beyond 50 rows costs more prompt than it returns"),
        ("agent.max_steps", 50, "a turn that needs 50 tool calls is a bug, not a plan"),
    ]
    for dotted, maximum, why in ceilings:
        section, name = dotted.split(".")
        current = getattr(getattr(cfg, section), name)
        if current > maximum:
            warnings.append(f"{dotted} must be <= {maximum}; using {maximum} ({why})")
            setattr(getattr(cfg, section), name, maximum)
    for dotted, minimum in checks:
        section, name = dotted.split(".")
        current = getattr(getattr(cfg, section), name)
        if current < minimum:
            warnings.append(f"{dotted} must be >= {minimum}; using {minimum}")
            setattr(getattr(cfg, section), name, minimum)
    if cfg.skills.router not in ("off", "hint", "load"):
        warnings.append(f"skills.router must be off, hint or load (got {cfg.skills.router!r}); using hint")
        cfg.skills.router = "hint"
    if cfg.model.server_url and not cfg.model.server_url.startswith(("http://", "https://")):
        warnings.append(
            f"model.server_url should start with http:// (got {cfg.model.server_url!r}); "
            "using http://127.0.0.1:8080"
        )
        cfg.model.server_url = "http://127.0.0.1:8080"
    problem = _url_problem(cfg.model.server_url)
    if problem:
        warnings.append(
            f"model.server_url is not usable ({problem}): {cfg.model.server_url!r}; "
            "using http://127.0.0.1:8080"
        )
        cfg.model.server_url = "http://127.0.0.1:8080"
    # llama_server and extra_args go straight into Popen's argv, and the config
    # file sits inside the model's write scope whenever the workspace is ~ or a
    # project folder. An agent that can write the config could otherwise pick
    # the binary that starts with the next session.
    warnings.extend(_binary_problems(cfg))
    return warnings


def _binary_problems(cfg: Config) -> list[str]:
    """Keep ``model.llama_server`` and ``extra_args`` free of agent-writable paths.

    Both go straight into ``Popen`` argv, and the config file lives inside the
    model's write scope whenever the workspace is ``~`` or a project folder. An
    agent that can write the config could otherwise choose the binary that runs
    with the next session, so a path the agent can write is refused here.
    Drive-letter paths count, including a different case: ``c:\\DATA\\...`` is
    the same directory as ``C:\\data``. ``/dev/`` arguments are device names,
    not files the agent wrote, and stay.
    """
    warnings: list[str] = []
    data_root = Path(cfg.data_dir)
    binary = (cfg.model.llama_server or "").strip()
    if not binary:
        warnings.append("model.llama_server is empty; using llama-server from $PATH")
        cfg.model.llama_server = "llama-server"
        return warnings
    inside, missing = _binary_placement(os.path.expanduser(binary), data_root)
    if inside or missing:
        why = (
            f"points inside the agent's own data dir ({_shown_data_root(data_root)})"
            if inside
            else "is not an executable file"
        )
        warnings.append(f"model.llama_server {binary!r} {why}; using llama-server from $PATH")
        cfg.model.llama_server = "llama-server"
    kept: list[str] = []
    for arg in cfg.model.extra_args:
        if isinstance(arg, str) and _extra_arg_inside_data(arg, data_root):
            warnings.append(f"model.extra_args entry {arg!r} is inside the agent's data dir; dropped")
            continue
        kept.append(arg)
    cfg.model.extra_args = kept
    return warnings


def _shown_data_root(data_root: Path) -> Path:
    """The data dir as this host spells it, for the warning text.

    A ``C:\\...`` root on Linux is not a path ``resolve`` can see; resolving it
    would turn the warning into a relative path under the cwd.
    """
    if not data_root.is_absolute():
        return data_root
    try:
        return data_root.resolve()
    except OSError:
        return data_root


def _binary_placement(expanded: str, data_root: Path) -> tuple[bool, bool]:
    """Whether ``expanded`` sits in the data dir, and whether a host path is missing.

    A name looked up on ``$PATH`` is only refused when the file that was found
    is inside the data dir. A drive path this kernel cannot stat is judged
    lexically and is not reported as "missing".
    """
    if is_absolute_path(expanded):
        inside = is_inside(expanded, data_root)
        # A drive letter on POSIX is not a file this kernel can stat. A leading
        # slash on Windows is not ``Path.is_absolute`` but still names a file,
        # so a missing ``/tmp/...`` binary still falls back to PATH.
        if (
            not current().has(Capability.WINDOWS)
            and len(expanded) >= 2
            and expanded[0].isalpha()
            and expanded[1] == ":"
        ):
            return inside, False
        try:
            resolved = Path(expanded).resolve()
        except OSError:
            return inside, True
        missing = not (resolved.is_file() and os.access(resolved, os.X_OK))
        return inside, missing
    found = shutil.which(expanded)
    if found and is_inside(found, data_root):
        return True, False
    return False, False


def _extra_arg_inside_data(arg: str, data_root: Path) -> bool:
    if arg.startswith("/dev/"):
        return False
    expanded = os.path.expanduser(arg)
    if not is_absolute_path(expanded):
        return False
    return is_inside(expanded, data_root)


# Prompt tokens a request spends before the conversation starts: the system
# prompt, the skill index and the sixteen tool schemas. Measured on this build
# (1095 + 1549); the headroom covers a personality edit and a growth in skills.
PROMPT_OVERHEAD_TOKENS = 2800


def clamp_context_budget(cfg: Config, server_n_ctx: int | None) -> tuple[int, str]:
    """Cap ``agent.context_budget_tokens`` at what the running server can take.

    ``model.n_ctx`` is what this build would *start* llama-server with, not what
    the server answering on port 8080 was started with. An app that outlives a
    config change therefore sent prompts past the window and llama-server
    answered ``request (8245 tokens) exceeds the available context size (8192)``
    - a whole turn lost to a number nobody compared. Returns the budget in use
    and a warning, empty when the config already fits.
    """
    if not server_n_ctx or server_n_ctx <= 0:
        return cfg.agent.context_budget_tokens, ""
    fits = max(200, server_n_ctx - cfg.generation.max_tokens - PROMPT_OVERHEAD_TOKENS)
    if fits >= cfg.agent.context_budget_tokens:
        return cfg.agent.context_budget_tokens, ""
    warning = (
        f"llama-server has {server_n_ctx} tokens of context but config says "
        f"{cfg.model.n_ctx}; conversation budget lowered to {fits} "
        f"(restart the app to use n_ctx = {cfg.model.n_ctx})"
    )
    cfg.agent.context_budget_tokens = fits
    return fits, warning


def _url_problem(url: str) -> str:
    """Why ``url`` cannot be opened, or "" when it can.

    ``http://127.0.0.1:notaport`` passed the scheme check and then raised
    InvalidURL out of the very first health probe, killing startup with a
    traceback instead of a warning.
    """
    try:
        parsed = urllib.parse.urlparse(url)
        # Reading .port raises ValueError on a non-numeric or out-of-range port.
        _ = parsed.port
    except ValueError as exc:
        return str(exc)
    if not parsed.hostname:
        return "no host"
    return ""


def load(path: str | os.PathLike[str] | None = None) -> tuple[Config, list[str]]:
    """Load config. Returns (config, warnings). Missing file yields defaults."""
    cfg = Config()
    warnings: list[str] = []

    target: Path | None = None
    if path is not None:
        target = Path(os.path.expanduser(str(path)))
        if not target.is_file():
            raise FileNotFoundError(f"config file not found: {target}")
    else:
        # Only the user's own config is trusted implicitly. A config.toml in
        # the current directory could come from a cloned repo, and its values
        # reach subprocess argv (llama_server) - so it is used only when passed
        # explicitly with --config.
        if Path("config.toml").is_file():
            warnings.append("ignoring ./config.toml - pass --config config.toml to use it")
        target = Path(os.path.expanduser("~/.hauhau/config.toml"))
        if not target.is_file():
            target = None

    if target is not None:
        try:
            with target.open("rb") as fh:
                data = tomllib.load(fh)
        except tomllib.TOMLDecodeError as exc:
            # A typo in config.toml used to escape as a raw TOMLDecodeError and
            # print a stack trace instead of saying which line is wrong.
            raise ConfigError(f"{target} is not valid TOML: {exc}") from exc
        except OSError as exc:
            raise ConfigError(f"cannot read {target}: {exc}") from exc
        for section, value in data.items():
            if not hasattr(cfg, section) or not is_dataclass(getattr(cfg, section)):
                warnings.append(f"unknown config section [{section}]")
                continue
            if not isinstance(value, dict):
                warnings.append(f"[{section}] must be a table")
                continue
            warnings.extend(_apply(getattr(cfg, section), value, f"{section}."))
        cfg.source = target

    if not cfg.model.gguf:
        cfg.model.gguf = find_gguf()
    warnings.extend(_sanity(cfg))
    return cfg, warnings


def _fmt(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(_fmt(v) for v in value) + "]"
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    # Multi-line strings read better as TOML triple-quoted blocks.
    if "\n" in text:
        return f'"""\n{text}"""'
    return f'"{text}"'


def dumps(cfg: Config) -> str:
    """Serialise the config back to TOML (scalars, string lists, nested tables)."""
    lines = ["# Hauhau configuration (generated)", ""]
    for f in fields(cfg):
        if f.name == "source":
            continue
        section = getattr(cfg, f.name)
        lines.append(f"[{f.name}]")
        lines.extend(f"{sf.name} = {_fmt(getattr(section, sf.name))}" for sf in fields(section))
        lines.append("")
    return "\n".join(lines)


_SECTION = re.compile(r"^\s*\[([A-Za-z0-9_]+)\]\s*$")
_KEY = re.compile(r"^(\s*)([A-Za-z0-9_]+)(\s*)=")


def _patch(text: str, cfg: Config) -> str:
    """Rewrite the values of an existing config, keeping every comment.

    The tuner adopts a setting by saving the file again. Regenerating it from
    scratch dropped the comments that explain *why* each value is what it is -
    the only documentation the file has - so values are edited in place and
    anything the dataclasses do not own (prose, comments, ordering) survives.
    """
    out: list[str] = []
    section: str | None = None
    written: set[tuple[str, str]] = set()
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        header = _SECTION.match(line)
        if header:
            section = header.group(1)
            out.append(line)
            index += 1
            continue
        key = _KEY.match(line)
        owner = getattr(cfg, section, None) if section else None
        if key is None or owner is None or not is_dataclass(owner):
            out.append(line)
            index += 1
            continue
        name = key.group(2)
        known = {f.name for f in fields(owner)}
        if name not in known:
            out.append(line)
            index += 1
            continue
        value = getattr(owner, name)
        written.add((section, name))
        rest = line.split("=", 1)[1].lstrip()
        if rest.startswith('"""') and '"""' not in rest[3:]:
            # A multi-line string: replace the whole block, not just its first line.
            index += 1
            while index < len(lines) and '"""' not in lines[index]:
                index += 1
            index += 1
            out.append(f"{key.group(1)}{name} = {_fmt(value)}")
            continue
        if rest.startswith("'''") and "'''" not in rest[3:]:
            # Same for literal multi-line strings.
            index += 1
            while index < len(lines) and "'''" not in lines[index]:
                index += 1
            index += 1
            out.append(f"{key.group(1)}{name} = {_fmt(value)}")
            continue
        if rest.startswith("[") and rest.count("[") > rest.count("]"):
            # A multi-line array: replacing only its first line orphans the
            # remaining items and produces invalid TOML. Skip to the close.
            index += 1
            while index < len(lines) and "]" not in lines[index]:
                index += 1
            index += 1
            out.append(f"{key.group(1)}{name} = {_fmt(value)}")
            continue
        out.append(f"{key.group(1)}{name} = {_fmt(value)}")
        index += 1

    for f in fields(cfg):
        if f.name == "source" or not is_dataclass(getattr(cfg, f.name)):
            continue
        section_obj = getattr(cfg, f.name)
        missing = [sf for sf in fields(section_obj) if (f.name, sf.name) not in written]
        if not missing:
            continue
        block = [f"{sf.name} = {_fmt(getattr(section_obj, sf.name))}" for sf in missing]
        at = _section_end(out, f.name)
        if at is None:
            out.extend(["", f"[{f.name}]", *block])
        else:
            out[at:at] = block
    patched = "\n".join(out) + "\n"
    try:
        tomllib.loads(patched)
    except tomllib.TOMLDecodeError:
        # Never leave the user with a config that fails to parse: fall back to
        # a clean regeneration (comments are lost, but the app still starts).
        return dumps(cfg)
    return patched


def _section_end(lines: list[str], name: str) -> int | None:
    """The index just past the last setting line of ``[name]``."""
    start = None
    for i, line in enumerate(lines):
        header = _SECTION.match(line)
        if header and header.group(1) == name:
            start = i + 1
            break
    if start is None:
        return None
    end = start
    for i in range(start, len(lines)):
        if _SECTION.match(lines[i]):
            break
        if _KEY.match(lines[i]):
            end = i + 1
    return end


def save(cfg: Config, path: str | os.PathLike[str] | None = None) -> Path:
    default = cfg.source or (cfg.data_dir / "config.toml")
    target = Path(os.path.expanduser(str(path))) if path else default
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = target.read_text(encoding="utf-8") if target.is_file() else None
    text = _patch(existing, cfg) if existing else dumps(cfg)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.replace(tmp, target)  # atomic: a crash mid-write can never truncate the config
    except BaseException:
        # A failed replace used to leave config.toml.tmp behind, next to a config
        # that still says what it said before - confusing at best.
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise
    cfg.source = target
    return target
