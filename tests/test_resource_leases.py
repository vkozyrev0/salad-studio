from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import resource_leases as leases
import state_db


class ResourceLeaseTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.conn = state_db.init_path(Path(self._td.name) / "state.sqlite3")
        self.repo = leases.LeaseRepository(self.conn)
        leases.clear_single_flight()

    def tearDown(self):
        self.conn.close()
        leases.clear_single_flight()

    def test_upsert_and_idle_decision(self):
        self.repo.upsert_lease(provider="salad", resource_id="g1", profile="p", endpoint="https://g", gateway="https://g", timeout_s=60, now=100)
        decisions = self.repo.evaluate_idle(now=170)
        self.assertEqual(decisions[0]["decision"], "stop")
        self.assertEqual(decisions[0]["reason"], "idle")

    def test_ceiling_overrides_busy_predicate(self):
        self.repo.upsert_lease(provider="salad", resource_id="g1", profile="p", endpoint="https://g", gateway="https://g", timeout_s=9999, now=0)
        self.conn.execute("UPDATE resources SET expires_at=50 WHERE resource_id='g1'")
        op = state_db.insert_operation(self.conn, "job", state="running")
        self.conn.execute("INSERT INTO jobs(operation_id, state, target_resource_id, created_at, updated_at) VALUES(?,?,?,?,?)", (op, "running", "g1", 0, 0))
        self.conn.commit()
        self.assertTrue(self.repo.is_busy("salad", "g1"))
        decision = self.repo.evaluate_idle(now=100)[0]
        self.assertEqual(decision["decision"], "stop")
        self.assertEqual(decision["reason"], "ceiling")

    def test_manual_lease_is_never_stopped(self):
        self.repo.upsert_lease(provider="salad", resource_id="g1", profile="p", endpoint="https://g", started_by_app=False, timeout_s=1, now=0)
        decision = self.repo.evaluate_idle(now=100)[0]
        self.assertEqual(decision["decision"], "skip")
        self.assertEqual(decision["reason"], "manual_unowned")

    def test_destroy_state_retry_and_abandon_ack(self):
        self.repo.upsert_lease(provider="vast", resource_id="1", profile="p", endpoint="e", now=0)
        for _ in range(6):
            row = self.repo.mark_destroy_attempt("vast", "1", "requested", now=10)
        self.assertEqual(row["destroy_state"], "abandoned")
        self.assertEqual(len(self.repo.is_unhealthy_abandoned()), 1)
        self.assertEqual(self.repo.active_for_exit(), [])
        ack = self.repo.acknowledge_abandoned("vast", "1", now=20)
        self.assertEqual(ack["destroy_state"], "acknowledged_abandoned")
        self.assertEqual(self.repo.is_unhealthy_abandoned(), [])

    def test_single_flight_claim_release(self):
        key = leases.single_flight_key("salad", profile="p")
        self.assertTrue(leases.claim_single_flight(key))
        self.assertFalse(leases.claim_single_flight(key))
        leases.release_single_flight(key)
        self.assertTrue(leases.claim_single_flight(key))

    def test_reconcile_legacy_moves_row_and_retires_old_key(self):
        self.repo.upsert_lease(provider="salad", resource_id="legacy:p", profile="p", endpoint="https://g", gateway="https://g", now=0)
        self.assertTrue(self.repo.reconcile_legacy("salad", "legacy:p", "real-1"))
        self.assertIsNone(self.repo.get("salad", "legacy:p"))
        self.assertIsNotNone(self.repo.get("salad", "real-1"))


if __name__ == "__main__":
    unittest.main()
