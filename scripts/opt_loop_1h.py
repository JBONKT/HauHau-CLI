#!/usr/bin/env python3
"""Run /tune-style hill-climb + periodic /eval for about one hour.

Owns llama-server (kills any foreign process on :8080 first) so restarts apply.
Writes JSONL to <data_dir>/evolve/opt_loop.jsonl and saves winning config.toml.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hauhau.audit import Audit  # noqa: E402
from hauhau.config import load, save  # noqa: E402
from hauhau.evolve.suite import DEFAULT_TASKS, available, run_suite  # noqa: E402
from hauhau.evolve.tune import (  # noqa: E402
    Candidate,
    benchmark,
    benchmark_prompt,
    candidates as tune_candidates,
    get_value,
    log_tail,
    metric_for,
    rejected_tokens,
    set_value,
)
from hauhau.llm import LLMError  # noqa: E402
from hauhau.profiler import probe  # noqa: E402
from hauhau.server import ServerManager  # noqa: E402
from hauhau.skills import discover, prompt_block, route, route_hint, skill_dirs  # noqa: E402
from hauhau.tools import build_registry  # noqa: E402


def _port(url: str) -> int:
    parsed = urllib.parse.urlparse(url)
    return parsed.port or 8080


def kill_listeners(port: int) -> None:
    """Free the port so ServerManager can own llama-server."""
    subprocess.run(["pkill", "-x", "llama-server"], check=False, capture_output=True)
    try:
        out = subprocess.check_output(["lsof", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], text=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        out = ""
    for pid in {p.strip() for p in out.splitlines() if p.strip()}:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except OSError:
            pass
    time.sleep(1.5)


def snapshot(cfg, why: str) -> Path:
    target = cfg.source or (cfg.data_dir / "config.toml")
    target.parent.mkdir(parents=True, exist_ok=True)
    return save(cfg, target)


def log_event(path: Path, **payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    print(json.dumps(payload, ensure_ascii=False, default=str), flush=True)


def flag_tokens(option: Candidate) -> list[str]:
    if option.key != "model.extra_args":
        return []
    return [t for t in option.value if isinstance(t, str) and t.startswith("-")]


def personality_text(cfg) -> str:
    text = cfg.agent.personality or ""
    return text.replace("{name}", cfg.agent.name)


def eval_prompt_for(cfg, skills, task) -> str:
    parts = [personality_text(cfg)]
    if not skills or not getattr(task, "needs_skills", False):
        return parts[0]
    block = prompt_block(skills)
    if block:
        parts.append(block)
    if getattr(cfg.skills, "router", "hint") != "off":
        skill = route(task.prompt, skills)
        if skill is not None:
            parts.append(route_hint(skill))
    return "\n\n".join(parts)


def run_eval(client, cfg, skills, schemas, tasks) -> dict:
    def prompt_for(task):
        return eval_prompt_for(cfg, skills, task)

    result = run_suite(
        client,
        tasks,
        system_prompt=personality_text(cfg),
        tools=schemas,
        prompt_for=prompt_for,
    )
    return {
        "passed": result.passed,
        "total": result.total,
        "score": round(result.score, 4),
        "seconds": round(result.seconds, 1),
        "tokens": result.tokens,
        "failures": [[n, d] for n, d in result.failures],
    }


def revive(manager: ServerManager, port: int):
    try:
        return manager.restart()
    except LLMError:
        kill_listeners(port)
        return manager.ensure()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hours", type=float, default=1.0)
    ap.add_argument("--config", type=Path, default=Path.home() / ".hauhau" / "config.toml")
    ap.add_argument("--margin", type=float, default=0.02, help="relative improvement required to adopt")
    ap.add_argument("--eval-every", type=int, default=3, help="full eval every N completed rounds")
    ap.add_argument("--reps", type=int, default=2, help="benchmark medians over this many timed calls")
    args = ap.parse_args()

    deadline = time.monotonic() + max(60.0, args.hours * 3600.0)
    cfg, warns = load(args.config)
    for w in warns:
        print(f"config warn: {w}", flush=True)
    cfg.model.manage_server = True

    log_path = cfg.data_dir / "evolve" / "opt_loop.jsonl"
    audit = Audit(cfg.audit_path, "opt-loop", enabled=cfg.logging.audit)
    profile = probe()
    cores = (profile.cores if profile else 0) or os.cpu_count() or 4
    ram_gb = profile.ram_gb if profile else 8.0
    has_gpu = bool(profile and (profile.metal or "nvidia" in (profile.gpu or "").lower()))

    port = _port(cfg.model.server_url)
    print(f"freeing :{port} and claiming llama-server…", flush=True)
    kill_listeners(port)

    manager = ServerManager(cfg, audit)
    client = manager.ensure()
    print(f"server healthy; loop until {args.hours:g}h", flush=True)

    skills: list = []
    if cfg.skills.enabled:
        skills, skill_warns = discover(skill_dirs(cfg))
        for w in skill_warns:
            print(f"skill warn: {w}", flush=True)
    registry = build_registry(cfg, audit, skills=skills or None)
    schemas = registry.schemas()
    tasks = available(DEFAULT_TASKS, list(registry.names()))

    best_gen = 0.0
    best_prompt = 0.0
    round_i = 0
    adopted_total: list[str] = []

    log_event(
        log_path,
        event="start",
        hours=args.hours,
        config=str(args.config),
        n_ctx=cfg.model.n_ctx,
        n_threads=cfg.model.n_threads,
        n_gpu_layers=cfg.model.n_gpu_layers,
        extra_args=list(cfg.model.extra_args),
        top_k=cfg.brain.top_k,
        ram_gb=ram_gb,
        cores=cores,
    )

    try:
        while time.monotonic() < deadline:
            round_i += 1
            remaining = deadline - time.monotonic()
            print(f"\n=== round {round_i} · {remaining / 60:.1f} min left ===", flush=True)

            options = tune_candidates(cfg, cores, ram_gb=ram_gb, has_gpu=has_gpu)
            # 8 GB unified memory: refuse n_ctx > 8192 even if short benches look faster
            # (KV thrash shows up later; see docs/verification/verification-2026-12-05-config-restore.md).
            if 0 < ram_gb <= 8:
                options = [
                    o
                    for o in options
                    if not (o.key == "model.n_ctx" and isinstance(o.value, int) and o.value > 8192)
                ]
            if not options:
                log_event(log_path, event="round", round=round_i, note="no candidates left")
                time.sleep(5)
                if round_i % args.eval_every == 0 and tasks:
                    try:
                        ev = run_eval(client, cfg, skills, schemas, tasks)
                        log_event(log_path, event="eval", round=round_i, **ev)
                    except LLMError as exc:
                        log_event(log_path, event="eval_error", round=round_i, error=str(exc))
                continue

            groups: dict[str, list[Candidate]] = {}
            for opt in options:
                groups.setdefault(opt.key, []).append(opt)

            round_adopted: list[Candidate] = []
            trials_out: list[dict] = []

            for key, group in groups.items():
                if time.monotonic() >= deadline:
                    break
                metric = metric_for(key)
                try:
                    if metric == "gen":
                        base = benchmark(client, reps=args.reps)
                        best_gen = max(best_gen, base)
                    else:
                        base = benchmark_prompt(client, reps=args.reps)
                        best_prompt = max(best_prompt, base)
                except LLMError as exc:
                    log_event(log_path, event="baseline_fail", round=round_i, key=key, error=str(exc))
                    client = revive(manager, port)
                    continue

                print(f"  {key} baseline {base:.2f} tok/s ({metric})", flush=True)
                key_best = base
                key_winner: Candidate | None = None
                original = get_value(cfg, key)

                for option in group:
                    if time.monotonic() >= deadline:
                        break
                    set_value(cfg, option.key, option.value)
                    score = 0.0
                    refused: list[str] = []
                    t0 = time.monotonic()
                    try:
                        if option.key.startswith("model."):
                            logf = cfg.data_dir / "logs" / "server.log"
                            before = logf.stat().st_size if logf.is_file() else 0
                            client = manager.restart()
                            refused = rejected_tokens(log_tail(logf, before), flag_tokens(option))
                            if refused:
                                score = 0.0
                            elif metric == "gen":
                                score = benchmark(client, reps=args.reps)
                            else:
                                score = benchmark_prompt(client, reps=args.reps)
                        else:
                            score = benchmark_prompt(client, reps=args.reps)
                    except LLMError as exc:
                        trials_out.append(
                            {
                                "candidate": str(option),
                                "score": 0.0,
                                "seconds": round(time.monotonic() - t0, 1),
                                "error": str(exc),
                                "refused": refused,
                            }
                        )
                        set_value(cfg, key, original, allow_below_floor=True)
                        client = revive(manager, port)
                        continue

                    dt = time.monotonic() - t0
                    better = score > key_best + args.margin * max(1.0, abs(key_best))
                    trials_out.append(
                        {
                            "candidate": str(option),
                            "score": round(score, 2),
                            "seconds": round(dt, 1),
                            "better": better,
                            "refused": refused,
                            "reason": option.reason,
                        }
                    )
                    print(
                        f"    try {option} -> {score:.2f} tok/s"
                        f"{' BETTER' if better else ''}"
                        f"{' refused ' + ','.join(refused) if refused else ''}",
                        flush=True,
                    )
                    if better:
                        key_best = score
                        key_winner = option
                    set_value(cfg, key, original, allow_below_floor=True)
                    if option.key.startswith("model."):
                        client = revive(manager, port)

                if key_winner is not None:
                    set_value(cfg, key_winner.key, key_winner.value)
                    round_adopted.append(key_winner)
                    adopted_total.append(str(key_winner))
                    if key_winner.key.startswith("model."):
                        client = revive(manager, port)
                    if metric == "gen":
                        best_gen = max(best_gen, key_best)
                    else:
                        best_prompt = max(best_prompt, key_best)

            if round_adopted:
                path = snapshot(cfg, "opt_loop")
                log_event(
                    log_path,
                    event="adopt",
                    round=round_i,
                    adopted=[str(c) for c in round_adopted],
                    config=str(path),
                    n_ctx=cfg.model.n_ctx,
                    n_threads=cfg.model.n_threads,
                    n_gpu_layers=cfg.model.n_gpu_layers,
                    extra_args=list(cfg.model.extra_args),
                    top_k=cfg.brain.top_k,
                    best_gen=round(best_gen, 2),
                    best_prompt=round(best_prompt, 2),
                )
            else:
                log_event(
                    log_path,
                    event="round",
                    round=round_i,
                    trials=trials_out,
                    note="no improvement",
                    best_gen=round(best_gen, 2),
                    best_prompt=round(best_prompt, 2),
                )

            if round_i % args.eval_every == 0 and tasks and time.monotonic() < deadline:
                try:
                    client = manager.ensure()
                    ev = run_eval(client, cfg, skills, schemas, tasks)
                    log_event(log_path, event="eval", round=round_i, **ev)
                except LLMError as exc:
                    log_event(log_path, event="eval_error", round=round_i, error=str(exc))
                    client = revive(manager, port)

        path = snapshot(cfg, "opt_loop_final")
        try:
            client = manager.ensure()
            final_gen = benchmark(client, reps=max(2, args.reps))
            final_prompt = benchmark_prompt(client, reps=max(2, args.reps))
        except LLMError as exc:
            final_gen = best_gen
            final_prompt = best_prompt
            log_event(log_path, event="final_bench_error", error=str(exc))
        final_eval = None
        if tasks:
            try:
                final_eval = run_eval(client, cfg, skills, schemas, tasks)
            except LLMError as exc:
                log_event(log_path, event="final_eval_error", error=str(exc))

        log_event(
            log_path,
            event="done",
            rounds=round_i,
            adopted=adopted_total,
            config=str(path),
            final_gen=round(final_gen, 2),
            final_prompt=round(final_prompt, 2),
            final_eval=final_eval,
            n_ctx=cfg.model.n_ctx,
            n_threads=cfg.model.n_threads,
            n_gpu_layers=cfg.model.n_gpu_layers,
            extra_args=list(cfg.model.extra_args),
            top_k=cfg.brain.top_k,
        )
        print("\nopt loop finished.", flush=True)
        return 0
    except KeyboardInterrupt:
        log_event(log_path, event="interrupted", round=round_i)
        snapshot(cfg, "opt_loop_interrupt")
        return 130
    finally:
        try:
            manager.ensure()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
