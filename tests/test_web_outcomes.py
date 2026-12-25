from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from salad_studio.web import outcomes


class OutcomeEnvelopeTest(unittest.TestCase):
    def test_error_envelope_fields_and_exit_map(self):
        env = outcomes.error_envelope("lock_busy", "busy", retryable=True, phase="execute")
        for key in ("code", "kind", "message", "phase", "retryable", "side_effect_certainty", "correlation_id", "idempotency_key"):
            self.assertIn(key, env)
        self.assertEqual(outcomes.exit_code_for("lock_busy"), 1)
        self.assertEqual(outcomes.exit_code_for("confirmation_stale"), 3)
        self.assertEqual(outcomes.exit_code_for("version_skew"), 7)
        self.assertEqual(outcomes.exit_code_for("doctor_unhealthy"), 9)

    def test_outcome_from_reply_variants(self):
        self.assertEqual(outcomes.outcome_from_reply({"ok": True}), "success")
        self.assertEqual(outcomes.outcome_from_reply({"ok": True, "pending": True}), "pending")
        self.assertEqual(outcomes.outcome_from_reply({"ok": False, "errorDetail": {"kind": "confirmation_required"}}), "confirmation_required")
        self.assertEqual(outcomes.outcome_from_reply({"ok": False, "errorDetail": {"kind": "refused"}}), "refused")

    def test_from_action_error_carries_fields(self):
        from salad_studio.web.actions import ActionError
        env = outcomes.from_action_error(ActionError("bad_payload", "x"), correlation_id="c1")
        self.assertEqual(env["kind"], "bad_payload")
        self.assertEqual(env["correlation_id"], "c1")
