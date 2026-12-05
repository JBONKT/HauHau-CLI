#!/usr/bin/env python3
"""Randomly exercise unit tests + live agent surfaces for N minutes."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

LIVE_PROMPTS = [
    "Reply with exactly: pong",
    "What is 1+1? Answer with the number only.",
    "In one short sentence: what does ls do?",
    "Hur mycket ledigt diskutrymme finns det?",
    "List the files in the current directory.",
    "Show me what is in config.toml.",
    "What is this machine's hostname?",
    "How many lines are in README.md?",
    "Which Python version does pyproject.toml require?",
    "Find every place that mentions context_budget_tokens.",
]

UNIT_ACTIONS = [
    "unittest_module",
    "unittest_module",
    "unittest_module",
    "config_load",
    "tools_smoke",
    "skills_discover",
    "tune_candidates",
    "suite_available",
    "profiler_probe",
    "live_plain",
    "live_plain",
    "health",
    "benchmark_gen",
]


def log(path: Path, **row) -> None:
    row.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    line = json.dumps(row, ensure_ascii=False, default=str)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def test_modules() -> list[str]:
    names = []
    for p in sorted((ROOT / "tests").glob("test_*.py")):
        names.append(f"tests.{p.stem}")
    return names


def run_unittest_module(mod: str) -> tuple[bool, str]:
    loader = unittest.TestLoader()
    try:
        suite = loader.loadTestsFromName(mod)
    except Exception as exc:
        return False, f"load {mod}: {exc}"
    # shuffle test order inside module
    def shuffle(s: unittest.TestSuite) -> None:
        tests = list(s)
        random.shuffle(tests)
        s._tests = []
        for t in tests:
            if isinstance(t, unittest.TestSuite):
                shuffle(t)
            s.addTest(t)

    shuffle(suite)
    buf = open(os.devnull, "w")
    result = unittest.TextTestRunner(stream=buf, verbosity=0).run(suite)
    buf.close()
    ok = result.wasSuccessful()
    detail = f"tests={result.testsRun} fail={len(result.failures)} err={len(result.errors)}"
    if result.failures:
        detail += " | " + result.failures[0][0].id()
    if result.errors:
        detail += " | " + result.errors[0][0].id()
    return ok, detail


def action_config_load() -> tuple[bool, str]:
    from hauhau.config import load

    cfg, warns = load(ROOT / "config.toml")
    home = Path.home() / ".hauhau" / "config.toml"
    if home.is_file():
        load(home)
    return True, f"n_ctx={cfg.model.n_ctx} warns={len(warns)}"


def action_tools_smoke() -> tuple[bool, str]:
    from hauhau.audit import Audit
    from hauhau.config import Config
    from hauhau.tools import build_registry

    td = tempfile.mkdtemp(prefix="hh-rand-")
    cfg = Config()
    cfg.logging.data_dir = td
    cfg.tools.workspace = td
    cfg.brain.enabled = False
    cfg.journal.enabled = False
    cfg.skills.enabled = False
    audit = Audit(Path(td) / "a.jsonl", "rand", enabled=False)
    reg = build_registry(cfg, audit)
    names = list(reg.names())
    random.shuffle(names)
    ran = 0
    for name in names[:8]:
        tool = reg.get(name)
        if tool is None:
            continue
        # safe no-op-ish args
        args: dict = {}
        if name == "list_dir":
            args = {"path": "."}
        elif name == "shell":
            args = {"cmd": "echo rand-ok && true", "timeout": 5}
        elif name == "read_file":
            p = Path(td) / "x.txt"
            p.write_text("hello\n", encoding="utf-8")
            args = {"path": str(p)}
        elif name in {"write_file", "edit_file"}:
            continue
        elif name == "grep":
            args = {"pattern": "hello", "path": td}
        else:
            # skip tools needing more context
            continue
        tool.run(args)
        ran += 1
    return True, f"registry={len(names)} ran={ran}"


def action_skills() -> tuple[bool, str]:
    from hauhau.config import load
    from hauhau.skills import discover, skill_dirs

    cfg, _ = load(ROOT / "config.toml")
    skills, warns = discover(skill_dirs(cfg))
    return True, f"skills={len(skills)} warns={len(warns)}"


def action_tune_cand() -> tuple[bool, str]:
    from hauhau.config import load
    from hauhau.evolve.tune import candidates
    from hauhau.profiler import probe

    cfg, _ = load(Path.home() / ".hauhau" / "config.toml")
    pr = probe()
    opts = candidates(cfg, pr.cores or 8, ram_gb=pr.ram_gb or 8.0, has_gpu=True)
    return True, f"candidates={len(opts)}"


def action_suite() -> tuple[bool, str]:
    from hauhau.evolve.suite import DEFAULT_TASKS, available
    from hauhau.audit import Audit
    from hauhau.config import Config
    from hauhau.tools import build_registry
    import tempfile

    td = tempfile.mkdtemp()
    cfg = Config()
    cfg.logging.data_dir = td
    cfg.tools.workspace = td
    reg = build_registry(cfg, Audit(Path(td) / "a.jsonl", "r", enabled=False))
    tasks = available(DEFAULT_TASKS, list(reg.names()))
    return True, f"tasks={len(tasks)}/{len(DEFAULT_TASKS)}"


def action_profiler() -> tuple[bool, str]:
    from hauhau.profiler import probe

    pr = probe()
    return True, f"ram={pr.ram_gb} cores={pr.cores} metal={pr.metal}"


def action_health() -> tuple[bool, str]:
    from hauhau.llm import LlamaClient

    c = LlamaClient("http://127.0.0.1:8080")
    ok = bool(c.health())
    return ok, "ok" if ok else "down"


def action_benchmark() -> tuple[bool, str]:
    from hauhau.evolve.tune import benchmark
    from hauhau.llm import LlamaClient, LLMError

    c = LlamaClient("http://127.0.0.1:8080")
    if not c.health():
        return False, "server down"
    try:
        rate = benchmark(c, reps=1, max_tokens=48)
        return True, f"{rate:.2f} tok/s"
    except LLMError as exc:
        return False, str(exc)


def action_live(prompt: str) -> tuple[bool, str]:
    env = os.environ.copy()
    env["HAUHAU_NO_COLOR"] = "1"
    cmd = [
        str(ROOT / ".venv" / "bin" / "python"),
        "-m",
        "hauhau",
        "--plain",
        "--no-server",
        "--server-url",
        "http://127.0.0.1:8080",
        "--config",
        str(Path.home() / ".hauhau" / "config.toml"),
        "--data-dir",
        str(Path.home() / ".hauhau"),
        "--max-steps",
        "4",
        prompt,
    ]
    t0 = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        check=False,
    )
    dt = time.monotonic() - t0
    out = (proc.stdout or "")[-400:].replace("\n", " ")
    ok = proc.returncode == 0 and len((proc.stdout or "").strip()) > 0
    return ok, f"rc={proc.returncode} {dt:.1f}s out={out[:180]}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=20.0)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--log", type=Path, default=Path.home() / ".hauhau" / "logs" / "random_test_20m.jsonl")
    args = ap.parse_args()
    seed = args.seed if args.seed is not None else int(time.time())
    random.seed(seed)

    modules = test_modules()
    deadline = time.monotonic() + max(60.0, args.minutes * 60.0)
    stats = {"ok": 0, "fail": 0, "actions": 0}
    log(args.log, event="start", minutes=args.minutes, seed=seed, modules=len(modules))

    while time.monotonic() < deadline:
        action = random.choice(UNIT_ACTIONS)
        t0 = time.monotonic()
        ok = False
        detail = ""
        try:
            if action == "unittest_module":
                mod = random.choice(modules)
                action = f"unittest:{mod}"
                ok, detail = run_unittest_module(mod)
            elif action == "config_load":
                ok, detail = action_config_load()
            elif action == "tools_smoke":
                ok, detail = action_tools_smoke()
            elif action == "skills_discover":
                ok, detail = action_skills()
            elif action == "tune_candidates":
                ok, detail = action_tune_cand()
            elif action == "suite_available":
                ok, detail = action_suite()
            elif action == "profiler_probe":
                ok, detail = action_profiler()
            elif action == "health":
                ok, detail = action_health()
            elif action == "benchmark_gen":
                ok, detail = action_benchmark()
            elif action == "live_plain":
                prompt = random.choice(LIVE_PROMPTS)
                action = f"live:{prompt[:40]}"
                ok, detail = action_live(prompt)
            else:
                detail = "unknown action"
        except subprocess.TimeoutExpired:
            ok, detail = False, "timeout"
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
            traceback.print_exc()

        dt = time.monotonic() - t0
        stats["actions"] += 1
        stats["ok" if ok else "fail"] += 1
        log(
            args.log,
            event="action",
            action=action,
            ok=ok,
            seconds=round(dt, 2),
            detail=detail,
            left_min=round((deadline - time.monotonic()) / 60, 1),
            n_ok=stats["ok"],
            n_fail=stats["fail"],
            n_actions=stats["actions"],
        )
        # tiny pause so we don't peg CPU on pure unit spam
        time.sleep(0.05 if action.startswith("unittest") else 0.2)

    log(args.log, event="done", **stats, seed=seed)
    print(
        f"\nDONE actions={stats['actions']} ok={stats['ok']} fail={stats['fail']} seed={seed}",
        flush=True,
    )
    return 0 if stats["fail"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
