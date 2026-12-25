from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from salad_studio.web.actions import Registry
from salad_studio.web import server_actions


class FakeServer:
    pid = 123
    run_token = "page-token"


class FakeStudio:
    server = FakeServer()
    launched_by = "cli"
    port = 4567


class ServerActionsTest(unittest.TestCase):
    def setUp(self):
        self.table = Registry()
        server_actions.register_server_actions(self.table, FakeStudio())

    def test_identity_and_attach(self):
        result = self.table.call("server.identity", {})
        self.assertIsNone(result.error)
        self.assertIn("server_version", result.data)
        self.assertIn("capabilities", result.data)
        attach = self.table.call("server.attach", {})
        self.assertIn("token=page-token", attach.data["url"])
        self.assertEqual(attach.data["port"], 4567)

    def test_status_and_shutdown(self):
        status = self.table.call("server.status", {})
        self.assertTrue(status.data["running"])
        refused = self.table.call("server.shutdown", {"mode": "refuse"})
        self.assertFalse(refused.data["ok"])
        stopped = self.table.call("server.shutdown", {"mode": "force"})
        self.assertEqual(stopped.data["state"], "stopped")


if __name__ == "__main__":
    unittest.main()
