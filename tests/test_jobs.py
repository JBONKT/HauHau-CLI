from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hauhau.config import Config
from hauhau.tools.jobs import build


class JobTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Config()
        self.cfg.logging.data_dir = self.tmp.name
        self.job = build(self.cfg, None)[0].run

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_one_step_then_the_next(self) -> None:
        started = self.job({"action": "start", "title": "sök", "steps": "första frågan\nandra frågan"})
        self.assertTrue(started.ok)
        self.assertIn("step 1 of 2", started.content)
        self.assertIn("första frågan", started.content)
        nxt = self.job({"action": "finish", "text": "träff på sidan"})
        self.assertIn("step 2 of 2", nxt.content)
        self.assertIn("andra frågan", nxt.content)
        self.assertIn("träff på sidan", nxt.content)
        finished = self.job({"action": "finish"})
        self.assertIn("all 2 steps are done", finished.content)

    def test_a_step_keeps_a_leading_number(self) -> None:
        self.job({"action": "start", "steps": "2. hämta filen\n340 Nm från fabrik"})
        saved = Path(self.tmp.name, "jobs", "current.json").read_text(encoding="utf-8")
        self.assertIn("hämta filen", saved)
        self.assertIn("340 Nm från fabrik", saved)

    def test_finish_closes_the_step_and_returns_the_next(self) -> None:
        self.job({"action": "start", "steps": "första\nandra"})
        done = self.job({"action": "finish", "text": "träff"})
        self.assertIn("step 2 of 2", done.content)
        self.assertIn("träff", done.content)

    def test_empty_steps_fail(self) -> None:
        result = self.job({"action": "start", "steps": "\n  "})
        self.assertFalse(result.ok)

    def test_a_new_job_archives_the_open_one(self) -> None:
        self.job({"action": "start", "title": "gammal", "steps": "kvar"})
        self.job({"action": "start", "title": "ny", "steps": "nästa"})
        archives = list(Path(self.tmp.name, "jobs").glob("archive-*.json"))
        self.assertEqual(len(archives), 1)
        self.assertIn("gammal", archives[0].read_text(encoding="utf-8"))
        current = self.job({"action": "next"})
        self.assertIn("nästa", current.content)
