"""Transactional audit outbox and JSONL exporter with shared rotation."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import state_db
import studio_log

AUDIT_PATH = Path.home() / ".config" / "salad" / "studio-audit.jsonl"


class AuditError(RuntimeError):
    pass


def audit_row(*, action: str | None = None, outcome: str = "pending", correlation_id: str = "", invocation_id: str | None = None, channel: str | None = None, origin: str = "ui", target: Any = None, arg_digest: str | None = None, confirmation: Any = None) -> dict[str, Any]:
    return {
        "schema": 1,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "sequence": 0,
        "event_id": "",
        "correlation_id": correlation_id,
        "invocation_id": invocation_id,
        "channel": channel,
        "origin": origin,
        "action": action,
        "target": target,
        "arg_digest": arg_digest,
        "confirmation": confirmation,
        "outcome": outcome,
        "duration_ms": None,
    }


def write_pre_effect(conn, row: dict[str, Any], *, fail_closed: bool = True) -> int:
    """Insert the pre-effect audit row in the caller's transaction."""
    try:
        seq = state_db.insert_outbox(conn, row)
        conn.commit()
        return seq
    except Exception as exc:
        if fail_closed:
            raise AuditError(f"audit outbox write failed: {exc}") from exc
        raise


def export_once(conn, path: Path | None = None, *, rotate_bytes: int = 10 * 1024 * 1024, rotate_count: int = 5) -> int:
    target = Path(path) if path is not None else AUDIT_PATH
    rows = state_db.unexported_outbox(conn)
    if not rows:
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    exported: list[int] = []
    for row in rows:
        data = json.loads(row["row_json"])
        data["sequence"] = row["seq"]
        data["event_id"] = row["event_id"]
        studio_log.write_rotating_line(target, json.dumps(data, sort_keys=True), max_bytes=rotate_bytes, count=rotate_count)
        exported.append(int(row["seq"]))
    state_db.mark_outbox_exported(conn, exported)
    conn.commit()
    return len(exported)


class OutboxExporter:
    """Off-core bounded exporter loop for the audit outbox."""
    def __init__(self, db_path, audit_path=None, *, interval_s: float = 1.0, path: Path | None = None) -> None:
        self.db_path = Path(db_path)
        self.audit_path = Path(audit_path) if audit_path is not None else (Path(path) if path is not None else AUDIT_PATH)
        self.interval_s = interval_s
        self._stop = __import__("threading").Event()
        self._thread = None

    def export_now(self) -> int:
        conn = state_db.connect(self.db_path)
        try:
            return export_once(conn, self.audit_path)
        finally:
            conn.close()

    def start(self):
        import threading
        if self._thread is not None:
            return self
        def loop():
            while not self._stop.wait(self.interval_s):
                try:
                    self.export_now()
                except Exception:
                    pass
        self._thread = threading.Thread(target=loop, name="studio-audit-export", daemon=True)
        self._thread.start()
        return self

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None
