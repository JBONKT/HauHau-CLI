"""Session-internal learning: patterns, rewards, pause, and reset.

Nothing here is trained into the model. Pause and reset drop this session's
policy and typing patterns. The long-term brain is left alone.
"""

from __future__ import annotations

import contextlib
import json
import random
from pathlib import Path

from .errors import classify
from .review import Verdict, judge

_PATTERN_LIMIT = 200
_ACTIONS = ("change-approach", "other-tool", "smaller-input")


class RalphSession:
    def __init__(self, data_dir: Path | str | None, *, explore: float = 0.1) -> None:
        self.paused = False
        self.last_note = ""
        self.last_reward = 0.0
        self._attempts: dict[tuple[str, str], int] = {}
        self._rewards: dict[tuple[str, str], list[float]] = {}
        self._preferred: dict[str, str] = {}
        self._changes: list[str] = []
        self._patterns: list[str] = []
        self._rng = random.Random(0)
        self.explore = explore
        self.dir: Path | None = None
        root = Path(data_dir) if data_dir else None
        if root is not None and root.exists():
            try:
                folder = root / "ralph"
                folder.mkdir(exist_ok=True)
                self.dir = folder
            except OSError:
                self.dir = None
        self._load()

    def begin_turn(self) -> None:
        self._attempts.clear()

    def observe_input(self, text: str) -> None:
        """Remember a typed task so the next prefix can finish it."""
        if self.paused:
            return
        line = " ".join((text or "").split())
        if len(line) < 4 or line.startswith("/"):
            return
        if line in self._patterns:
            self._patterns.remove(line)
        self._patterns.append(line)
        del self._patterns[:-_PATTERN_LIMIT]
        self._save_patterns()

    def lines(self) -> list[str]:
        return list(self._patterns)

    def review_failure(self, tool: str, content: str, call_key: str) -> Verdict:
        kind = classify(content)
        key = (tool, call_key)
        count = self._attempts.get(key, 0) + 1
        self._attempts[key] = count
        verdict = judge(kind, count, tool)
        self.last_note = verdict.note
        if not self.paused:
            state = f"fail:{kind}"
            choice = self.prefer(state, list(_ACTIONS))
            self._reward(state, choice, -0.4 if count > 1 else -0.2)
            if "policy:" not in verdict.note:
                verdict = Verdict(
                    verdict.accept,
                    verdict.kind,
                    verdict.attempts,
                    f"{verdict.note}; policy: {choice}",
                )
                self.last_note = verdict.note
        return verdict

    def finish_turn(self, *, accepted: bool, acted: bool, task: str) -> None:
        if self.paused:
            return
        if accepted and acted:
            reward = 1.0
            action = "finish"
        elif accepted:
            reward = 0.4
            action = "answer"
        else:
            reward = -1.0
            action = "abort"
        self._reward(f"task:{_bucket(task)}", action, reward)
        self.last_reward = reward

    def prefer(self, state: str, actions: list[str]) -> str:
        """Highest mean reward, with a fixed share of exploration."""
        if not actions:
            raise ValueError("no actions")
        best = max(actions, key=lambda action: (self._mean(state, action), -actions.index(action)))
        choice = self._rng.choice(actions) if self._rng.random() < self.explore else best
        previous = self._preferred.get(state)
        if previous != choice:
            self._changes.append(f"{state}: {previous or '—'} → {choice}")
            self._preferred[state] = choice
            self._append_policy({"state": state, "action": choice, "change": True})
        return choice

    def pause(self) -> None:
        self.paused = True
        self._save_gate()

    def resume(self) -> None:
        self.paused = False
        self._save_gate()

    def reset(self) -> None:
        """Drop session policy and typing patterns. Does not touch the brain."""
        self.paused = False
        self.last_note = ""
        self.last_reward = 0.0
        self._attempts.clear()
        self._rewards.clear()
        self._preferred.clear()
        self._changes.clear()
        self._patterns.clear()
        if self.dir is not None:
            for name in ("policy.jsonl", "patterns.json", "gate.json"):
                with contextlib.suppress(OSError):
                    (self.dir / name).unlink()

    def recent_changes(self, limit: int = 8) -> list[str]:
        return self._changes[-limit:]

    def _mean(self, state: str, action: str) -> float:
        values = self._rewards.get((state, action))
        if not values:
            return 0.0
        return sum(values) / len(values)

    def _reward(self, state: str, action: str, reward: float) -> None:
        self._rewards.setdefault((state, action), []).append(reward)
        self._append_policy({"state": state, "action": action, "reward": reward})

    def _append_policy(self, row: dict) -> None:
        if self.dir is None:
            return
        try:
            with (self.dir / "policy.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            return

    def _save_patterns(self) -> None:
        if self.dir is None:
            return
        try:
            (self.dir / "patterns.json").write_text(
                json.dumps(self._patterns, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
        except OSError:
            return

    def _save_gate(self) -> None:
        if self.dir is None:
            return
        try:
            (self.dir / "gate.json").write_text(
                json.dumps({"paused": self.paused}),
                encoding="utf-8",
            )
        except OSError:
            return

    def _load(self) -> None:
        if self.dir is None:
            return
        gate = self.dir / "gate.json"
        patterns = self.dir / "patterns.json"
        try:
            if gate.is_file():
                payload = json.loads(gate.read_text(encoding="utf-8"))
                self.paused = bool(payload.get("paused"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            self.paused = False
        try:
            if patterns.is_file():
                payload = json.loads(patterns.read_text(encoding="utf-8"))
                if isinstance(payload, list):
                    self._patterns = [str(item) for item in payload if isinstance(item, str)][-_PATTERN_LIMIT:]
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            self._patterns = []


def _bucket(task: str) -> str:
    words = (task or "").casefold().split()
    return " ".join(words[:4]) or "empty"
