"""Memory-only credential scope for CLI per-call provider keys."""
from __future__ import annotations

import hashlib
import json
import threading
import time

import studio_log
from dataclasses import dataclass, field
from typing import Any

KINDS = ("salad", "huggingface", "civitai", "deepseek", "vast")


def fingerprint(value: str) -> str:
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()[:12]


def credential_fingerprint(credentials: dict[str, str | None] | None) -> str:
    creds = credentials or {}
    parts: dict[str, str] = {}
    for kind in sorted(creds):
        value = creds.get(kind)
        parts[kind] = "none" if value is None or str(value).strip() == "" else fingerprint(str(value))
    return hashlib.sha256(json.dumps(parts, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]


@dataclass
class CredentialScope:
    id: str
    credentials: dict[str, str | None]
    state: str = "created"
    action_ids: set[str] = field(default_factory=set)
    job_ids: set[str] = field(default_factory=set)
    confirm_ids: set[str] = field(default_factory=set)
    created_at: float = field(default_factory=time.time)
    dropped_at: float | None = None

    def bind(self, *, action: str | None = None, job: str | None = None, confirm: str | None = None) -> None:
        if action:
            self.action_ids.add(action)
        if job:
            self.job_ids.add(job)
        if confirm:
            self.confirm_ids.add(confirm)
        self.state = "bound"

    def transfer_confirm_to_job(self, confirm_id: str, job_id: str) -> None:
        self.confirm_ids.discard(confirm_id)
        self.job_ids.add(job_id)
        self.state = "active"

    def release_token(self, confirm_id: str) -> None:
        self.confirm_ids.discard(confirm_id)

    def maybe_drop(self, *, live_jobs: set[str] | None = None) -> bool:
        if self.state in ("expired", "dropped"):
            return True
        if live_jobs is not None:
            self.job_ids &= set(live_jobs)
        if not self.job_ids and not self.confirm_ids:
            self.state = "dropped"
            self.dropped_at = time.time()
            return True
        return False


class ScopeRegistry:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._scopes: dict[str, CredentialScope] = {}

    def create(self, scope_id: str, credentials: dict[str, str | None]) -> CredentialScope:
        with self._lock:
            scope = CredentialScope(scope_id, dict(credentials))
            for value in credentials.values():
                if value is not None and str(value).strip():
                    studio_log.register_live_secret(str(value))
            self._scopes[scope_id] = scope
            return scope

    def get(self, scope_id: str | None) -> CredentialScope | None:
        with self._lock:
            return self._scopes.get(scope_id or "") if scope_id else None

    def drop(self, scope_id: str) -> None:
        with self._lock:
            scope = self._scopes.pop(scope_id, None)
            if scope:
                for value in scope.credentials.values():
                    if value is not None and str(value).strip():
                        studio_log.unregister_live_secret(str(value))
                scope.state = "dropped"
                scope.dropped_at = time.time()

    def drop_all(self) -> None:
        with self._lock:
            for scope in self._scopes.values():
                for value in scope.credentials.values():
                    if value is not None and str(value).strip():
                        studio_log.unregister_live_secret(str(value))
                scope.state = "dropped"
                scope.dropped_at = time.time()
            self._scopes.clear()

    def resolve(self, kind: str, credentials: dict[str, str | None] | None = None, *, scope: CredentialScope | None = None) -> str | None:
        source = scope.credentials if scope is not None else (credentials or {})
        if kind in source:
            value = source[kind]
            if value is None or str(value).strip() == "":
                return ""
            return str(value)
        return None


_REGISTRY = ScopeRegistry()


def registry() -> ScopeRegistry:
    return _REGISTRY


def create_scope(scope_id: str, credentials: dict[str, str | None]) -> CredentialScope:
    return _REGISTRY.create(scope_id, credentials)


def get_scope(scope_id: str | None) -> CredentialScope | None:
    return _REGISTRY.get(scope_id)


def drop_scope(scope_id: str) -> None:
    _REGISTRY.drop(scope_id)


def drop_all_scopes() -> None:
    _REGISTRY.drop_all()


def resolve_with_chain(kind: str, resolver, *, scope: CredentialScope | None = None, chain=None) -> str:
    value = _REGISTRY.resolve(kind, None, scope=scope)
    if value is not None:
        return value
    if scope is not None and kind in scope.credentials:
        return ""
    if chain is not None:
        return chain()
    return resolver(kind)
