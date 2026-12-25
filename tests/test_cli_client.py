from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from salad_studio import cli_client
from salad_studio.web import runtime
from tests._studio import Studio


class CliClientTest(unittest.TestCase):
    def setUp(self):
        self.made = Studio()
        self.addCleanup(self.made.stop)
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        record = {"port": self.made.port, "pid": 123, "version": "0.1.0", "schema_version": 1, "launched_by": "ui"}
        runtime.write_runtime_record(record, self.root / "studio-runtime.json")
        self._env = mock.patch.dict(__import__("os").environ, {"SACLI_SERVER_URL": self.made.base, "SACLI_API_KEY": self.made.token, "SACLI_STORE_ROOT": str(self.root)}, clear=False)
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_runtime_record_and_action_call(self):
        with mock.patch.object(runtime, "runtime_record_path", return_value=self.root / "studio-runtime.json"):
            self.assertEqual(cli_client.server_url(), self.made.base)
            client = cli_client.ApiClient(key=self.made.token)
            reply = client.action("server", "identity", {})
            self.assertTrue(reply["ok"])
            self.assertIn("server_version", reply.get("result") or reply.get("data") or reply)

    def test_static_key_auth_and_unauthorized(self):
        client = cli_client.ApiClient(key=self.made.token)
        self.assertTrue(client.action("server", "status", {})["ok"])
        bad = cli_client.ApiClient(key="wrong-key")
        with self.assertRaises(cli_client.CliError) as caught:
            bad.action("server", "status", {})
        self.assertEqual(caught.exception.kind, "unauthorized")

    def test_stale_runtime_record_is_removed_and_live_record_is_detected(self):
        import os
        stale = self.root / "stale-runtime.json"
        runtime.write_runtime_record({"port": 1, "pid": 999999, "version": "0.1.0", "schema_version": 1}, stale)
        with mock.patch.object(runtime, "runtime_record_path", return_value=stale):
            self.assertIsNone(cli_client.live_runtime_record())
            self.assertFalse(stale.is_file())
        live = self.root / "live-runtime.json"
        runtime.write_runtime_record({"port": self.made.port, "pid": os.getpid(), "version": "0.1.0", "schema_version": 1}, live)
        with mock.patch.object(runtime, "runtime_record_path", return_value=live):
            rec = cli_client.live_runtime_record()
            self.assertIsNotNone(rec)
            self.assertEqual(rec["port"], self.made.port)

    def test_local_queue_and_profile_reads(self):
        self.assertIsInstance(cli_client.queue_rows(), list)
        self.assertIsInstance(cli_client.profile_rows(), list)
        self.assertIsNone(cli_client.job_status("999999"))


if __name__ == "__main__":
    unittest.main()
