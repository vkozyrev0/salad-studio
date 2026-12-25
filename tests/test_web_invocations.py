from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from salad_studio.web.invocations import InvocationLock


class InvocationLockTest(unittest.TestCase):
    def test_grant_queue_release_fifo(self):
        lock = InvocationLock(clock=lambda: 100.0)
        self.assertEqual(lock.acquire("a"), "granted")
        self.assertEqual(lock.acquire("b"), "queued")
        self.assertEqual(lock.acquire("c"), "queued")
        self.assertTrue(lock.release("a"))
        self.assertEqual(lock.holder, "b")
        self.assertEqual(lock.waiting_ids(), ["c"])
        self.assertTrue(lock.release("b"))
        self.assertEqual(lock.holder, "c")

    def test_fencing_generation_rejects_stale_release(self):
        lock = InvocationLock(clock=lambda: 100.0)
        lock.acquire("a")
        gen = lock.generation
        lock.acquire("b")
        self.assertTrue(lock.release("a", expected_generation=gen))
        self.assertFalse(lock.release("b", expected_generation=gen))
        self.assertTrue(lock.is_current("b"))

    def test_ttl_expiry_grants_next(self):
        now = {"t": 0.0}
        lock = InvocationLock(clock=lambda: now["t"], ttl_s=10)
        lock.acquire("a")
        lock.acquire("b")
        now["t"] = 20.0
        self.assertEqual(lock.acquire("a"), "queued")
        self.assertEqual(lock.holder, "b")
        now["t"] = 25.0
        self.assertTrue(lock.release("b"))
        self.assertEqual(lock.holder, "a")

    def test_waiter_cap_returns_lock_busy(self):
        lock = InvocationLock(clock=lambda: 100.0, max_waiters=1)
        lock.acquire("a")
        self.assertEqual(lock.acquire("b"), "queued")
        self.assertEqual(lock.acquire("c"), "lock_busy")

    def test_ui_priority_overtakes_when_no_old_cli_waiter(self):
        lock = InvocationLock(clock=lambda: 100.0)
        lock.acquire("cli1")
        self.assertEqual(lock.acquire("ui1", priority="ui"), "granted")
        self.assertEqual(lock.holder, "ui1")
        self.assertEqual(lock.waiting_ids(), ["cli1"])


if __name__ == "__main__":
    unittest.main()
