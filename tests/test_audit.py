from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import audit
import state_db


class AuditTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.conn = state_db.init_path(Path(self._td.name) / "state.sqlite3")
        self.out = Path(self._td.name) / "audit.jsonl"

    def tearDown(self):
        self.conn.close()

    def test_pre_effect_outbox_and_export(self):
        row = audit.audit_row(action="config.rent_offer", outcome="intent", correlation_id="c1")
        seq = audit.write_pre_effect(self.conn, row)
        self.assertEqual(seq, 1)
        written = audit.export_once(self.conn, self.out)
        self.assertEqual(written, 1)
        text = self.out.read_text(encoding="utf-8")
        self.assertIn('"action": "config.rent_offer"', text)
        self.assertEqual(state_db.unexported_outbox(self.conn), [])

    def test_rotation_keeps_bounded_files(self):
        for i in range(5):
            audit.export_once(self.conn, self.out)
            state_db.insert_outbox(self.conn, {"event_id": f"e{i}", "action": f"a{i}"})
            self.conn.commit()
            audit.export_once(self.conn, self.out, rotate_bytes=1, rotate_count=3)
        files = sorted(p.name for p in self.out.parent.glob("audit.jsonl*"))
        self.assertLessEqual(len(files), 4)


class AuditExporterTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.db = Path(self._td.name) / "state.sqlite3"
        self.conn = state_db.init_path(self.db)
        self.out = Path(self._td.name) / "audit-export.jsonl"

    def tearDown(self):
        self.conn.close()

    def test_fail_closed_raises_on_insert_failure(self):
        from unittest import mock
        with mock.patch.object(state_db, "insert_outbox", side_effect=OSError("disk full")):
            with self.assertRaises(audit.AuditError):
                audit.write_pre_effect(self.conn, audit.audit_row(action="x"))

    def test_exporter_thread_exports_pending_rows(self):
        state_db.insert_outbox(self.conn, {"event_id": "e1", "action": "rent"})
        self.conn.commit()
        exporter = audit.OutboxExporter(self.db, self.out, interval_s=0.05).start()
        try:
            import time
            deadline = time.time() + 3
            while time.time() < deadline and not self.out.is_file():
                time.sleep(0.02)
        finally:
            exporter.stop()
        self.assertTrue(self.out.is_file())
        self.assertIn("rent", self.out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
