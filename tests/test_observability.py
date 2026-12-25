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
import trace as trace_mod
from salad_studio.web.events import Hub, Subscription
from salad_studio.web.health import HealthSnapshot


class ObservabilityTest(unittest.TestCase):
    def test_trace_context_and_child(self):
        tr = trace_mod.new_trace(channel="cli", invocation_id="inv-1", server_incarnation="inc")
        child = trace_mod.child(tr, operation_id=42, attempt_id=1)
        self.assertEqual(child.correlation_id, tr.correlation_id)
        self.assertEqual(child.operation_id, 42)
        self.assertEqual(tr.server_incarnation, "inc")

    def test_health_snapshot_tick_and_fields(self):
        health = HealthSnapshot()
        health.record_tick(0.25)
        snap = health.snapshot()
        self.assertIn("core_lag_s", snap)
        self.assertEqual(snap["core_lag_s"], 0.25)
        self.assertIn("last_tick_at", snap)

    def test_hub_drop_counter_and_traced_publish(self):
        hub = Hub()
        sub = hub.subscribe()
        sub2 = Subscription(limit=1)
        hub._subs.add(sub2)
        hub.publish_traced("status", {"state": "running"}, trace={"correlation_id": "c1", "job_id": "7"})
        name, data = sub.take(1.0)
        self.assertEqual(name, "status")
        self.assertEqual(data["correlation_id"], "c1")
        self.assertEqual(data["job_id"], "7")
        hub.publish("status", {"n": 1})
        hub.publish("status", {"n": 2})
        self.assertGreaterEqual(sub2.dropped, 1)
        self.assertGreaterEqual(hub.drops, 1)
        hub.unsubscribe(sub)

    def test_recovery_report_and_outbox_lag_inputs(self):
        with tempfile.TemporaryDirectory() as td:
            conn = state_db.init_path(Path(td) / "state.sqlite3")
            try:
                rid = state_db.record_recovery_report(conn, "inc", {"resumed_jobs": []})
                self.assertGreater(rid, 0)
                state_db.insert_outbox(conn, {"event_id": "e1", "action": "x"})
                conn.commit()
                self.assertEqual(len(state_db.unexported_outbox(conn)), 1)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
