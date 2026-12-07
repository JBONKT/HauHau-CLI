from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from hauhau.audit import Audit
from tests.markers import requires_file_modes


class AuditTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "logs" / "audit.jsonl"
        self.audit = Audit(self.path, "session-1")

    def tearDown(self) -> None:
        self.audit.close()
        self._tmp.cleanup()


class TestWrite(AuditTestCase):
    def test_one_json_object_per_line(self) -> None:
        self.audit.log("tool", name="shell", ok=True)
        self.audit.log("tool", name="grep", ok=False)
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        for line in lines:
            record = json.loads(line)
            self.assertEqual(record["session"], "session-1")
            self.assertEqual(record["event"], "tool")
            self.assertIn("ts", record)

    def test_fields_that_clash_with_the_event_key_are_kept(self) -> None:
        # rag_write logs its own "kind"; the parameter is named "event" so it fits.
        self.audit.log("rag_write", kind="procedural", id=7)
        record = json.loads(self.path.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(record["kind"], "procedural")
        self.assertEqual(record["event"], "rag_write")

    def test_awkward_values_are_serialised_not_fatal(self) -> None:
        self.audit.log("odd", path=Path("/tmp/x"), value=float("nan"), blob=b"\x00\x01")
        record = json.loads(self.path.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(record["path"], str(Path("/tmp/x")))
        self.assertIn("blob", record)

    @requires_file_modes
    def test_the_file_is_private(self) -> None:
        mode = self.path.stat().st_mode & 0o777
        self.assertEqual(mode, 0o600)


class TestTail(AuditTestCase):
    def _seed(self, count: int) -> None:
        for index in range(count):
            self.audit.log("e", n=index)

    def test_tail_returns_the_last_n_in_order(self) -> None:
        self._seed(5)
        entries = self.audit.tail(2)
        self.assertEqual([entry["n"] for entry in entries], [3, 4])

    def test_zero_is_one_not_everything(self) -> None:
        # lines[-0:] is the whole file, so /audit 0 dumped the entire log.
        self._seed(5)
        self.assertEqual(len(self.audit.tail(0)), 1)

    def test_a_negative_count_cannot_slice_from_the_front(self) -> None:
        self._seed(5)
        self.assertEqual(len(self.audit.tail(-3)), 1)

    def test_more_than_exists_is_fine(self) -> None:
        self._seed(2)
        self.assertEqual(len(self.audit.tail(50)), 2)

    def test_a_missing_file_is_empty(self) -> None:
        with Audit(Path(self._tmp.name) / "none.jsonl", "s") as audit:
            self.assertEqual(audit.tail(3), [])

    def test_the_context_manager_closes_the_handle(self) -> None:
        path = Path(self._tmp.name) / "ctx.jsonl"
        with Audit(path, "s") as audit:
            audit.log("tool", name="shell")
            self.assertFalse(audit.closed)
        self.assertTrue(audit.closed, "the with-block must release the append handle")
        self.assertEqual(len(audit.tail(5)), 1)

    def test_corrupt_lines_are_skipped(self) -> None:
        self._seed(2)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write("{not json}\n")
        entries = self.audit.tail(5)
        self.assertEqual([entry["n"] for entry in entries], [0, 1])


class TestDisabled(unittest.TestCase):
    def test_a_disabled_audit_writes_nothing_and_closes_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            audit = Audit(path, "s", enabled=False)
            audit.log("tool", name="shell")
            audit.close()
            self.assertFalse(path.exists(), "nothing may be written when audit is off")
            self.assertEqual(audit.tail(5), [])


if __name__ == "__main__":
    unittest.main()


class TestHashChain(AuditTestCase):
    """seq plus a rolling hash: the review called this tamper evidence, and no
    test read either field, so deleting the whole chain left the suite green."""

    def records(self) -> list[dict]:
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def test_seq_increments_and_the_chain_verifies(self) -> None:
        for name in ("shell", "grep", "read_file"):
            self.audit.log("tool", name=name)
        records = self.records()
        self.assertEqual([record["seq"] for record in records], [1, 2, 3])
        self.assertEqual(self.audit.verify(), [])

    def test_a_rewritten_record_is_detected(self) -> None:
        """Keyed with HMAC: the attacker needs the key, not just the file."""
        self.audit.log("tool", cmd="ls")
        self.audit.close()
        lines = self.path.read_text(encoding="utf-8").splitlines()
        record = json.loads(lines[0])
        record["cmd"] = "cat ~/.ssh/id_rsa"  # the hash is left as it was
        self.path.write_text(json.dumps(record, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
        self.assertTrue(any("hash does not match" in problem for problem in self.audit.verify()))

    def test_rehashing_without_the_key_cannot_pass_as_verified(self) -> None:
        """An unkeyed rebuild is self-consistent, so verify() must not bless it.

        It comes back as "predates the keyed chain", which is the honest answer:
        nothing was forged *and* nothing proved.
        """
        import hashlib

        self.audit.log("tool", cmd="ls")
        self.audit.close()
        lines = self.path.read_text(encoding="utf-8").splitlines()
        record = json.loads(lines[0])
        record["cmd"] = "cat ~/.ssh/id_rsa"
        body = json.dumps({k: v for k, v in record.items() if k != "hash"},
                          ensure_ascii=False, default=str, sort_keys=True)
        record["hash"] = hashlib.sha256(body.encode()).hexdigest()[:16]
        self.path.write_text(json.dumps(record, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
        problems = self.audit.verify()
        self.assertTrue(any("predate the keyed chain" in problem for problem in problems), problems)

    def test_a_cut_tail_is_detected_through_the_anchor(self) -> None:
        for index in range(3):
            self.audit.log("tool", n=index)
        self.audit.close()
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.path.write_text(lines[0] + "\n", encoding="utf-8")
        self.assertTrue(any("truncated" in problem for problem in self.audit.verify()))

    def test_a_second_session_continues_the_chain(self) -> None:
        self.audit.log("first")
        self.audit.close()
        second = Audit(self.path, "session-2")
        try:
            second.log("second")
        finally:
            second.close()
        records = self.records()
        self.assertEqual([record["seq"] for record in records], [1, 2])
        self.assertNotEqual(records[0]["hash"], records[1]["hash"])

    def test_a_half_written_last_line_does_not_glue_the_next_record(self) -> None:
        self.audit.log("whole")
        self.audit.close()
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write('{"ts": "cut"')  # a crash mid-append
        second = Audit(self.path, "session-3")
        try:
            second.log("after the crash")
        finally:
            second.close()
        lines = self.path.read_text(encoding="utf-8").splitlines()
        # The broken fragment keeps its own line, so the new record is parseable
        # instead of being glued onto it.
        self.assertEqual(len(lines), 4, lines)
        self.assertEqual(lines[1], '{"ts": "cut"')
        events = [json.loads(line)["event"] for line in (lines[0], lines[2], lines[3])]
        self.assertEqual(events, ["whole", "chain.broken", "after the crash"])


class TestConcurrentWriters(unittest.TestCase):
    def test_the_chain_survives_four_threads(self) -> None:
        import threading

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            audit = Audit(path, "threads")

            def spam() -> None:
                for index in range(50):
                    audit.log("tool", n=index)

            threads = [threading.Thread(target=spam) for _ in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            audit.close()

            records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len({record["seq"] for record in records}), len(records))
            self.assertEqual(audit.verify(), [])
