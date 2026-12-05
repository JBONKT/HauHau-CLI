"""Performance harness: startup, hot paths, tools, storage and streaming.

Run with ``.venv/bin/python scripts/bench.py``. Every measurement uses a
throwaway data directory and a throwaway workspace, so it never touches
``~/.hauhau`` or the user's files.

    --json     machine-readable output
    --gate     exit 1 when a budget is exceeded (perf regression gate)
    --only ID  run a single benchmark by id (substring match)
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hauhau import ui  # noqa: E402
from hauhau.audit import Audit  # noqa: E402
from hauhau.brain import Brain  # noqa: E402
from hauhau.config import Config  # noqa: E402
from hauhau.journal import Entry, Journal  # noqa: E402
from hauhau.llm import LlamaClient  # noqa: E402
from hauhau.tools import build_registry  # noqa: E402

# id -> (label, unit, budget in ms per operation)
BUDGETS: dict[str, float] = {
    "sanitize.1k": 1.0,
    "sanitize.escapes": 1.0,
    "schema.build": 5.0,
    "read.1mb": 60.0,
    "write.1mb": 120.0,
    "list.1000": 120.0,
    "grep.200files": 900.0,
    "brain.write": 12.0,
    "brain.search.1k": 25.0,
    "brain.search.10k": 60.0,
    "brain.context_block": 30.0,
    "journal.add": 6.0,
    "journal.search": 25.0,
    "audit.log": 0.5,
    "session.persist": 60.0,
    "session.load": 60.0,
    "llm.parse.2000": 400.0,
    "config.load": 5.0,
    "config.dumps": 3.0,
    # The full-screen chrome is redrawn on every fragment and every keystroke, so
    # its cost is paid per character the user reads. Measured 0.02 ms for the
    # chrome and 4 ms for 2000 streamed tokens on this machine.
    "tui.repaint.400": 2.0,
    "tui.welcome": 1.0,
    "tui.inline.2000": 40.0,
    "startup.import": 600.0,
    # The flag measured 23.1 ms on this machine, within 0.2 ms of bare
    # ``python -c pass`` (22.9 ms), so the interpreter *is* the cost. Budget
    # leaves room for a slow machine but not for importing the TUI stack,
    # which would add roughly 200 ms.
    "startup.version": 300.0,
}


def timed(fn, *, repeat: int = 5, warmup: int = 1) -> dict[str, float]:
    """Run ``fn`` ``repeat`` times and report median/mean/p95 in milliseconds."""
    for _ in range(warmup):
        fn()
    samples: list[float] = []
    for _ in range(repeat):
        gc.collect()
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    samples.sort()
    return {
        "median": statistics.median(samples),
        "mean": statistics.fmean(samples),
        "p95": samples[min(len(samples) - 1, int(len(samples) * 0.95))],
        "min": samples[0],
        "n": len(samples),
    }


def call(registry, name: str, args: dict):
    """Run one tool through the registry the way the agent does."""
    tool = registry.get(name)
    assert tool is not None, name
    return tool.run(args)


class Bench:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.data = root / "data"
        self.work = root / "work"
        self.data.mkdir(parents=True, exist_ok=True)
        self.work.mkdir(parents=True, exist_ok=True)
        self.results: list[dict] = []

    # --- fixtures ----------------------------------------------------
    def cfg(self) -> Config:
        cfg = Config()
        cfg.logging.data_dir = str(self.data)
        cfg.tools.workspace = str(self.work)
        cfg.brain.embeddings_url = ""
        cfg.journal.enabled = True
        return cfg

    def record(self, ident: str, unit: str, result: dict[str, float], note: str = "") -> None:
        budget = BUDGETS.get(ident)
        verdict = ""
        if budget is not None:
            verdict = "PASS" if result["median"] <= budget else "SLOW"
        self.results.append(
            {
                "id": ident,
                "unit": unit,
                "median_ms": round(result["median"], 3),
                "mean_ms": round(result["mean"], 3),
                "p95_ms": round(result["p95"], 3),
                "runs": result["n"],
                "budget_ms": budget,
                "verdict": verdict,
                "note": note,
            }
        )
        label = f"{ident:<24} {result['median']:>10.2f} {unit:<6}"
        extra = f"  budget {budget:g} => {verdict}" if budget else ""
        print(f"{label}{extra}{('  ' + note) if note else ''}")


def popen(args: list[str], repeat: int = 5) -> dict[str, float]:
    samples: list[float] = []
    for _ in range(repeat):
        start = time.perf_counter()
        proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=False)
        samples.append((time.perf_counter() - start) * 1000)
        if proc.returncode != 0:
            raise SystemExit(f"{args} failed: {proc.stderr[-500:]}")
    samples.sort()
    return {
        "median": statistics.median(samples),
        "mean": statistics.fmean(samples),
        "p95": samples[-1],
        "min": samples[0],
        "n": len(samples),
    }


def bench_startup(b: Bench) -> None:
    py = str(Path(sys.executable))
    b.record("startup.import", "ms", popen([py, "-c", "import hauhau.cli"]), "cold python -c import")
    b.record("startup.version", "ms", popen([py, "-m", "hauhau", "--version"]), "full CLI boot")
    out = subprocess.run(
        [py, "-X", "importtime", "-c", "import hauhau.cli"], capture_output=True, text=True, check=False
    )
    rows = []
    for line in out.stderr.splitlines():
        parts = line.split("|")
        if len(parts) != 3:
            continue
        try:
            cumulative = int(parts[1].strip())
        except ValueError:
            continue
        name = parts[2].strip()
        if name.startswith("hauhau") or name.split(".")[0] in {"prompt_toolkit", "rich", "textual"}:
            rows.append((cumulative, name))
    rows.sort(reverse=True)
    top = rows[:8]
    print("  import profile (cumulative ms): " + ", ".join(f"{n}={c / 1000:.1f}" for c, n in top))
    b.results.append({"id": "startup.imports", "import_profile": [(n, c) for c, n in top]})


def bench_hot_paths(b: Bench) -> None:
    clean = "The quick brown fox jumps over the lazy dog. " * 20
    dirty = ("ok\x1b[31mred\x1b[0m\n" * 20) + "\x00\x07\x7f"
    b.record("sanitize.1k", "ms", timed(lambda: ui.sanitize(clean), repeat=200, warmup=10), "1 KB clean")
    b.record("sanitize.escapes", "ms", timed(lambda: ui.sanitize(dirty), repeat=200, warmup=10), "1 KB with ESC/NUL")
    big = clean * 100
    b.record("sanitize.100k", "ms", timed(lambda: ui.sanitize(big), repeat=20), "100 KB chunk")

    cfg = b.cfg()
    audit = Audit(cfg.audit_path, "bench", enabled=False)

    def build() -> None:
        build_registry(cfg, audit)

    b.record("schema.build", "ms", timed(build, repeat=50, warmup=3), "registry + all tool schemas")
    registry = build_registry(cfg, audit)
    payload = json.dumps([t.schema() for t in registry.tools()])
    print(f"  tool schema payload: {len(payload)} bytes, {len(registry.tools())} tools")
    b.results.append({"id": "schema.size", "bytes": len(payload), "tools": len(registry.tools())})
    audit.close()


def bench_tools(b: Bench) -> None:
    cfg = b.cfg()
    audit = Audit(cfg.audit_path, "bench", enabled=False)
    registry = build_registry(cfg, audit)

    big = b.work / "big.txt"
    big.write_text("line of text for the benchmark run\n" * 33_000, encoding="utf-8")
    size_mb = big.stat().st_size / 1e6
    payload = "x" * 1_000_000
    many = b.work / "many"
    many.mkdir(exist_ok=True)
    for i in range(1000):
        (many / f"f{i:04d}.txt").write_text("alpha beta\n", encoding="utf-8")
    tree = b.work / "tree"
    for d in range(10):
        sub = tree / f"d{d}"
        sub.mkdir(parents=True, exist_ok=True)
        for f in range(20):
            (sub / f"f{f}.py").write_text("def alpha(x):\n    return x * 2\n" * 40, encoding="utf-8")

    b.record(
        "read.1mb",
        "ms",
        timed(lambda: call(registry, "read_file", {"path": str(big), "limit": 2000}), repeat=10),
        f"{size_mb:.1f} MB paged read",
    )
    b.record(
        "write.1mb",
        "ms",
        timed(lambda: call(registry, "write_file", {"path": str(b.work / "w.txt"), "content": payload}), repeat=10),
        "1 MB + snapshot",
    )
    b.record(
        "list.1000",
        "ms",
        timed(lambda: call(registry, "list_dir", {"path": str(many)}), repeat=10),
        "1000 entries",
    )
    b.record(
        "grep.200files",
        "ms",
        timed(lambda: call(registry, "grep", {"pattern": "return x", "path": str(tree)}), repeat=5),
        "200 x 1.6 KB files",
    )
    b.record(
        "shell.echo",
        "ms",
        timed(lambda: call(registry, "shell", {"cmd": "echo bench"}), repeat=10),
        "process spawn",
    )
    audit.close()


def bench_brain(b: Bench) -> None:
    cfg = b.cfg()
    audit = Audit(cfg.audit_path, "bench-brain", enabled=False)
    brain = Brain(cfg, audit)
    kinds = ["fact", "lesson", "preference", "project"]
    counter = {"i": 0}

    def write_one() -> None:
        i = counter["i"]
        counter["i"] += 1
        brain.remember(kinds[i % 4], f"memoria numero {i} om projekt alfa och verktyg beta", f"tag{i % 7}", 0.5)

    b.record("brain.write", "ms", timed(write_one, repeat=50, warmup=5))

    for _ in range(1000):
        write_one()
    total = brain.store.stats().get("total", 0)
    b.record(
        "brain.search.1k",
        "ms",
        timed(lambda: brain.recall("projekt alfa verktyg", 5, record=True), repeat=50, warmup=3),
        f"{total} rows",
    )
    b.record(
        "brain.context_block",
        "ms",
        timed(lambda: brain.context_block("projekt alfa verktyg"), repeat=50, warmup=3),
    )
    for _ in range(5000):
        write_one()
    b.record(
        "brain.search.10k",
        "ms",
        timed(lambda: brain.recall("projekt alfa verktyg", 5, record=True), repeat=30, warmup=3),
        f"{brain.store.stats().get('total', 0)} rows",
    )

    def vector_search() -> None:
        vector = [0.01 * (i % 64) for i in range(768)]
        brain.store.search("projekt alfa", 5, vector, record_use=False)

    b.record("brain.search.vector", "ms", timed(vector_search, repeat=5), "768-dim over all rows")
    brain.close()
    audit.close()


def bench_journal(b: Bench) -> None:
    journal = Journal(b.data / "journal.db")
    base = time.time() - 86400
    counter = {"i": 0}

    def add_batch() -> None:
        i = counter["i"]
        counter["i"] += 1
        journal.add(
            [
                Entry(
                    source="mail",
                    external_id=f"u{i}",
                    kind="email",
                    ts=base + i,
                    title=f"mote om budget {i}",
                    body="Vi ses klockan tio for att prata om projektet och nasta kvartal.",
                    people=[f"person{i % 20}@example.com"],
                )
            ]
        )

    b.record("journal.add", "ms", timed(add_batch, repeat=50, warmup=5))
    for _ in range(1000):
        add_batch()
    stats = journal.stats()
    b.record(
        "journal.search",
        "ms",
        timed(lambda: journal.search("budget"), repeat=50, warmup=3),
        f"1 000 entries, stats={sorted(stats)[:4]}",
    )
    journal.close()

    audit = Audit(b.data / "logs" / "audit2.jsonl", "bench-audit")
    b.record(
        "audit.log",
        "ms",
        timed(lambda: audit.log("tool", name="read_file", ok=True, chars=123), repeat=500, warmup=20),
        "hash-chained append",
    )
    audit.close()


def bench_session(b: Bench) -> None:
    messages = []
    for i in range(500):
        messages.append({"role": "user", "content": f"fraga {i} " + "x" * 120})
        messages.append({"role": "assistant", "content": f"svar {i} " + "y" * 240})
    blob = {"messages": messages, "meta": {"model": "bench"}}
    path = b.data / "sessions" / "bench.json"
    path.parent.mkdir(parents=True, exist_ok=True)

    def persist() -> None:
        _atomic_write(path, blob)

    b.record("session.persist", "ms", timed(persist, repeat=20), f"{len(messages)} messages")
    b.record("session.load", "ms", timed(lambda: _session_load(path), repeat=20))


def _atomic_write(path: Path, blob: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(blob, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _session_load(path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    msgs = data.get("messages") or []
    ok = 0
    for msg in msgs:
        if (
            isinstance(msg, dict)
            and msg.get("role") in {"user", "assistant", "tool"}
            and isinstance(msg.get("content"), str)
        ):
            ok += 1
    return ok


def bench_llm(b: Bench) -> None:
    client = LlamaClient("http://127.0.0.1:9", timeout=30.0)
    events = [
        f"data: {json.dumps({'choices': [{'index': 0, 'delta': {'content': 'tok '}}]})}\n".encode() for _ in range(2000)
    ]
    events.append(b"data: [DONE]\n")

    class Resp:
        def __iter__(self):
            return iter(events)

    b.record(
        "llm.parse.2000",
        "ms",
        timed(lambda: client._parse_stream(Resp(), None, None), repeat=10, warmup=2),
        "2000 SSE chunks",
    )

    # End-to-end over a real socket: what the model loop actually pays.
    import http.server
    import threading

    body = b"".join(events)

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            length = int(self.headers.get("content-length") or 0)
            self.rfile.read(length)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):  # quiet
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        live = LlamaClient(f"http://127.0.0.1:{server.server_address[1]}", timeout=30.0)

        def one_stream() -> None:
            seen = []
            live.chat([{"role": "user", "content": "hi"}], stream=True, on_token=seen.append)
            one_stream.tokens = len(seen)  # type: ignore[attr-defined]

        result = timed(one_stream, repeat=5, warmup=1)
        b.record(
            "llm.stream.2000",
            "ms",
            result,
            f"{getattr(one_stream, 'tokens', 0)} tokens over HTTP, single stream",
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def bench_prompt(b: Bench) -> None:
    """What the prompt costs on every step: assembly time and, more importantly,
    the prefill it causes."""
    from hauhau.agent import Agent
    from hauhau.llm import LlamaClient

    cfg = b.cfg()
    audit = Audit(cfg.audit_path, "bench-prompt", enabled=False)
    brain = Brain(cfg, audit)
    for i in range(60):
        brain.remember("fact", f"projekt alfa anvander verktyg {i} i workspace", "projekt", 0.6)
    registry = build_registry(cfg, audit, brain=brain)
    agent = Agent(cfg, LlamaClient("http://127.0.0.1:9"), registry, brain=brain, audit=audit)
    agent.messages = [
        {"role": "user", "content": "hur bygger jag om verktygsregistret?"},
        {"role": "assistant", "content": "Du anropar build_registry med cfg och audit."},
    ] * 6

    b.record(
        "prompt.assemble",
        "ms",
        timed(lambda: agent.system_prompt("hur bygger jag om verktygsregistret?"), repeat=50, warmup=3),
        "full system prompt",
    )
    slots = agent.slot_report("hur bygger jag om verktygsregistret?")
    total = sum(tokens for _, tokens in slots)
    print(f"  prompt budget: {total} tokens over {len(slots)} slots")
    for label, tokens in sorted(slots, key=lambda s: s[1], reverse=True)[:6]:
        print(f"    {label:<22}{tokens:>6} tokens")
    b.results.append({"id": "prompt.slots", "tokens": total, "slots": slots})
    brain.close()
    audit.close()


def bench_config(b: Bench) -> None:
    from hauhau import config as config_mod

    cfg = b.cfg()
    path = b.root / "config.toml"
    path.write_text(config_mod.dumps(cfg), encoding="utf-8")
    b.record("config.load", "ms", timed(lambda: config_mod.load(path), repeat=50, warmup=3), "full file")
    b.record("config.dumps", "ms", timed(lambda: config_mod.dumps(cfg), repeat=50, warmup=3))


def bench_tui(b: Bench) -> None:
    """The render path: one repaint of the chrome, and one streamed answer.

    Every measurement here is paid while the user is watching, so a regression
    is visible as lag rather than as a slow command.
    """
    from hauhau.tui import ScreenApp, ScreenUI, _Inline

    stats = {"name": "Hauhau", "model": "gemma-4-e2b", "ctx": "16k", "workspace": "~/HauHau-CLI"}

    def make(transcript: int) -> ScreenApp:
        ui = ScreenUI()
        app = ScreenApp(
            ui,
            submit=lambda text: None,
            restart_backend=lambda: None,
            should_exit=lambda: False,
            stats=lambda: dict(stats),
        )
        app._output_size = lambda: (100, 30)
        ui.first_turn = transcript == 0
        for index in range(transcript):
            ui.fragments.append(("", f"line {index} of a transcript with a few words on it\n"))
        return app

    first = make(0)
    b.record(
        "tui.welcome",
        "ms",
        timed(lambda: (first._header(), first._chat_view(), first._status()), repeat=50, warmup=3),
        "100x30, first screen",
    )
    full = make(400)
    b.record(
        "tui.repaint.400",
        "ms",
        timed(lambda: (full._header(), full._chat_view(), full._status()), repeat=50, warmup=3),
        "100x30, 400 lines",
    )
    tokens = ["Det är **däck", "** som gäller", " och `-q`", " döljer allt.\n"] * 500

    def stream() -> None:
        inline = _Inline()
        for token in tokens:
            inline.feed(token)

    b.record(
        "tui.inline.2000",
        "ms",
        timed(stream, repeat=10, warmup=2),
        "2000 tokens of Markdown",
    )


def _peak_mb() -> float:
    """Peak RSS in MB. macOS reports bytes, Linux kilobytes."""
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return raw / (1024 * 1024) if sys.platform == "darwin" else raw / 1024


def bench_rss() -> None:
    before = _peak_mb()
    cfg = Config()
    cfg.logging.data_dir = tempfile.mkdtemp()
    cfg.tools.workspace = cfg.logging.data_dir
    audit = Audit(cfg.audit_path, "rss", enabled=False)
    brain = Brain(cfg, audit)
    for i in range(200):
        brain.remember("fact", f"rss memoria {i} alfa beta gamma", "t", 0.5)
    registry = build_registry(cfg, audit, brain=brain)
    for _ in range(50):
        call(registry, "grep", {"pattern": "alfa", "path": str(Path(cfg.logging.data_dir))})
    after = _peak_mb()
    print(f"{'process.rss':<24} {after:>10.1f} MB peak (started {before:.1f} MB)")
    brain.close()
    audit.close()
    shutil.rmtree(cfg.logging.data_dir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--only", default="")
    args = parser.parse_args()

    root = Path(tempfile.mkdtemp(prefix="hauhau-bench-"))
    bench = Bench(root)
    sections = [
        ("startup", bench_startup),
        ("hot", bench_hot_paths),
        ("tools", bench_tools),
        ("brain", bench_brain),
        ("journal", bench_journal),
        ("session", bench_session),
        ("config", bench_config),
        ("tui", bench_tui),
        ("prompt", bench_prompt),
    ]
    started = time.perf_counter()
    try:
        for name, fn in sections:
            if args.only and args.only not in name:
                continue
            print(f"\n== {name} ==")
            fn(bench)
        if not args.only or "llm" in args.only:
            print("\n== llm ==")
            bench_llm(bench)
        if not args.only or "rss" in args.only:
            print("\n== rss ==")
            bench_rss()
    finally:
        shutil.rmtree(root, ignore_errors=True)

    elapsed = time.perf_counter() - started
    slow = [r for r in bench.results if r.get("verdict") == "SLOW"]
    if args.json:
        print(json.dumps({"results": bench.results, "elapsed_s": round(elapsed, 2)}, indent=2))
    print(f"\n{len(bench.results)} measurements in {elapsed:.1f}s; {len(slow)} over budget")
    for row in slow:
        print(f"  SLOW {row['id']}: {row['median_ms']} ms > {row['budget_ms']} ms")
    if args.gate and slow:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
