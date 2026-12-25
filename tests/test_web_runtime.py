from __future__ import annotations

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

from salad_studio.web import runtime


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)

    def test_store_root_env_override(self):
        with mock.patch.dict(os.environ, {runtime.STORE_ROOT_ENV: str(self.tmp)}):
            self.assertEqual(runtime.store_root(), self.tmp)
            self.assertEqual(runtime.api_key_path(), self.tmp / runtime.API_KEY_NAME)

    def test_api_key_create_rotate_fingerprint(self):
        target = self.tmp / "key"
        value = runtime.ensure_api_key(target)
        self.assertEqual(runtime.ensure_api_key(target), value)
        self.assertEqual(len(runtime.fingerprint(value)), 12)
        runtime.write_api_key("new-secret", target)
        self.assertEqual(runtime.read_api_key(target), "new-secret")

    def test_runtime_record_roundtrip(self):
        target = self.tmp / "runtime.json"
        rec = {"port": 1, "pid": 2, "launched_by": "cli"}
        runtime.write_runtime_record(rec, target)
        self.assertEqual(runtime.read_runtime_record(target), rec)
        runtime.remove_runtime_record(target)
        self.assertIsNone(runtime.read_runtime_record(target))

    def test_credential_fingerprint_stable(self):
        a = runtime.credential_fingerprint({"salad": "x", "civitai": None})
        b = runtime.credential_fingerprint({"civitai": "", "salad": "x"})
        self.assertEqual(a, b)
        self.assertNotEqual(a, runtime.credential_fingerprint({"salad": "y"}))


class RuntimeLockTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)

    def test_file_lock_is_exclusive_and_released(self):
        first = runtime.FileLock(self.tmp / "server.lock")
        second = runtime.FileLock(self.tmp / "server.lock")
        self.assertTrue(first.acquire())
        try:
            self.assertFalse(second.acquire())
        finally:
            first.release()
        self.assertTrue(second.acquire())
        second.release()

    def test_local_store_root_refusal_names_env_override(self):
        with mock.patch.object(runtime, "is_local_disk", return_value=False):
            msg = runtime.check_local_store_root(self.tmp)
        self.assertIn("SACLI_STORE_ROOT", msg)
        self.assertIn("network", msg)
        self.assertEqual(runtime.check_local_store_root(self.tmp), "")


if __name__ == "__main__":
    unittest.main()
