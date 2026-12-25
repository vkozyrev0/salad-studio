"""Typed terminal outcomes and error envelopes over existing action errors."""
from __future__ import annotations

import uuid
from typing import Any

from salad_studio.web import actions

OUTCOMES = ("success", "refused", "failed", "confirmation_required", "pending", "interrupted_unknown")

ERROR_KIND_TO_EXIT = {
    "unknown_action": 2, "bad_payload": 2, "too_large": 2,
    "refused": 1, "failed": 1, "admission_limit": 1, "lock_busy": 1,
    "stale_invocation": 1, "idempotency_conflict": 1, "preflight_unavailable": 1,
    "caller_key_unavailable": 1, "spec_missing": 1, "spec_corrupt": 1,
    "reconciling": 1, "page_only": 1, "state_unavailable": 1,
    "restart_requires_force": 1, "restart_required": 1, "editor_rev_stale": 1,
    "audit_failed": 1, "not_found": 1, "storage_error": 1, "migration_failed": 1,
    "downgrade_blocked": 1, "not_ready": 1,
    "confirmation_required": 3, "confirmation_expired": 3, "confirmation_spent": 3,
    "confirmation_stale": 3, "credentials_mismatch": 3,
    "unreachable": 4, "foreign_listener": 4, "spawn_failed": 4, "server_not_ready": 4,
    "interrupted_unknown": 5, "key_mismatch": 6, "invalid_token": 6, "unauthorized": 6,
    "version_skew": 7, "timeout": 8, "doctor_unhealthy": 9,
}


def exit_code_for(kind: str) -> int:
    return int(ERROR_KIND_TO_EXIT.get(str(kind), 1))


def error_envelope(
    kind: str,
    message: str,
    *,
    code: str | None = None,
    phase: str = "execute",
    retryable: bool = False,
    side_effect_certainty: str = "none",
    correlation_id: str | None = None,
    invocation_id: str | None = None,
    job_id: str | None = None,
    operation_id: str | None = None,
    idempotency_key: str | None = None,
    target: dict[str, Any] | None = None,
    provider_detail: dict[str, Any] | None = None,
    hint: str = "",
    versions: dict[str, Any] | None = None,
    running_key_fingerprint: str | None = None,
) -> dict[str, Any]:
    env: dict[str, Any] = {
        "code": code or kind,
        "kind": kind,
        "message": message,
        "phase": phase,
        "retryable": bool(retryable),
        "side_effect_certainty": side_effect_certainty,
        "correlation_id": correlation_id or str(uuid.uuid4()),
        "invocation_id": invocation_id,
        "job_id": job_id,
        "operation_id": operation_id,
        "idempotency_key": idempotency_key,
        "target": target,
        "provider_detail": provider_detail,
        "hint": hint,
        "versions": versions,
    }
    if running_key_fingerprint is not None:
        env["running_key_fingerprint"] = running_key_fingerprint
    return env


def from_action_error(error: Any, **fields: Any) -> dict[str, Any]:
    kind = getattr(error, "kind", None) or (error.get("kind") if isinstance(error, dict) else "failed")
    message = getattr(error, "message", None) or (error.get("message") if isinstance(error, dict) else str(error))
    retryable = kind in {"lock_busy", "stale_invocation", "reconciling", "state_unavailable", "editor_rev_stale"}
    side = "possible" if kind in {"audit_failed", "failed"} else "none"
    return error_envelope(str(kind), str(message), retryable=retryable, side_effect_certainty=side, **fields)


def from_exception(exc: BaseException, **fields: Any) -> dict[str, Any]:
    return from_action_error(actions.to_error(exc), **fields)


def outcome_from_reply(reply: dict[str, Any]) -> str:
    if not isinstance(reply, dict):
        return "failed"
    outcome = reply.get("outcome")
    if outcome in OUTCOMES:
        return str(outcome)
    if reply.get("pending"):
        return "pending"
    if reply.get("ok"):
        return "success"
    kind = ""
    detail = reply.get("errorDetail")
    if isinstance(detail, dict):
        kind = str(detail.get("kind") or "")
    if kind in ("confirmation_required", "confirmation_expired", "confirmation_spent", "confirmation_stale", "credentials_mismatch"):
        return "confirmation_required"
    if kind in ("interrupted_unknown",):
        return "interrupted_unknown"
    if kind in ("refused", "bad_payload", "unknown_action"):
        return "refused"
    return "failed"
