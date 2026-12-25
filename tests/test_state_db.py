from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import state_db


class StateDbTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.path = Path(self._td.name) / "state.sqlite3"
        self.conn = state_db.init_path(self.path)

    def tearDown(self):
        self.conn.close()

    def test_init_schema_and_allocator(self):
        self.assertEqual(state_db.meta_get(self.conn, "schema_version"), str(state_db.SCHEMA_VERSION))
        op1 = state_db.insert_operation(self.conn, "job", state="queued")
        op2 = state_db.insert_operation(self.conn, "async_action")
        self.assertEqual((op1, op2), (1, 2))

    def test_settings_roundtrip(self):
        state_db.setting_set(self.conn, "profile:x:autostart", "true")
        self.assertEqual(state_db.setting_get(self.conn, "profile:x:autostart"), "true")

    def test_outbox_insert_and_export_mark(self):
        seq = state_db.insert_outbox(self.conn, {"event_id": "e1", "action": "x"})
        self.conn.commit()
        rows = state_db.unexported_outbox(self.conn)
        self.assertEqual([r["seq"] for r in rows], [seq])
        state_db.mark_outbox_exported(self.conn, [seq])
        self.assertEqual(state_db.unexported_outbox(self.conn), [])

    def test_readonly_connection(self):
        state_db.insert_operation(self.conn, "job")
        self.conn.commit()
        ro = state_db.connect(self.path, readonly=True)
        try:
            self.assertEqual(ro.execute("SELECT COUNT(*) FROM operations").fetchone()[0], 1)
            with self.assertRaises(Exception):
                ro.execute("INSERT INTO settings(key,value) VALUES('x','y')")
        finally:
            ro.close()


class StateDbMigrationAndPruneTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.conn = state_db.init_path(Path(self._td.name) / "state.sqlite3")

    def tearDown(self):
        self.conn.close()

    def test_apply_migrations_reports_current(self):
        self.assertEqual(state_db.apply_migrations(self.conn), [])
        self.conn.execute("UPDATE meta SET value='0' WHERE key='schema_version'")
        self.conn.commit()
        self.assertTrue(state_db.apply_migrations(self.conn))

    def test_prune_finished_removes_old_rows(self):
        op_id = state_db.insert_operation(self.conn, "job", state="succeeded", finished_at=1.0)
        self.conn.execute("INSERT INTO jobs(operation_id, state, finished_at, created_at, updated_at) VALUES(?,?,?,?,?)", (op_id, "succeeded", 1.0, 1.0, 1.0))
        self.conn.commit()
        counts = state_db.prune_finished(self.conn, now=1000000.0)
        self.assertEqual(counts["jobs"], 1)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM operations WHERE id=?", (op_id,)).fetchone()[0], 0)

    def test_legacy_import_runs_once_and_reserves_ids(self):
        data = {"records": [{"profile": "p", "gateway": "https://g", "started_by_app": True}], "finished": [{"id": 7, "state": "accepted"}]}
        first = state_db.import_legacy_queue(self.conn, data)
        second = state_db.import_legacy_queue(self.conn, data)
        self.assertEqual(first["finished"], 1)
        self.assertEqual(second["skipped"], 1)
        self.assertEqual(state_db.meta_get(self.conn, "next_operation_id"), "8")
        self.assertEqual(state_db.setting_get(self.conn, "migration:queue_imported"), "1")

    def test_recovery_report_roundtrip(self):
        rid = state_db.record_recovery_report(self.conn, "inc", {"ok": True})
        row = self.conn.execute("SELECT report_json FROM recovery_reports WHERE id=?", (rid,)).fetchone()
        self.assertIn('"ok": true', row[0])


if __name__ == "__main__":
    unittest.main()
