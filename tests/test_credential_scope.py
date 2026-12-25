from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import credential_scope as cs


class CredentialScopeTest(unittest.TestCase):
    def setUp(self):
        cs.drop_all_scopes()

    def tearDown(self):
        cs.drop_all_scopes()

    def test_fingerprint_sentinel_and_stability(self):
        a = cs.credential_fingerprint({"salad": "k", "civitai": None})
        b = cs.credential_fingerprint({"civitai": "", "salad": "k"})
        self.assertEqual(a, b)
        self.assertNotEqual(a, cs.credential_fingerprint({"salad": "k"}))

    def test_bind_transfer_drop(self):
        scope = cs.create_scope("s1", {"salad": "key"})
        self.assertEqual(scope.state, "created")
        scope.bind(action="a1")
        scope.bind(confirm="c1")
        scope.transfer_confirm_to_job("c1", "j1")
        scope.release_token("c1")
        self.assertFalse(scope.maybe_drop())
        self.assertEqual(scope.state, "active")
        self.assertTrue(scope.maybe_drop(live_jobs=set()))
        self.assertEqual(scope.state, "dropped")

    def test_no_key_sentinel_returns_empty(self):
        scope = cs.create_scope("s1", {"civitai": ""})
        self.assertEqual(cs.resolve_with_chain("civitai", lambda k: "stored", scope=scope), "")
        self.assertEqual(cs.resolve_with_chain("salad", lambda k: "stored", scope=scope), "stored")


if __name__ == "__main__":
    unittest.main()
