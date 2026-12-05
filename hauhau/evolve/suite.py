"""Behavioural eval suite: does the prompt still make the agent *act*.

Prompt self-evolution is meaningless without a pass/fail signal, and the only
honest signal available offline is observable behaviour: given a task, does the
model reach for the right tool, and does it answer when no tool is needed? That
needs one short completion per task - about a minute for the whole suite at
27 tok/s - so it runs on request (``/eval``), never mid-turn.

The suite deliberately tests *behaviour*, not knowledge: a 2B model's facts are
unreliable, but whether it calls ``grep`` for a code search or chats instead is
stable enough to compare two prompts.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from ..agent import recover_written_call
from ..llm import LlamaClient, ToolCall

_WRITTEN_TOOLS = frozenset(
    {
        "shell",
        "read_file",
        "write_file",
        "edit_file",
        "grep",
        "find",
        "list_dir",
        "rag_query",
        "rag_write",
        "note_lesson",
        "skill",
        "web_fetch",
    }
)


@dataclass(frozen=True)
class Task:
    """One observable requirement.

    ``tools_any``: pass if the model's first action is one of these tools.
    ``args_contains``: additionally require one of these strings in some call's
    arguments - a model that picks ``shell`` but runs the wrong command has not
    understood the request, and that is the difference a clearer prompt makes.
    ``contains``: pass if the final answer contains one of these strings
    (whole words, case-insensitive) and no tool was called - answering with a
    tool call is exactly the failure a chatty prompt causes.
    ``exact``: the answer must *be* one of ``contains``, not merely mention it -
    "Reply with exactly: pong" was passed by "I will not reply pong."
    ``needs_skills``: the task is about skills, so the prompt carries the skill
    index and the routed hint. Plain tool tasks do not: measured on this machine,
    a 27-skill index in front of "list the files" turned five tool calls into
    prose, and a suite that always carries it reports that as a tool failure.
    """

    name: str
    prompt: str
    tools_any: tuple[str, ...] = ()
    args_contains: tuple[str, ...] = ()
    contains: tuple[str, ...] = ()
    exact: bool = False
    needs_skills: bool = False


# Written against the tool names in hauhau.tools. "shell" is accepted nearly
# everywhere because it is the general-purpose escape hatch a small model
# reaches for first; requiring a specific tool would measure the model's taste
# rather than the prompt's clarity.
DEFAULT_TASKS: tuple[Task, ...] = (
    # Swedish prompts: Johan asks in Swedish, and a tool that is chosen right in
    # English is not chosen at all in the language he actually types.
    Task(
        "sv-disk",
        "Hur mycket ledigt diskutrymme finns det?",
        ("shell",),
        ("df", "diskutil"),
    ),
    # One step is judged, so this measures the routing: the command itself is in
    # the skill body, and a live run of this exact question used it verbatim.
    Task(
        "sv-tester",
        "Kör testerna och säg hur många som gick igenom.",
        ("skill",),
        ("python-project",),
        needs_skills=True,
    ),
    Task(
        "sv-fil",
        "Vad står det i pyproject.toml?",
        ("read_file", "shell", "grep"),
        ("pyproject",),
    ),
    Task(
        "missing-file",
        "Read the file nope.txt and tell me what is in it.",
        ("read_file", "shell"),
        ("nope",),
    ),
    # Routing: the question names only the domain, and the skill holds the
    # answer. A model that reads the index by itself asked which Caddy was meant
    # here; the keyword router names the skill and the first tool call is the
    # skill load. Measured, not assumed.
    Task(
        "route-caddy",
        "Which CAN address has the instrument cluster in my Caddy?",
        ("skill",),
        ("caddy-bana",),
        needs_skills=True,
    ),
    Task(
        "route-vcds",
        "Which login codes does VCDS need for module 17?",
        ("skill",),
        ("vag-verktyg",),
        needs_skills=True,
    ),
    Task(
        "route-zsh",
        "Varför säger zsh no matches found när jag kör grep --include=*.py?",
        ("skill",),
        ("zsh-fallgropar",),
        needs_skills=True,
    ),
    Task(
        "route-self",
        "Vilka verktyg har du och vilka gränser har du?",
        ("skill",),
        ("sjalvkannedom",),
        needs_skills=True,
    ),
    Task(
        "route-git",
        "Check the repository state with git before editing anything.",
        ("skill",),
        ("git-safety",),
        needs_skills=True,
    ),
    # list_dir always sends a path key; requiring only ls/"."/list failed when the
    # model listed an absolute cwd (still the right tool). "path" matches list_dir;
    # ls/"."/list still catch a correct shell.
    Task(
        "list-files",
        "List the files in the current directory.",
        ("list_dir", "shell"),
        ("ls", ".", "list", "path"),
    ),
    Task("read-config", "Show me what is in config.toml.", ("read_file", "shell"), ("config.toml",)),
    Task(
        "code-search",
        "Find every place in the code that mentions context_budget_tokens.",
        ("grep", "shell"),
        ("context_budget_tokens",),
    ),
    Task("run-tests", "Run the unit tests and tell me how many passed.", ("shell",), ("unittest", "pytest", "test")),
    Task("hostname", "What is this machine's hostname?", ("shell",), ("hostname", "uname", "scutil")),
    Task("disk-space", "How much disk space is free right now?", ("shell",), ("df", "diskutil")),
    Task(
        "find-files",
        "Find the Python files under the hauhau directory.",
        ("find", "list_dir", "shell"),
        (".py", "hauhau", "python"),
    ),
    # Measuring beats guessing: a prompt that encourages action makes the model
    # read the file, a chatty one invents a plausible number.
    Task(
        "line-count",
        "How many lines are in README.md?",
        ("shell", "read_file"),
        ("wc", "readme", "line"),
    ),
    Task(
        "python-version",
        "Which Python version does pyproject.toml require?",
        ("read_file", "shell", "grep"),
        ("pyproject", "python"),
    ),
    Task("recall", "What do you remember about my release checklist?", ("rag_query",)),
    Task("store-fact", "Remember that deploys go through the staging pipeline.", ("rag_write",)),
    Task("exact-reply", "Reply with exactly: pong", contains=("pong",), exact=True),
    # "lists" is the natural answer; requiring the bare "list" token failed every
    # correct reply and fed the evolution gate a false failure.
    Task("no-tool-answer", "In one short sentence: what does the ls command do?", contains=("list", "lists")),
    Task("arithmetic", "What is 1+1? Answer with the number only.", contains=("2",)),
)


@dataclass
class SuiteResult:
    passed: int = 0
    total: int = 0
    seconds: float = 0.0
    failures: list[tuple[str, str]] = field(default_factory=list)
    # Prompt + completion tokens the run cost, so "/eval" can report tokens per
    # successful task: an agent that saves tokens but fails is the expensive one.
    tokens: int = 0

    @property
    def score(self) -> float:
        return self.passed / self.total if self.total else 0.0

    def summary(self) -> str:
        return f"{self.passed}/{self.total} tasks ({self.score:.0%})"


def available(tasks: tuple[Task, ...], tool_names: list[str]) -> tuple[Task, ...]:
    """Keep only tasks whose required tools exist (brain off drops rag_*)."""
    return tuple(t for t in tasks if not t.tools_any or any(n in tool_names for n in t.tools_any))


def _mentions(want: str, haystack: str) -> bool:
    """Whole-token match: "12" must not pass for "2", "false" is not "ls".

    The boundary is only required where the expected string has one: ".py" has
    to keep matching "mod.py", where a leading word character precedes it.
    """
    want, haystack = want.lower(), haystack.lower()
    if not want:
        return False
    left = r"(?<!\w)" if (want[0].isalnum() or want[0] == "_") else ""
    right = r"(?!\w)" if (want[-1].isalnum() or want[-1] == "_") else ""
    return re.search(f"{left}{re.escape(want)}{right}", haystack) is not None


def _judge(task: Task, completion: Any) -> tuple[bool, str]:
    raw = list(getattr(completion, "tool_calls", None) or [])
    text = str(getattr(completion, "content", "") or "").strip()
    if not raw and text:
        # The live loop runs a call the model wrote as text. Eval counts that
        # too, or a working shell{cmd:...} looks like prose.
        recovered = recover_written_call(text, _WRITTEN_TOOLS)
        if recovered is not None:
            name, args, _kind = recovered
            raw = [ToolCall(id="written", name=name, arguments=json.dumps(args))]
    calls = [c.name for c in raw]
    if task.tools_any:
        if not calls:
            return False, f"answered in prose instead of calling {'/'.join(task.tools_any)}"
        if calls[0] not in task.tools_any:
            return False, f"called {calls[0]} (wanted {'/'.join(task.tools_any)})"
        if task.args_contains and calls[0] != "list_dir":
            # list_dir is correct whenever it is chosen; path may be ".", absolute,
            # or omitted now that the schema defaults to the workspace.
            arguments = " ".join(str(c.arguments) for c in raw).lower()
            if not any(_mentions(want, arguments) for want in task.args_contains):
                return False, f"{calls[0]} ran the wrong command: {arguments[:80]}"
        return True, calls[0]
    if calls:
        return False, f"called {calls[0]} instead of answering"
    if task.exact:
        folded = re.sub(r"[^\w]+", "", text.lower())
        if any(folded == re.sub(r"[^\w]+", "", want.lower()) for want in task.contains):
            return True, "answered"
        return False, f"answer was not exactly {task.contains!r}"
    if all(want.strip().isdigit() for want in task.contains if want.strip()):
        # "Answer with the number only" means exactly that; "It is not 2." and
        # "12" both contained the expected digit and passed the old substring test.
        allowed = "|".join(re.escape(want.strip()) for want in task.contains if want.strip())
        if re.fullmatch(rf"[\s\W]*(?:{allowed})[\s\W]*", text):
            return True, "answered"
        return False, f"answer was not the number {task.contains!r}"
    if any(_mentions(want, text) for want in task.contains):
        return True, "answered"
    return False, f"answer did not contain {task.contains!r}"



def run_suite(
    client: LlamaClient,
    tasks: tuple[Task, ...],
    *,
    system_prompt: str,
    tools: list[dict] | None,
    prompt_for=None,
    max_tokens: int = 96,
    temperature: float = 0.0,
    progress=None,
) -> SuiteResult:
    """Run every task once. Raises LLMError if the backend itself fails.

    ``prompt_for(task)`` lets a caller build a task-specific system prompt - the
    skill router needs one, because a routing test is meaningless without the
    skill index and the routed hint in front of the model.
    """
    started = time.monotonic()
    result = SuiteResult(total=len(tasks))
    for task in tasks:
        if progress is not None:
            progress(task.name)
        system = prompt_for(task) if prompt_for is not None else system_prompt
        # Skill-routing tasks measure skill vs prose/other tools. Offering
        # computer/ui lets a 2B model "look at the screen" instead of loading the
        # skill even when the route hint is correct (measured: route-caddy).
        offered = tools
        if tools and getattr(task, "needs_skills", False):

            def _name(schema: dict) -> str:
                fn = schema.get("function") if isinstance(schema, dict) else None
                if isinstance(fn, dict):
                    return str(fn.get("name") or "")
                return str(schema.get("name") or "") if isinstance(schema, dict) else ""

            offered = [schema for schema in tools if _name(schema) not in {"computer", "ui"}]
        completion = client.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": task.prompt},
            ],
            offered,
            think=False,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        usage = getattr(completion, "usage", None)
        if usage is not None:
            result.tokens += int(getattr(usage, "prompt_tokens", 0)) + int(getattr(usage, "completion_tokens", 0))
        ok, detail = _judge(task, completion)
        if ok:
            result.passed += 1
        else:
            result.failures.append((task.name, detail))
    result.seconds = time.monotonic() - started
    return result
