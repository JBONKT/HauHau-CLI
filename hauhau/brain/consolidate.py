"""Fold repeated short episodes into one long note.

Lives outside the store so the grouping pass is not a second insert path and
does not push the store module over a thousand lines. The note is written
with ``MemoryStore.write`` and the episodes are closed in the same commit.
"""

from __future__ import annotations

import time

from ..util import jaccard, tokens_of


def consolidate(store) -> list[dict]:
    """Three or more similar short episodes become one long semantic row.

    The newest wording is kept. The episodes stay in the table, closed.
    Returns the new rows so the caller can write the markdown files.
    """
    rows = list(
        store.db.execute(
            "SELECT id, text FROM memories WHERE kind = 'episodic' AND tier = 'short' "
            "AND valid_to IS NULL ORDER BY created_at ASC"
        )
    )
    used: set[int] = set()
    notes: list[dict] = []
    now = time.time()
    for row in rows:
        if int(row["id"]) in used:
            continue
        tokens = tokens_of(row["text"])
        if len(tokens) < 3:
            continue
        group = [row]
        for other in rows:
            if int(other["id"]) in used or int(other["id"]) == int(row["id"]):
                continue
            other_tokens = tokens_of(other["text"])
            if other_tokens and jaccard(tokens, other_tokens) >= store.dedupe_jaccard:
                group.append(other)
        if len(group) < 3:
            continue
        newest = group[-1]
        new_id, created = store.write(
            "semantic",
            "Consolidated from repeated episodes: " + newest["text"],
            tags="consolidated",
            importance=0.7,
            merge=False,
            commit=False,
        )
        if not created:
            continue
        store.db.execute(
            "UPDATE memories SET tier = 'long', supersedes = ? WHERE id = ?",
            (int(newest["id"]), new_id),
        )
        for item in group:
            store._invalidate(int(item["id"]), now)
            used.add(int(item["id"]))
        # write() did not commit, so the note and the closed episodes land together.
        store.db.commit()
        saved = store.db.execute("SELECT text, tags FROM memories WHERE id = ?", (new_id,)).fetchone()
        notes.append(
            {
                "id": new_id,
                "kind": "semantic",
                "text": saved["text"],
                "tags": saved["tags"],
            }
        )
    return notes
