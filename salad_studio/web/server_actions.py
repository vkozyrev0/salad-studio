"""Direct registration of server control actions outside PAGE_IDS."""
from __future__ import annotations

from typing import Any

import studio_meta as meta
from salad_studio.web import runtime


def register_server_actions(table: Any, studio: Any) -> None:
    """Register server.identity/status/attach/shutdown on the action table."""
    def identity(payload: dict[str, Any], *, ctx: Any = None) -> dict[str, Any]:
        server = getattr(studio, "server", None)
        return {
            "server_version": meta.SERVER_VERSION,
            "schema_version": meta.SCHEMA_VERSION,
            "capabilities": list(runtime.CAPABILITIES),
            "pid": getattr(server, "pid", None) or __import__("os").getpid(),
            "launched_by": getattr(studio, "launched_by", "ui"),
            "channel_support": ["ui", "cli"],
        }

    def status(payload: dict[str, Any], *, ctx: Any = None) -> dict[str, Any]:
        server = getattr(studio, "server", None)
        port = getattr(studio, "port", None)
        if port is None and server is not None:
            try:
                port = int(server.server_address[1])
            except Exception:
                port = None
        try:
            port = port() if callable(port) else port
        except Exception:
            port = None
        return {
            "running": bool(server is not None),
            "port": port,
            "pid": getattr(server, "pid", None) or __import__("os").getpid(),
            "version": meta.SERVER_VERSION,
            "schema_version": meta.SCHEMA_VERSION,
            "launched_by": getattr(studio, "launched_by", None),
            "health": (getattr(getattr(studio, "health", None), "snapshot", lambda: {})() if hasattr(studio, "health") else {}),
            "billing_risk": {"active_owned": [], "unknown_ownership": [], "unconfirmed_deletes": [], "abandoned": [], "stale_leases": []},
        }

    def attach(payload: dict[str, Any], *, ctx: Any = None) -> dict[str, Any]:
        server = getattr(studio, "server", None)
        port = getattr(studio, "port", None)
        if port is None and server is not None:
            try:
                port = int(server.server_address[1])
            except Exception:
                port = None
        try:
            port = port() if callable(port) else port
        except Exception:
            port = None
        token = getattr(server, "run_token", None) or getattr(getattr(studio, "shell", None), "run_token", "") or ""
        return {
            "url": f"http://127.0.0.1:{port}/?token={token}" if port else "",
            "port": port,
            "version": meta.SERVER_VERSION,
            "schema_version": meta.SCHEMA_VERSION,
            "launched_by": getattr(studio, "launched_by", "ui"),
        }

    def shutdown(payload: dict[str, Any], *, ctx: Any = None) -> dict[str, Any]:
        mode = str(payload.get("mode") or "refuse")
        if mode not in ("refuse", "drain", "force"):
            raise ValueError("mode must be refuse, drain, or force")
        if mode == "refuse":
            return {"ok": False, "action": "shutdown", "state": "refused", "owned_resources": []}
        server = getattr(studio, "server", None)
        if server is not None and hasattr(server, "shutdown"):
            import threading, time
            def stop_later():
                time.sleep(0.1)
                try:
                    services = getattr(studio, "services", None)
                    if services is not None:
                        services.stop()
                    server.shutdown()
                    server.server_close()
                except Exception:
                    pass
            threading.Thread(target=stop_later, name="studio-shutdown", daemon=True).start()
        return {"ok": True, "action": "shutdown", "state": "draining" if mode == "drain" else "stopped", "owned_resources": []}

    table.action("server.identity")(identity)
    table.action("server.status")(status)
    table.action("server.attach")(attach)
    table.action("server.shutdown", need={"mode": str})(shutdown)
