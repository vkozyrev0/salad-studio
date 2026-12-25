"""Per-user SQLite WAL ledger for durable jobs, operations, leases, and audit."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

import studio_meta as meta

SCHEMA_VERSION = meta.SCHEMA_VERSION
DEFAULT_PATH = Path.home() / ".config" / "salad" / "studio-state.sqlite3"
STATE_DB_PATH = DEFAULT_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS operations(
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, parent_id INTEGER,
 state TEXT NOT NULL DEFAULT 'pending', channel TEXT, origin TEXT,
 invocation_id TEXT, correlation_id TEXT, server_incarnation TEXT,
 attempt_id INTEGER, target_resource_id TEXT, provider_id TEXT,
 created_at REAL, updated_at REAL, finished_at REAL,
 error_json TEXT, result_json TEXT, result_path TEXT, retention_until REAL
);
CREATE TABLE IF NOT EXISTS job_specs(
 checksum TEXT PRIMARY KEY, spec_json TEXT NOT NULL, created_at REAL, retention_until REAL
);
CREATE TABLE IF NOT EXISTS jobs(
 operation_id INTEGER PRIMARY KEY REFERENCES operations(id) ON DELETE CASCADE,
 profile TEXT, line TEXT, history_key TEXT,
 checksum TEXT REFERENCES job_specs(checksum) ON DELETE SET NULL,
 state TEXT, phase TEXT, reason TEXT, wait_reason TEXT, wait_detail TEXT,
 blocking TEXT, last_progress_at REAL, next_retry_at REAL,
 origin TEXT, attempts INTEGER DEFAULT 0, accepted_flag INTEGER DEFAULT 0,
 waiting_since REAL, wait_deadline REAL, target_resource_id TEXT,
 result_path TEXT, credential_bindings_json TEXT, pending_confirmation_json TEXT,
 idempotency_key TEXT UNIQUE, created_at REAL, updated_at REAL, finished_at REAL
);
CREATE TABLE IF NOT EXISTS attempts(
 id INTEGER PRIMARY KEY, job_id INTEGER REFERENCES operations(id) ON DELETE CASCADE,
 attempt_no INTEGER, target_resource_id TEXT, provider TEXT,
 started_at REAL, ended_at REAL, failure_class TEXT, provider_status INTEGER,
 reason TEXT, prompt_id TEXT
);
CREATE TABLE IF NOT EXISTS resources(
 provider TEXT, resource_id TEXT, profile TEXT, endpoint TEXT, gateway TEXT,
 started_by_app INTEGER DEFAULT 0, origin TEXT, state TEXT,
 desired_state TEXT, observed_state TEXT, last_decision TEXT, last_reason TEXT,
 timeout_s INTEGER, last_active_at REAL, idle_deadline REAL, expires_at REAL,
 provisioned_at REAL, evidence_json TEXT, destroy_state TEXT DEFAULT 'none',
 delete_attempts INTEGER DEFAULT 0, next_retry_at REAL, acknowledged_at REAL,
 updated_at REAL, PRIMARY KEY(provider, resource_id)
);
CREATE TABLE IF NOT EXISTS resource_transitions(
 id INTEGER PRIMARY KEY, provider TEXT, resource_id TEXT, at REAL,
 desired_state TEXT, observed_state TEXT, decision TEXT, reason TEXT,
 next_retry_at REAL, evidence_json TEXT, operation_id INTEGER
);
CREATE TABLE IF NOT EXISTS idempotency(
 key TEXT PRIMARY KEY, operation_id INTEGER REFERENCES operations(id) ON DELETE SET NULL,
 action TEXT, checksum TEXT, outcome_json TEXT, result_projection_json TEXT,
 created_at REAL, retention_until REAL
);
CREATE TABLE IF NOT EXISTS recovery_reports(
 id INTEGER PRIMARY KEY, created_at REAL, server_incarnation TEXT, report_json TEXT
);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS audit_outbox(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE, created_at REAL,
 row_json TEXT, exported_at REAL
);
"""
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state);
CREATE INDEX IF NOT EXISTS idx_jobs_line_state ON jobs(line,state);
CREATE INDEX IF NOT EXISTS idx_resources_state ON resources(state);
CREATE INDEX IF NOT EXISTS idx_idempotency_retention ON idempotency(retention_until);
CREATE INDEX IF NOT EXISTS idx_outbox_exported ON audit_outbox(exported_at);
"""


def connect(path: Path | None = None, *, readonly: bool = False) -> sqlite3.Connection:
    target = Path(path) if path is not None else STATE_DB_PATH
    if readonly:
        conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=5.0, check_same_thread=False)
        conn.execute("PRAGMA query_only=ON")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(target), timeout=5.0, check_same_thread=False)
        conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.executescript(INDEXES)
    conn.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))
    conn.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('next_operation_id','1')")
    conn.commit()


def init_path(path: Path | None = None) -> sqlite3.Connection:
    conn = connect(path)
    init_db(conn)
    return conn


def meta_get(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return str(row[0]) if row else default


def meta_set(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def next_id(conn: sqlite3.Connection) -> int:
    value = int(meta_get(conn, "next_operation_id", "1") or "1")
    meta_set(conn, "next_operation_id", str(value + 1))
    return value


def setting_get(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return str(row[0]) if row else default


def setting_set(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def insert_operation(conn: sqlite3.Connection, kind: str, *, state: str = "pending", **fields: Any) -> int:
    op_id = next_id(conn)
    now = time.time()
    cols = ["id", "kind", "state", "created_at", "updated_at"]
    vals: list[Any] = [op_id, kind, state, now, now]
    allowed = {"parent_id", "channel", "origin", "invocation_id", "correlation_id", "server_incarnation", "attempt_id", "target_resource_id", "provider_id", "finished_at", "error_json", "result_json", "result_path", "retention_until"}
    for key, value in fields.items():
        if key in allowed:
            cols.append(key)
            vals.append(value)
    conn.execute(f"INSERT INTO operations({','.join(cols)}) VALUES({','.join('?' for _ in cols)})", vals)
    return op_id


def insert_outbox(conn: sqlite3.Connection, row: dict[str, Any]) -> int:
    event_id = row.get("event_id") or hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()[:24]
    cur = conn.execute(
        "INSERT INTO audit_outbox(event_id, created_at, row_json) VALUES(?,?,?)",
        (event_id, time.time(), json.dumps(row, sort_keys=True, default=str)),
    )
    return int(cur.lastrowid)


def unexported_outbox(conn: sqlite3.Connection, limit: int = 256) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM audit_outbox WHERE exported_at IS NULL ORDER BY seq LIMIT ?", (limit,)))


def mark_outbox_exported(conn: sqlite3.Connection, seqs: list[int]) -> None:
    now = time.time()
    for seq in seqs:
        conn.execute("UPDATE audit_outbox SET exported_at=? WHERE seq=?", (now, seq))


def memory_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


MIGRATIONS: list[tuple[str, Any]] = []


def apply_migrations(conn: sqlite3.Connection) -> list[str]:
    applied: list[str] = []
    current = meta_get(conn, "schema_version", "0")
    try:
        current_num = int(current)
    except ValueError:
        current_num = 0
    if current_num < SCHEMA_VERSION:
        conn.executescript(SCHEMA)
        conn.executescript(INDEXES)
        meta_set(conn, "schema_version", str(SCHEMA_VERSION))
        applied.append(f"{current_num}->{SCHEMA_VERSION}")
    conn.commit()
    return applied


def prune_finished(conn: sqlite3.Connection, *, now: float | None = None, retention_s: int = meta.FINISHED_RETENTION_S) -> dict[str, int]:
    now = time.time() if now is None else now
    cutoff = now - retention_s
    cur = conn.execute("DELETE FROM attempts WHERE job_id IN (SELECT operation_id FROM jobs WHERE finished_at IS NOT NULL AND finished_at < ?)", (cutoff,))
    attempts = cur.rowcount
    cur = conn.execute("DELETE FROM jobs WHERE finished_at IS NOT NULL AND finished_at < ?", (cutoff,))
    jobs = cur.rowcount
    cur = conn.execute("DELETE FROM operations WHERE finished_at IS NOT NULL AND finished_at < ? AND id NOT IN (SELECT operation_id FROM jobs WHERE operation_id IS NOT NULL)", (cutoff,))
    operations = cur.rowcount
    cur = conn.execute("DELETE FROM job_specs WHERE retention_until IS NOT NULL AND retention_until < ? AND checksum NOT IN (SELECT checksum FROM jobs WHERE checksum IS NOT NULL)", (cutoff,))
    specs = cur.rowcount
    conn.commit()
    return {"attempts": attempts, "jobs": jobs, "operations": operations, "job_specs": specs}


def prune_outbox(conn: sqlite3.Connection, *, now: float | None = None, retention_s: int = meta.OUTBOX_PRUNE_S) -> int:
    now = time.time() if now is None else now
    cur = conn.execute("DELETE FROM audit_outbox WHERE exported_at IS NOT NULL AND exported_at < ?", (now - retention_s,))
    conn.commit()
    return cur.rowcount


def validate_legacy_queue(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["legacy queue is not an object"]
    if "records" in data and not isinstance(data["records"], list):
        errors.append("records must be a list")
    if "finished" in data and not isinstance(data["finished"], list):
        errors.append("finished must be a list")
    return errors


def import_legacy_queue(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, int]:
    """Import legacy JSON queue records once, preserving ids and marking done."""
    if setting_get(conn, "migration:queue_imported"):
        return {"containers": 0, "finished": 0, "skipped": 1}
    if validate_legacy_queue(data):
        raise ValueError("invalid legacy queue document")
    containers = 0
    for row in data.get("records") or []:
        if not isinstance(row, dict):
            continue
        profile = str(row.get("profile") or "")
        gateway = str(row.get("gateway") or "")
        provider = "vast" if gateway in {str(r.get("endpoint") or "") for r in (data.get("vast_instances") or [])} else "salad"
        resource_id = f"legacy:{profile}" if profile else f"legacy:{gateway}"
        now = time.time()
        conn.execute(
            "INSERT OR IGNORE INTO resources(provider, resource_id, profile, endpoint, gateway, started_by_app, origin, state, timeout_s, last_active_at, idle_deadline, expires_at, evidence_json, destroy_state, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (provider, resource_id, profile, gateway, gateway, 1 if row.get("started_by_app") else 0, "legacy", "ready", meta.DEFAULT_IDLE_STOP_S, now, now + meta.DEFAULT_IDLE_STOP_S, now + meta.LEASE_CEILING_S, json.dumps({"legacy": True}), "none", now),
        )
        containers += 1
    max_id = 0
    for row in data.get("finished") or []:
        if not isinstance(row, dict):
            continue
        try:
            old_id = int(row.get("id"))
        except (TypeError, ValueError):
            continue
        max_id = max(max_id, old_id)
        legacy_state = str(row.get("state") or "")
        state = {"accepted": "succeeded", "failed": "failed", "cancelled": "cancelled"}.get(legacy_state, "failed")
        now = time.time()
        conn.execute("INSERT OR IGNORE INTO operations(id, kind, state, channel, origin, created_at, updated_at, finished_at, error_json) VALUES(?,?,?,?,?,?,?,?,?)", (old_id, "job", state, None, "legacy", now, now, now, None if state != "failed" else json.dumps({"legacy_incomplete": legacy_state in ("pending", "running")})))
    if max_id:
        meta_set(conn, "next_operation_id", str(max_id + 1))
    setting_set(conn, "migration:queue_imported", "1")
    conn.commit()
    return {"containers": containers, "finished": len(data.get("finished") or []), "skipped": 0}


def record_recovery_report(conn: sqlite3.Connection, incarnation: str, report: dict[str, Any]) -> int:
    cur = conn.execute("INSERT INTO recovery_reports(created_at, server_incarnation, report_json) VALUES(?,?,?)", (time.time(), incarnation, json.dumps(report, sort_keys=True, default=str)))
    conn.commit()
    return int(cur.lastrowid)
