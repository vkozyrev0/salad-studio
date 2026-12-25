"""Per-invocation FIFO lock with non-blocking waiter slots and fencing."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

import studio_meta as meta


@dataclass
class InvocationState:
    invocation_id: str
    generation: int = 1
    acquired_at: float = 0.0
    last_call_at: float = 0.0
    waiting: bool = False
    priority: str = "cli"
    snapshot: dict[str, Any] = field(default_factory=dict)


class InvocationLock:
    """FIFO mutex keyed by invocation id; waiters are queued, never blocked on core."""
    def __init__(self, *, clock: Any | None = None, max_waiters: int = meta.MAX_LOCK_WAITERS, wait_s: float = meta.LOCK_WAIT_S, ttl_s: float = meta.INVOCATION_TTL_S, ui_priority_wait_s: float = meta.UI_PRIORITY_WAIT_S) -> None:
        self._clock = clock or time.time
        self.max_waiters = max_waiters
        self.wait_s = wait_s
        self.ttl_s = ttl_s
        self.ui_priority_wait_s = ui_priority_wait_s
        self._lock = threading.RLock()
        self._holder: InvocationState | None = None
        self._queue: list[InvocationState] = []
        self._generation = 0
        self._states: dict[str, InvocationState] = {}

    @property
    def holder(self) -> str | None:
        return self._holder.invocation_id if self._holder else None

    @property
    def generation(self) -> int:
        return self._generation

    def _expire(self) -> None:
        now = self._clock()
        if self._holder and now - self._holder.last_call_at > self.ttl_s:
            self._grant_next()
        self._queue = [w for w in self._queue if now - w.last_call_at <= self.ttl_s]

    def _grant_next(self) -> InvocationState | None:
        self._holder = None
        if self._queue:
            nxt = self._queue.pop(0)
            nxt.waiting = False
            self._generation += 1
            nxt.generation = self._generation
            nxt.acquired_at = self._clock()
            nxt.last_call_at = nxt.acquired_at
            self._holder = nxt
            self._states[nxt.invocation_id] = nxt
        return self._holder

    def acquire(self, invocation_id: str, *, priority: str = "cli", now: float | None = None) -> str:
        """Return 'granted', 'queued', or 'lock_busy' without blocking."""
        now = self._clock() if now is None else now
        with self._lock:
            self._expire()
            state = self._states.get(invocation_id) or InvocationState(invocation_id, priority=priority)
            state.last_call_at = now
            self._states[invocation_id] = state
            if self._holder is None:
                self._generation += 1
                state.generation = self._generation
                state.acquired_at = now
                state.waiting = False
                self._holder = state
                return "granted"
            if self._holder.invocation_id == invocation_id:
                self._holder.last_call_at = now
                return "granted"
            if priority == "ui" and self._holder is not None:
                oldest_cli = next((w for w in self._queue if w.priority == "cli"), None)
                if oldest_cli is None or now - oldest_cli.acquired_at < self.ui_priority_wait_s:
                    # UI one-step priority: acquire only when no long-waiting CLI waiter.
                    self._holder.waiting = True
                    self._queue.insert(0, self._holder)
                    self._holder = state
                    self._generation += 1
                    state.generation = self._generation
                    state.acquired_at = now
                    return "granted"
            # timeouts for existing waiters
            self._queue = [w for w in self._queue if now - w.last_call_at <= self.wait_s]
            if any(w.invocation_id == invocation_id for w in self._queue):
                state.waiting = True
                return "queued"
            if len(self._queue) >= self.max_waiters:
                return "lock_busy"
            state.waiting = True
            state.acquired_at = now
            self._queue.append(state)
            return "queued"

    def touch(self, invocation_id: str, *, now: float | None = None) -> None:
        now = self._clock() if now is None else now
        with self._lock:
            st = self._states.get(invocation_id)
            if st:
                st.last_call_at = now

    def release(self, invocation_id: str, *, expected_generation: int | None = None) -> bool:
        with self._lock:
            if self._holder is None or self._holder.invocation_id != invocation_id:
                return False
            if expected_generation is not None and self._holder.generation != expected_generation:
                return False
            self._states.pop(invocation_id, None)
            self._grant_next()
            return True

    def is_current(self, invocation_id: str, generation: int | None = None) -> bool:
        return bool(self._holder and self._holder.invocation_id == invocation_id and (generation is None or self._holder.generation == generation))

    def waiting_ids(self) -> list[str]:
        with self._lock:
            return [w.invocation_id for w in self._queue]

    def snapshot(self, invocation_id: str, snapshot: dict[str, Any] | None = None) -> dict[str, Any] | None:
        with self._lock:
            st = self._states.get(invocation_id)
            if st is None:
                return None
            if snapshot is not None:
                st.snapshot = dict(snapshot)
            return dict(st.snapshot)
