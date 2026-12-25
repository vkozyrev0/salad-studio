"""CLI output/NDJSON rendering, exit-code mapping, and redaction."""
from __future__ import annotations

import json
import sys
from typing import Any

import studio_log

VERSION_SCHEMA = 1


def exit_code_for(outcome: str | None, kind: str | None = None) -> int:
    kind_map = {
        "unknown_action": 2, "bad_payload": 2, "too_large": 2,
        "confirmation_required": 3, "confirmation_expired": 3, "confirmation_spent": 3,
        "confirmation_stale": 3, "credentials_mismatch": 3,
        "unreachable": 4, "foreign_listener": 4, "spawn_failed": 4, "server_not_ready": 4,
        "interrupted_unknown": 5, "key_mismatch": 6, "invalid_token": 6, "unauthorized": 6,
        "version_skew": 7, "timeout": 8, "doctor_unhealthy": 9,
    }
    if kind in kind_map:
        return kind_map[kind]
    if outcome == "confirmation_required":
        return 3
    if outcome == "interrupted_unknown":
        return 5
    if outcome == "success":
        return 0
    return 1


def redact(text: str) -> str:
    return studio_log.redact_with_live(str(text))


def emit_json(record: dict[str, Any], stream=None) -> None:
    out = stream or sys.stdout
    out.write(json.dumps(record, default=str) + "\n")
    out.flush()


def result_record(*, ok: bool, outcome: str, data: Any = None, error: dict[str, Any] | None = None, job_id: str | None = None, operation_id: str | None = None, duplicate: bool = False, correlation_id: str | None = None, warnings: list[str] | None = None, idempotency_key: str | None = None) -> dict[str, Any]:
    rec = {
        "type": "result",
        "schema": VERSION_SCHEMA,
        "ok": bool(ok),
        "outcome": outcome,
        "data": data,
        "error": error,
        "job_id": job_id,
        "operation_id": operation_id,
        "duplicate": bool(duplicate),
        "correlation_id": correlation_id,
    }
    if warnings:
        rec["warnings"] = warnings
    if idempotency_key:
        rec["idempotency_key"] = idempotency_key
    return rec


def emit_result(rec: dict[str, Any], *, json_mode: bool = False, quiet: bool = False) -> int:
    if json_mode:
        emit_json(rec)
    else:
        if rec.get("error"):
            sys.stderr.write(redact(str((rec["error"] or {}).get("message") or rec["error"])) + "\n")
        elif rec.get("data") is not None:
            if isinstance(rec["data"], (dict, list)):
                sys.stdout.write(json.dumps(rec["data"], indent=2, default=str) + "\n")
            else:
                sys.stdout.write(str(rec["data"]) + "\n")
        elif rec.get("outcome") == "confirmation_required":
            sys.stdout.write(json.dumps(rec.get("data"), indent=2, default=str) + "\n")
    error = rec.get("error") or {}
    kind = error.get("kind") if isinstance(error, dict) else None
    return exit_code_for(rec.get("outcome"), kind)
