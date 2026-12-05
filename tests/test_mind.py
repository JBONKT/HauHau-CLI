"""Short-term rows, long-term notes, corrections, and the sleep pass."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hauhau.brain import Brain
from hauhau.brain.store import MemoryStore
from hauhau.config import Config


class TestTiers(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self._tmp.name) / "brain.db", 30.0, 0.55, 0.55)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_a_negation_closes_the_old_row(self) -> None:
        first, _ = self.store.write("semantic", "The deploy always runs the tests with pytest.")
        second, created = self.store.write("semantic", "The deploy never runs the tests with pytest.")
        self.assertTrue(created)
        self.assertNotEqual(first, second)
        live = self.store.search("deploy tests pytest", k=5)
        self.assertEqual([hit.id for hit in live], [second])
        self.assertEqual(self.store.stats()["closed"], 1)

    def test_a_different_port_stays_a_second_fact(self) -> None:
        self.store.write("semantic", "The staging database listens on port 5432.")
        _, created = self.store.write("semantic", "The staging database listens on port 5433.")
        self.assertTrue(created)
        self.assertEqual(self.store.stats()["closed"], 0)
        self.assertEqual(len(self.store.search("staging database port", k=5)), 2)

    def test_prune_keeps_long_term_notes(self) -> None:
        row_id, _ = self.store.write("semantic", "The repo is /Users/johan/Documents/hauhau-cli.", importance=0.01)
        self.store.promote(row_id)
        self.store.db.execute("UPDATE memories SET created_at = 0, last_used_at = 0 WHERE id = ?", (row_id,))
        self.store.db.commit()
        self.assertEqual(self.store.prune(), 0)
        self.assertEqual(self.store.stats()["long"], 1)

    def test_sleep_folds_three_episodes(self) -> None:
        for when in ("today", "yesterday", "again"):
            self.store.write(
                "episodic", f"Johan asked about the Caddy brakes and the front discs {when}."
            )
        self.assertEqual(len(self.store.sleep()), 1)
        self.assertEqual(self.store.stats()["long"], 1)
        hits = self.store.search("Caddy brakes", k=3, tier="long")
        self.assertTrue(hits)
        self.assertIn("Consolidated", hits[0].text)

    def test_closed_copies_do_not_hide_the_live_row(self) -> None:
        live, _ = self.store.write("semantic", "The garage door code is posted on the box in the hall.")
        now = 1_700_000_000.0
        for index in range(70):
            self.store.db.execute(
                "INSERT INTO memories (kind, text, tags, norm_hash, importance, uses,"
                " created_at, last_used_at, valid_to)"
                " VALUES ('semantic', ?, '', ?, 0.9, 0, ?, ?, ?)",
                ("garage door code", f"closed-{index}", now, now, now),
            )
        self.store.db.commit()
        hits = self.store.search("garage door code", k=3)
        self.assertIn(live, [hit.id for hit in hits])
        self.assertTrue(all(hit.id == live or "posted" in hit.text for hit in hits))

    def test_the_new_row_is_what_supersedes_the_old(self) -> None:
        first, _ = self.store.write("semantic", "The deploy always runs the tests with pytest.")
        second, _ = self.store.write("semantic", "The deploy never runs the tests with pytest.")
        row = self.store.db.execute("SELECT supersedes FROM memories WHERE id = ?", (second,)).fetchone()
        self.assertEqual(row["supersedes"], first)

    def test_sleep_writes_the_long_note_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config()
            cfg.logging.data_dir = tmp
            cfg.brain.embeddings_url = ""
            cfg.brain.dedupe_jaccard = 0.55
            cfg.brain.dedupe_containment = 0.55
            brain = Brain(cfg)
            for when in ("today", "yesterday", "again"):
                brain.remember(
                    "episodic",
                    f"Johan asked about the Caddy brakes and the front discs {when}.",
                )
            self.assertEqual(brain.sleep(), 1)
            notes = list((Path(tmp) / "mind" / "long").glob("*.md"))
            self.assertEqual(len(notes), 1)
            self.assertIn("Consolidated", notes[0].read_text(encoding="utf-8"))
            brain.close()


class TestFiles(unittest.TestCase):
    def test_promote_writes_a_markdown_note_and_core_is_created(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config()
            cfg.logging.data_dir = tmp
            cfg.brain.embeddings_url = ""
            brain = Brain(cfg)
            row_id, _ = brain.remember("semantic", "Long-term notes live in mind/long.", importance=0.8)
            path = brain.promote(row_id)
            self.assertTrue(Path(path).is_file())
            self.assertIn("CORE", brain.core_block())
            self.assertIn("mind/long", Path(path).read_text(encoding="utf-8"))
            brain.close()
