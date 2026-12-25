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


class CliTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_help_and_help_json_offline(self):
        rc, out, _ = self._run(["--help"])
        self.assertEqual(rc, 0)
        self.assertIn("sacli", out)
        rc, out, _ = self._run(["--help", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["schema"], 1)
        self.assertGreaterEqual(len(data["actions"]), 101)
        self.assertTrue(any(v["name"] == "call" for v in data["cli"]["verbs"]))

    def test_global_help_explains_commands_options_and_examples(self):
        rc, out, _ = self._run(["--help"])
        self.assertEqual(rc, 0)
        for word in ("Commands:", "Usage:", "options:", "subcommands:", "Examples:", "Exit codes:"):
            self.assertIn(word, out)
        self.assertIn("call", out)
        self.assertIn("--confirm-token", out)
        self.assertIn("server", out)
        self.assertNotIn("\ufffd", out)

    def test_verb_help_shows_usage_options_examples_and_subcommands(self):
        rc, out, _ = self._run(["server", "--help"])
        self.assertEqual(rc, 0)
        self.assertIn("Subcommands:", out)
        self.assertIn("start", out)
        self.assertIn("Usage:", out)
        self.assertIn("--drain", out)
        self.assertIn("Examples:", out)
        rc, out, _ = self._run(["server", "stop", "--help"])
        self.assertEqual(rc, 0)
        self.assertIn("server stop", out)
        self.assertIn("--force", out)
        rc, out, _ = self._run(["queue", "list", "--help"])
        self.assertEqual(rc, 0)
        self.assertIn("--state", out)

    def test_help_json_carries_per_verb_details(self):
        rc, out, _ = self._run(["--help", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["schema"], 1)
        self.assertEqual(data["cli"]["name"], "sacli")
        self.assertIn("usage", data["cli"])
        self.assertTrue(data["cli"]["examples"])
        self.assertTrue(data["examples"])
        self.assertEqual(data["exit_codes"], list(range(10)))
        self.assertEqual(len(data["exit_meanings"]), 10)
        self.assertTrue(all("code" in e and "meaning" in e for e in data["exit_meanings"]))
        for command in data["cli"]["verbs"]:
            self.assertIn("usage", command)
            self.assertIn("options", command)
            self.assertIn("examples", command)
            self.assertIn("help_command", command)
            self.assertIn("subcommands", command)
        server = next(v for v in data["cli"]["verbs"] if v["name"] == "server")
        self.assertTrue(server["subcommands"])
        stop = next(s for s in server["subcommands"] if s["name"] == "stop")
        self.assertIn("usage", stop)
        self.assertTrue(stop["options"])
        self.assertTrue(stop["examples"])

        rc, out, _ = self._run(["server", "--help", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(out)
        verb = data["verb"]
        self.assertEqual(verb["name"], "server")
        self.assertTrue(verb["options"])
        self.assertTrue(verb["examples"])
        self.assertTrue(verb["subcommands"])
        self.assertTrue(data["examples"])
        self.assertTrue(data["common_options"])

        rc, out, _ = self._run(["server", "stop", "--help", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["verb_name"], "server")
        self.assertEqual(data["subcommand"]["name"], "stop")
        self.assertIn("--timeout", [o["flag"] for o in data["options"]])
        self.assertTrue(data["examples"])
        self.assertIn("sacli server stop", data["usage"])

        rc, out, _ = self._run(["help", "call", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["verb"]["name"], "call")
        self.assertGreaterEqual(len(data["actions"]), 101)
        self.assertIn("--args", json.dumps(data["verb"]))
        self.assertIn("--keys-file", json.dumps(data["options"]))
        self.assertTrue(data["examples"])

    def test_unknown_help_topic_exits_usage(self):
        rc, _out, err = self._run(["server", "bogus", "--help"])
        self.assertEqual(rc, 2)
        self.assertIn("unknown", err.lower())
        rc, out, _ = self._run(["server", "bogus", "--help", "--json"])
        self.assertEqual(rc, 2)
        self.assertIn("error", json.loads(out))

    def test_version_offline(self):
        with mock.patch.dict(os.environ, {"SACLI_STORE_ROOT": str(self.root)}):
            rc, out, _ = self._run(["--version"])
        self.assertEqual(rc, 0)
        self.assertIn("schema_version", json.loads(out))

    def test_validate_local_file_and_failure(self):
        good = self.root / "good.json"
        good.write_text(json.dumps({"prompt": {"1": {"class_type": "X"}}}), encoding="utf-8")
        rc, out, _ = self._run(["validate", "--request-file", str(good), "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(out)["data"]["valid"])
        bad = self.root / "bad.json"
        bad.write_text("not json", encoding="utf-8")
        rc, out, _ = self._run(["validate", "--request-file", str(bad), "--json"])
        self.assertEqual(rc, 1)
        self.assertFalse(json.loads(out)["data"]["valid"])

    def test_usage_error_exit(self):
        rc, _out, err = self._run(["call", "bad"])
        self.assertEqual(rc, 2)
        self.assertIn("page", err.lower())

    def test_confirm_modes_and_token(self):
        class FakeClient:
            def __init__(self):
                self.calls = []
            def action(self, page, action, args=None, **kwargs):
                self.calls.append((page, action, args, kwargs))
                if kwargs.get("confirm") == "tok1":
                    return {"ok": True, "effects": [], "state": {"done": True}}
                if kwargs.get("confirm") == "tok2":
                    return {"ok": True, "effects": [], "state": {"done": True}}
                return {"ok": True, "effects": [{"kind": "confirm", "token": "tok1"}], "state": {}}

        fake = FakeClient()
        with mock.patch.object(cli, "_make_client", return_value=fake):
            rc, out, _ = self._run(["call", "config.rent_offer", "--args", '{"image":"x"}', "--json"])
        self.assertEqual(rc, 3)
        rec = json.loads(out)
        self.assertEqual(rec["outcome"], "confirmation_required")
        self.assertEqual(rec["data"]["confirmations"][0]["token"], "tok1")
        self.assertEqual(len(fake.calls), 1)

        fake = FakeClient()
        with mock.patch.object(cli, "_make_client", return_value=fake):
            rc, out, _ = self._run(["call", "config.rent_offer", "--args", '{"image":"x"}', "--confirm", "yes", "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(out)["ok"])
        self.assertEqual([c[3].get("confirm") for c in fake.calls], [None, "tok1"])

        fake = FakeClient()
        with mock.patch.object(cli, "_make_client", return_value=fake):
            rc, out, _ = self._run(["call", "config.rent_offer", "--args", '{"image":"x"}', "--confirm-token", "tok2", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(fake.calls[0][3].get("confirm"), "tok2")

        rc, out, err = self._run(["call", "config.rent_offer", "--confirm", "bogus", "--json"])
        self.assertEqual(rc, 2)
        self.assertIn("--confirm", (err + out).lower())

    def test_generate_seeds_editor_with_text_and_base_revision(self):
        class FakeClient:
            def __init__(self):
                self.calls = []
            def action(self, page, action, args=None, **kwargs):
                self.calls.append((page, action, args, kwargs))
                if (page, action) == ("editor", "view"):
                    return {"ok": True, "state": {"rev": 7}}
                if (page, action) == ("editor", "set_json"):
                    return {"ok": True, "state": {"rev": 8}}
                if (page, action) == ("shell", "generate"):
                    return {"ok": True, "effects": [], "pending": True, "id": "a1"}
                return {"ok": True}

        fake = FakeClient()
        req = self.root / "request.json"
        req.write_text(json.dumps({"prompt": {"1": {"class_type": "X"}}}), encoding="utf-8")
        with mock.patch.object(cli, "_make_client", return_value=fake):
            rc, out, _ = self._run(["generate", "--request-file", str(req), "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(out)["ok"])
        self.assertEqual(fake.calls[0][0:2], ("editor", "view"))
        self.assertEqual(fake.calls[1][0:2], ("editor", "set_json"))
        self.assertEqual(fake.calls[1][2]["base"], 7)
        self.assertIn('"prompt"', fake.calls[1][2]["text"])
        self.assertEqual(fake.calls[2][0:2], ("shell", "generate"))

    def test_auth_show_and_set_with_temp_root(self):
        with mock.patch.dict(os.environ, {"SACLI_STORE_ROOT": str(self.root)}):
            rc, out, _ = self._run(["auth", "show", "--json"])
            self.assertEqual(rc, 0)
            self.assertIn("fingerprint", json.loads(out)["data"])
            with mock.patch.dict(os.environ, {"SACLI_STORE_ROOT": str(self.root), "SACLI_API_KEY": "new-secret"}, clear=False):
                rc, out, _ = self._run(["auth", "set", "--json"])
            self.assertEqual(rc, 0)
            self.assertTrue((self.root / "studio-api-key").is_file())


if __name__ == "__main__":
    unittest.main()
