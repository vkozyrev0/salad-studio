"""Persisted causal trace context helpers."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class TraceContext:
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    invocation_id: str | None = None
    job_id: int | None = None
    operation_id: int | None = None
    attempt_id: int | None = None
    parent_id: int | None = None
    server_incarnation: str = ""
    channel: str = "ui"
    origin: str = "ui"
    target_resource_id: str | None = None
    provider_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def new_server_incarnation() -> str:
    return str(uuid.uuid4())


def new_trace(*, channel: str = "ui", origin: str = "ui", invocation_id: str | None = None, correlation_id: str | None = None, server_incarnation: str = "") -> TraceContext:
    return TraceContext(
        correlation_id=correlation_id or str(uuid.uuid4()),
        invocation_id=invocation_id,
        server_incarnation=server_incarnation,
        channel=channel,
        origin=origin,
    )


def child(trace: TraceContext, **updates: Any) -> TraceContext:
    data = trace.to_dict()
    data.update({k: v for k, v in updates.items() if k in data})
    return TraceContext(**data)
