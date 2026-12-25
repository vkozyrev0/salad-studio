"""Small in-memory health snapshot for status/doctor."""
from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class HealthSnapshot:
    started_at: float = field(default_factory=time.time)
    last_tick_at: float = 0.0
    core_lag_s: float = 0.0
    max_queue_wait_s: float = 0.0
    busy_conflicts: int = 0
    sse_subscribers: int = 0
    sse_drops: int = 0
    sqlite_write_errors: int = 0
    sqlite_write_ms: float = 0.0
    outbox_lag_s: float = 0.0

    def record_tick(self, lag_s: float = 0.0) -> None:
        self.last_tick_at = time.time()
        self.core_lag_s = float(lag_s)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def snapshot(self) -> dict[str, Any]:
        data = self.as_dict()
        data.pop("started_at", None)
        return data
