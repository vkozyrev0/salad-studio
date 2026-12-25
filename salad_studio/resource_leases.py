"""Per-resource lease repository, busy predicate, idle decisions, destroy state machine."""
from __future__ import annotations

import json
import threading
import time
from typing import Any

import studio_meta as meta

_SINGLE_FLIGHT_LOCK = threading.Lock()
_SINGLE_FLIGHT: dict[str, float] = {}


def single_flight_key(provider: str, *, profile: str = "", offer_id: Any = None) -> str:
    if offer_id is not None:
        return f"{provider}:offer:{offer_id}"
    return f"{provider}:profile:{profile}:target"


def claim_single_flight(key: str, *, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    with _SINGLE_FLIGHT_LOCK:
        if key in _SINGLE_FLIGHT:
            return False
        _SINGLE_FLIGHT[key] = now
        return True


def release_single_flight(key: str) -> None:
    with _SINGLE_FLIGHT_LOCK:
        _SINGLE_FLIGHT.pop(key, None)


def clear_single_flight() -> None:
    with _SINGLE_FLIGHT_LOCK:
        _SINGLE_FLIGHT.clear()


class LeaseRepository:
    def __init__(self, conn) -> None:
        self.conn = conn

    def create_intent(self, provider: str, *, profile: str, target_descriptor: Any = None, offer_id: Any = None, price_ceiling: float | None = None, operation_id: int | None = None, now: float | None = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        intent = {
            "provider": provider,
            "profile": profile,
            "target_descriptor": target_descriptor,
            "offer_id": offer_id,
            "price_ceiling": price_ceiling,
            "operation_id": operation_id,
            "requested_at": now,
        }
        self.conn.execute(
            "INSERT INTO resource_transitions(provider, resource_id, at, desired_state, observed_state, decision, reason, next_retry_at, evidence_json, operation_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (provider, f"intent:{profile}:{offer_id or 'target'}", now, "present", "unknown", "rent" if offer_id is not None else "start", "create_intent", None, json.dumps(intent, default=str), operation_id),
        )
        self.conn.commit()
        return intent

    def upsert_lease(self, *, provider: str, resource_id: str, profile: str, endpoint: str, gateway: str = "", started_by_app: bool = True, origin: str = "cli", state: str = "ready", timeout_s: int | None = None, now: float | None = None, evidence: Any = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        timeout = int(timeout_s if timeout_s is not None else meta.DEFAULT_IDLE_STOP_S)
        self.conn.execute(
            """INSERT INTO resources(provider, resource_id, profile, endpoint, gateway, started_by_app, origin, state, desired_state, observed_state, timeout_s, last_active_at, idle_deadline, expires_at, provisioned_at, evidence_json, destroy_state, delete_attempts, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(provider, resource_id) DO UPDATE SET profile=excluded.profile, endpoint=excluded.endpoint, gateway=excluded.gateway, started_by_app=excluded.started_by_app, origin=excluded.origin, state=excluded.state, timeout_s=excluded.timeout_s, last_active_at=excluded.last_active_at, idle_deadline=excluded.idle_deadline, expires_at=excluded.expires_at, evidence_json=excluded.evidence_json, updated_at=excluded.updated_at""",
            (provider, resource_id, profile, endpoint, gateway, 1 if started_by_app else 0, origin, state, "present", state, timeout, now, now + timeout, now + meta.LEASE_CEILING_S, now, json.dumps(evidence or {}, default=str), "none", 0, now),
        )
        self.conn.commit()
        return self.get(provider, resource_id) or {}

    def get(self, provider: str, resource_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM resources WHERE provider=? AND resource_id=?", (provider, resource_id)).fetchone()
        return dict(row) if row else None

    def active_leases(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM resources WHERE state NOT IN ('destroyed') AND destroy_state NOT IN ('provider_confirmed','already_absent','acknowledged_abandoned')").fetchall()
        return [dict(r) for r in rows]

    def is_busy(self, provider: str, resource_id: str) -> bool:
        job = self.conn.execute(
            "SELECT 1 FROM jobs WHERE target_resource_id=? AND state NOT IN ('succeeded','failed','cancelled','interrupted_unknown') LIMIT 1",
            (resource_id,),
        ).fetchone()
        if job:
            return True
        op = self.conn.execute(
            "SELECT 1 FROM operations WHERE target_resource_id=? AND kind IN ('autostart','rent','start','stop','destroy','wait_ready') AND state IN ('pending','running') LIMIT 1",
            (resource_id,),
        ).fetchone()
        return bool(op)

    def evaluate_idle(self, *, now: float | None = None, busy_fn=None) -> list[dict[str, Any]]:
        now = time.time() if now is None else now
        busy_fn = busy_fn or self.is_busy
        decisions: list[dict[str, Any]] = []
        for lease in self.active_leases():
            provider = lease["provider"]
            resource_id = lease["resource_id"]
            action = "destroy" if provider == "vast" else "stop"
            if lease.get("expires_at") is not None and lease["expires_at"] <= now:
                decisions.append({"provider": provider, "resource_id": resource_id, "decision": action, "reason": "ceiling"})
                continue
            if not lease.get("started_by_app"):
                decisions.append({"provider": provider, "resource_id": resource_id, "decision": "skip", "reason": "manual_unowned"})
                continue
            if busy_fn(provider, resource_id):
                decisions.append({"provider": provider, "resource_id": resource_id, "decision": "skip", "reason": "busy"})
                continue
            if lease.get("idle_deadline") is not None and lease["idle_deadline"] <= now:
                decisions.append({"provider": provider, "resource_id": resource_id, "decision": action, "reason": "idle"})
            else:
                decisions.append({"provider": provider, "resource_id": resource_id, "decision": "skip", "reason": "active"})
        return decisions

    def record_transition(self, provider: str, resource_id: str, *, desired_state: str = "", observed_state: str = "", decision: str = "", reason: str = "", next_retry_at: float | None = None, evidence: Any = None, operation_id: int | None = None) -> None:
        self.conn.execute(
            "INSERT INTO resource_transitions(provider, resource_id, at, desired_state, observed_state, decision, reason, next_retry_at, evidence_json, operation_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (provider, resource_id, time.time(), desired_state, observed_state, decision, reason, next_retry_at, json.dumps(evidence or {}, default=str), operation_id),
        )
        self.conn.commit()

    def mark_destroy_attempt(self, provider: str, resource_id: str, outcome: str, *, now: float | None = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        lease = self.get(provider, resource_id)
        if lease is None:
            raise KeyError(f"unknown lease {provider}:{resource_id}")
        attempts = int(lease.get("delete_attempts") or 0)
        state = lease.get("destroy_state") or "none"
        next_retry = None
        if outcome == "provider_confirmed":
            state = "provider_confirmed"
            self.conn.execute("UPDATE resources SET state='destroyed', destroy_state=?, delete_attempts=?, updated_at=? WHERE provider=? AND resource_id=?", (state, attempts + 1, now, provider, resource_id))
        elif outcome == "already_absent":
            state = "already_absent"
            self.conn.execute("UPDATE resources SET state='destroyed', destroy_state=?, delete_attempts=?, updated_at=? WHERE provider=? AND resource_id=?", (state, attempts + 1, now, provider, resource_id))
        elif outcome == "requested":
            attempts += 1
            state = "abandoned" if attempts >= meta.DESTROY_MAX_ATTEMPTS else "requested"
            if state == "abandoned":
                next_retry = None
            else:
                idx = min(attempts - 1, len(meta.DESTROY_BACKOFF_S) - 1)
                next_retry = now + meta.DESTROY_BACKOFF_S[idx]
            self.conn.execute("UPDATE resources SET destroy_state=?, delete_attempts=?, next_retry_at=?, updated_at=? WHERE provider=? AND resource_id=?", (state, attempts, next_retry, now, provider, resource_id))
        elif outcome == "abandon":
            state = "abandoned"
            self.conn.execute("UPDATE resources SET destroy_state=?, delete_attempts=?, next_retry_at=NULL, updated_at=? WHERE provider=? AND resource_id=?", (state, attempts + 1, now, provider, resource_id))
        else:
            state = "outcome_unknown"
            attempts += 1
            idx = min(attempts - 1, len(meta.DESTROY_BACKOFF_S) - 1)
            next_retry = now + meta.DESTROY_BACKOFF_S[idx]
            self.conn.execute("UPDATE resources SET destroy_state=?, delete_attempts=?, next_retry_at=?, updated_at=? WHERE provider=? AND resource_id=?", (state, attempts, next_retry, now, provider, resource_id))
        self.record_transition(provider, resource_id, observed_state=str(self.get(provider, resource_id).get("state")), decision=outcome, reason="destroy_attempt")
        return self.get(provider, resource_id) or {}

    def acknowledge_abandoned(self, provider: str, resource_id: str, *, now: float | None = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        self.conn.execute(
            "UPDATE resources SET destroy_state='acknowledged_abandoned', acknowledged_at=?, updated_at=? WHERE provider=? AND resource_id=? AND destroy_state='abandoned'",
            (now, now, provider, resource_id),
        )
        self.conn.commit()
        self.record_transition(provider, resource_id, decision="acknowledge", reason="operator_acknowledged")
        return self.get(provider, resource_id) or {}

    def active_for_exit(self) -> list[dict[str, Any]]:
        """Leases that still block CLI-launched server self-exit."""
        return [r for r in self.active_leases() if r.get("destroy_state") not in ("abandoned", "acknowledged_abandoned")]

    def is_unhealthy_abandoned(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM resources WHERE destroy_state='abandoned'").fetchall()]

    def reconcile_legacy(self, provider: str, legacy_id: str, real_id: str, *, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        row = self.get(provider, legacy_id)
        if row is None:
            return False
        self.conn.execute(
            """INSERT INTO resources(provider, resource_id, profile, endpoint, gateway, started_by_app, origin, state, desired_state, observed_state, timeout_s, last_active_at, idle_deadline, expires_at, provisioned_at, evidence_json, destroy_state, delete_attempts, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(provider, resource_id) DO UPDATE SET profile=excluded.profile, endpoint=excluded.endpoint, gateway=excluded.gateway, started_by_app=excluded.started_by_app, origin=excluded.origin, state=excluded.state, timeout_s=excluded.timeout_s, last_active_at=excluded.last_active_at, idle_deadline=excluded.idle_deadline, expires_at=excluded.expires_at, evidence_json=excluded.evidence_json, updated_at=excluded.updated_at""",
            (provider, real_id, row["profile"], row["endpoint"], row["gateway"], row["started_by_app"], row["origin"], row["state"], row["desired_state"], row["observed_state"], row["timeout_s"], row["last_active_at"], row["idle_deadline"], row["expires_at"], row["provisioned_at"], row["evidence_json"], row["destroy_state"], row["delete_attempts"], now),
        )
        self.conn.execute("DELETE FROM resources WHERE provider=? AND resource_id=?", (provider, legacy_id))
        self.conn.commit()
        self.record_transition(provider, real_id, decision="reconcile", reason=f"migrated from {legacy_id}")
        return True
