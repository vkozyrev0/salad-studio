"""Provider-agnostic lifecycle adapters over the existing hosting keys.

`hostings.Hosting` stays the render/profile contract; this module owns the
lifecycle dataclasses and methods used by the queue and lease repository.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict
from typing import Any, Protocol, runtime_checkable

import hostings
import profiles as profiles_mod
import salad_status
import vast


@dataclass
class TargetDescriptor:
    provider: str
    resource_id: str
    profile: str
    endpoint: str
    gateway: str = ""
    checkpoints: tuple[str, ...] = ()
    state: str = "unknown"
    offer_id: Any = None
    price_usd_per_hr: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AttemptOutcome:
    failure_class: str = "success"
    provider_status: int = 0
    reason: str = ""
    prompt_id: str | None = None
    accepted: bool = False
    side_effect: str = "none"
    result: Any = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LeaseEvidence:
    provider: str
    resource_id: str
    listing_complete: bool = True
    state: str = "unknown"
    price_usd_per_hr: float | None = None
    observed_at: float = field(default_factory=time.time)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class AdapterError(Exception):
    code: str
    message: str
    retryable: bool = False
    provider_status: int | None = None

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


@runtime_checkable
class HostingLifecycle(Protocol):
    provider: str

    def capabilities(self) -> set[str]: ...
    def matches(self, request: dict[str, Any], profiles: dict[str, Any]) -> list[TargetDescriptor]: ...
    def probe(self, target: TargetDescriptor | dict[str, Any]) -> LeaseEvidence: ...
    def ensure_start(self, target: TargetDescriptor, ctx: dict[str, Any]) -> AttemptOutcome: ...
    def rent(self, offer: dict[str, Any], ctx: dict[str, Any]) -> AttemptOutcome: ...
    def stop(self, resource: Any, ctx: dict[str, Any]) -> AttemptOutcome: ...
    def destroy(self, resource: Any, ctx: dict[str, Any]) -> AttemptOutcome: ...
    def evidence(self, resource: Any) -> LeaseEvidence: ...
    def provider_ids(self) -> list[str]: ...


def _key(ctx: dict[str, Any], kind: str) -> str:
    resolver = ctx.get("resolve_key")
    if callable(resolver):
        return str(resolver(kind) or "")
    return str(ctx.get(kind) or "")


def _as_target(target: TargetDescriptor | dict[str, Any]) -> TargetDescriptor:
    if isinstance(target, TargetDescriptor):
        return target
    return TargetDescriptor(**{k: target.get(k) for k in ("provider", "resource_id", "profile", "endpoint", "gateway", "checkpoints", "state", "offer_id", "price_usd_per_hr") if k in target})


class SaladProvider:
    provider = "salad"

    def __init__(self, *, sender: Any | None = None) -> None:
        self._sender = sender

    def capabilities(self) -> set[str]:
        return {"start", "stop", "probe"}

    def matches(self, request: dict[str, Any], profiles: dict[str, Any]) -> list[TargetDescriptor]:
        required = profiles_mod.payload_unets(request)
        if not required:
            return []
        out: list[TargetDescriptor] = []
        for name, profile in (profiles or {}).items():
            if getattr(profile, "mode", "salad") != "salad":
                continue
            checkpoints = tuple(getattr(profile, "checkpoints", ()) or ())
            if not all(u in checkpoints for u in required):
                continue
            gateway = str(getattr(profile, "gateway", "") or "")
            out.append(TargetDescriptor("salad", f"salad:{name}", name, gateway, gateway, checkpoints, "unknown"))
        return out

    def probe(self, target: TargetDescriptor | dict[str, Any]) -> LeaseEvidence:
        t = _as_target(target)
        return LeaseEvidence("salad", t.resource_id, True, t.state)

    def ensure_start(self, target: TargetDescriptor, ctx: dict[str, Any]) -> AttemptOutcome:
        key = _key(ctx, "salad")
        if not key:
            return AttemptOutcome("payload_error", 401, "no Salad key", side_effect="none")
        code, payload = salad_status._group_action("start", target.gateway, key, sender=self._sender)
        if int(code) in (200, 201, 202):
            return AttemptOutcome("success", int(code), accepted=True, side_effect="accepted")
        failure = "no_contact" if int(code) in (0, 502, 503, 504, 520, 521, 522, 523, 524) else "payload_error"
        return AttemptOutcome(failure, int(code), salad_status._api_message(payload), side_effect="possible")

    def rent(self, offer: dict[str, Any], ctx: dict[str, Any]) -> AttemptOutcome:
        raise AdapterError("unsupported", "Salad has no rent operation")

    def stop(self, resource: Any, ctx: dict[str, Any]) -> AttemptOutcome:
        gateway = str(resource.get("gateway") or resource.get("endpoint") or "") if isinstance(resource, dict) else str(getattr(resource, "gateway", "") or getattr(resource, "endpoint", ""))
        key = _key(ctx, "salad")
        if not key:
            return AttemptOutcome("payload_error", 401, "no Salad key")
        code, payload = salad_status._group_action("stop", gateway, key, sender=self._sender)
        if int(code) in (200, 201, 202):
            return AttemptOutcome("success", int(code), accepted=True, side_effect="accepted")
        failure = "no_contact" if int(code) in (0, 502, 503, 504, 520, 521, 522, 523, 524) else "payload_error"
        return AttemptOutcome(failure, int(code), salad_status._api_message(payload), side_effect="possible")

    def destroy(self, resource: Any, ctx: dict[str, Any]) -> AttemptOutcome:
        return self.stop(resource, ctx)

    def evidence(self, resource: Any) -> LeaseEvidence:
        data = resource if isinstance(resource, dict) else {"provider": "salad", "resource_id": getattr(resource, "resource_id", str(resource)), "state": getattr(resource, "state", "unknown")}
        return LeaseEvidence("salad", str(data.get("resource_id", "")), True, str(data.get("state", "unknown")))

    def provider_ids(self) -> list[str]:
        return ["salad"]


class VastProvider:
    provider = "vast"

    def __init__(self, *, sender: Any | None = None) -> None:
        self._sender = sender

    def capabilities(self) -> set[str]:
        return {"rent", "stop", "destroy", "probe"}

    def matches(self, request: dict[str, Any], profiles: dict[str, Any]) -> list[TargetDescriptor]:
        required = profiles_mod.payload_unets(request)
        if not required:
            return []
        out: list[TargetDescriptor] = []
        for name, profile in (profiles or {}).items():
            if getattr(profile, "mode", "salad") != "vast":
                continue
            checkpoints = tuple(getattr(profile, "checkpoints", ()) or ())
            if not all(u in checkpoints for u in required):
                continue
            gateway = str(getattr(profile, "gateway", "") or "")
            out.append(TargetDescriptor("vast", f"vast:{name}", name, gateway, gateway, checkpoints, "unknown"))
        return out

    def probe(self, target: TargetDescriptor | dict[str, Any]) -> LeaseEvidence:
        t = _as_target(target)
        return LeaseEvidence("vast", t.resource_id, True, t.state)

    def ensure_start(self, target: TargetDescriptor, ctx: dict[str, Any]) -> AttemptOutcome:
        raise AdapterError("unsupported", "Vast uses rent, not start")

    def rent(self, offer: dict[str, Any], ctx: dict[str, Any]) -> AttemptOutcome:
        key = _key(ctx, "vast")
        if not key:
            return AttemptOutcome("payload_error", 401, "no Vast.ai key")
        offer_id = offer.get("id") if isinstance(offer, dict) else offer
        result = vast.create_instance(key, int(offer_id), image=str(ctx.get("image") or ""), label=str(ctx.get("label") or ""), env=str(ctx.get("env") or ""), sender=self._sender)
        status = int(result.get("status") or 0)
        if result.get("contract") is not None:
            return AttemptOutcome("success", status, accepted=True, side_effect="accepted", result=result)
        failure = "no_contact" if status in (0, 502, 503, 504, 520, 521, 522, 523, 524) else "payload_error"
        return AttemptOutcome(failure, status, str(result.get("error") or ""), side_effect="possible", result=result)

    def stop(self, resource: Any, ctx: dict[str, Any]) -> AttemptOutcome:
        return AttemptOutcome("payload_error", 405, "Vast stop/suspend is unverified; delete is the only destructive path", side_effect="none")

    def destroy(self, resource: Any, ctx: dict[str, Any]) -> AttemptOutcome:
        key = _key(ctx, "vast")
        contract_id = resource.get("contract_id") if isinstance(resource, dict) else getattr(resource, "resource_id", None)
        if not key:
            return AttemptOutcome("payload_error", 401, "no Vast.ai key")
        result = vast.delete_instance(key, contract_id, sender=self._sender)
        outcome = result.get("outcome")
        status = int(result.get("status") or 0)
        if outcome == "provider_confirmed":
            return AttemptOutcome("success", status, accepted=True, side_effect="accepted", result=result)
        if outcome == "already_absent":
            return AttemptOutcome("success", status, accepted=True, side_effect="none", result=result)
        failure = "no_contact" if status in (0, 502, 503, 504, 520, 521, 522, 523, 524) else "payload_error"
        return AttemptOutcome(failure, status, str(result.get("error") or ""), side_effect="possible", result=result)

    def evidence(self, resource: Any) -> LeaseEvidence:
        data = resource if isinstance(resource, dict) else {}
        return LeaseEvidence("vast", str(data.get("resource_id") or data.get("contract_id") or ""), bool(data.get("listing_complete", True)), str(data.get("state", "unknown")), data.get("price_usd_per_hr"))

    def provider_ids(self) -> list[str]:
        return ["vast"]


class FakeProvider:
    """Scripted adapter for tests and future hosting capability checks."""
    provider = "fake"

    def __init__(self, *, supports: set[str] | None = None, outcomes: dict[str, AttemptOutcome] | None = None, targets: list[TargetDescriptor] | None = None) -> None:
        self._supports = set(supports or {"probe", "ensure_start", "rent", "stop", "destroy"})
        self._outcomes = dict(outcomes or {})
        self._targets = list(targets or [])
        self.calls: list[str] = []

    def capabilities(self) -> set[str]:
        return set(self._supports)

    def matches(self, request: dict[str, Any], profiles: dict[str, Any]) -> list[TargetDescriptor]:
        return list(self._targets)

    def probe(self, target: TargetDescriptor | dict[str, Any]) -> LeaseEvidence:
        t = _as_target(target)
        return LeaseEvidence("fake", t.resource_id, True, t.state)

    def _do(self, op: str, default: AttemptOutcome) -> AttemptOutcome:
        self.calls.append(op)
        return self._outcomes.get(op, default)

    def ensure_start(self, target: TargetDescriptor, ctx: dict[str, Any]) -> AttemptOutcome:
        return self._do("ensure_start", AttemptOutcome(accepted=True, side_effect="accepted"))

    def rent(self, offer: dict[str, Any], ctx: dict[str, Any]) -> AttemptOutcome:
        return self._do("rent", AttemptOutcome(accepted=True, side_effect="accepted"))

    def stop(self, resource: Any, ctx: dict[str, Any]) -> AttemptOutcome:
        return self._do("stop", AttemptOutcome(accepted=True, side_effect="accepted"))

    def destroy(self, resource: Any, ctx: dict[str, Any]) -> AttemptOutcome:
        return self._do("destroy", AttemptOutcome(accepted=True, side_effect="accepted"))

    def evidence(self, resource: Any) -> LeaseEvidence:
        return LeaseEvidence("fake", str(getattr(resource, "resource_id", "")), True, "ready")

    def provider_ids(self) -> list[str]:
        return ["fake"]


ADAPTER_PROVIDERS = {"salad": SaladProvider, "vast": VastProvider}


def adapters() -> dict[str, HostingLifecycle]:
    return {key: cls() for key, cls in ADAPTER_PROVIDERS.items()}


def adapter_for(provider: str) -> HostingLifecycle:
    cls = ADAPTER_PROVIDERS.get(provider)
    if cls is None:
        raise AdapterError("unknown_provider", f"no provider adapter for {provider!r}")
    return cls()


def hosting_keys() -> tuple[str, ...]:
    return tuple(hostings.BY_KEY)
