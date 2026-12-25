from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from salad_studio import cli
from salad_studio.web import runtime
from tests._studio import Studio


class CliE2ETest(unittest.TestCase):
    def setUp(self):
        self.made = Studio()
        self.addCleanup(self.made.stop)
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        record = {"port": self.made.port, "pid": 1, "version": "0.1.0", "schema_version": 1, "launched_by": "ui"}
        runtime.write_runtime_record(record, self.root / "studio-runtime.json")

    def _run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(runtime, "runtime_record_path", return_value=self.root / "studio-runtime.json"), \
             mock.patch.object(runtime, "api_key_path", return_value=self.root / "studio-api-key"), \
             mock.patch.dict(os.environ, {"SACLI_STORE_ROOT": str(self.root), "SACLI_API_KEY": self.made.token}, clear=False):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = cli.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_call_server_identity_json_against_live_studio(self):
        rc, out, err = self._run_cli(["call", "server.identity", "--json"])
        self.assertEqual(rc, 0, err)
        lines = [json.loads(line) for line in out.strip().splitlines() if line.strip()]
        self.assertTrue(lines[-1]["ok"])
        self.assertEqual(lines[-1]["type"], "result")
        self.assertIn("server_version", lines[-1]["data"])

    def test_profile_list_local(self):
        rc, out, err = self._run_cli(["profile", "list", "--json"])
        self.assertEqual(rc, 0, err)
        self.assertIsInstance(json.loads(out.strip().splitlines()[-1])["data"], list)

    def test_confirm_yes_redeems_over_http(self):
        rc, out, err = self._run_cli([
            "call", "config.set_replace_policy",
            "--args", '{"enabled": true, "max_price": 1.5}',
            "--confirm", "yes", "--json",
        ])
        self.assertEqual(rc, 0, err)
        rec = json.loads(out.strip().splitlines()[-1])
        self.assertTrue(rec["ok"], rec)
        self.assertEqual(rec["outcome"], "success")


if __name__ == "__main__":
    unittest.main()
