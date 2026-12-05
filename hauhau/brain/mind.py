"""Files behind the memory: a core block, and long-term notes that stay.

Short-term rows live in SQLite and can be pruned. A promoted row is also a
Markdown file under ``mind/long``, so it can be opened in Obsidian and is not
the thing ``/prune`` is allowed to delete.
"""

from __future__ import annotations

import re
from pathlib import Path

CORE_NAME = "CORE.md"

DEFAULT_CORE = """\
# Core

Johan runs Hauhau on this Mac. Repo: /Users/johan/Documents/hauhau-cli. Data: ~/.hauhau.
Answer with the result first, short, in Johan's language. Call tools. Do not invent their output.
A greeting is not a task.

Memory has two layers. Short-term rows are searched on every turn (at most 5, 2000 characters)
and /prune may drop the ones never reused. Long-term notes in mind/long stay.
This file is always in the prompt. Edit it to change a standing fact.
"""


def _safe(text: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f]+", " ", text).strip()


class Mind:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.long_dir = root / "long"

    def core_text(self) -> str:
        path = self.root / CORE_NAME
        if not path.is_file():
            self.root.mkdir(parents=True, exist_ok=True)
            path.write_text(DEFAULT_CORE, encoding="utf-8")
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return ""
        # Standing rules (search, jobs, the screen) have to survive the cut.
        # 2200 characters is about 550 tokens, still smaller than one skill body.
        return _safe(text)[:2200]

    def write_long(self, row_id: int, kind: str, text: str, tags: str = "") -> Path:
        self.long_dir.mkdir(parents=True, exist_ok=True)
        path = self.long_dir / f"{row_id}.md"
        body = (
            "---\n"
            f"id: {row_id}\n"
            f"kind: {kind}\n"
            f"tags: {tags}\n"
            "tier: long\n"
            "---\n\n"
            f"{text.strip()}\n"
        )
        path.write_text(body, encoding="utf-8")
        return path
