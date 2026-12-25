"""CLI HTTP/local-ledger client and server discovery."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import studio_meta as meta
from salad_studio.web import runtime

TOKEN_HEADER = "X-Studio-Token"


class CliError(Exception):
    def __init__(self, kind: str, message: str, status: int = 0, payload: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status
        self.payload = payload or {}


def static_key() -> str:
    override = (os.environ.get("SACLI_API_KEY") or "").strip()
    if override:
        return override
    return runtime.read_api_key()


def runtime_record() -> dict[str, Any] | None:
    return runtime.read_runtime_record()


def server_alive(record: dict[str, Any] | None = None, *, timeout: float = 1.5) -> bool:
    """Whether a runtime record points at a live studio server with that pid."""
    rec = record if record is not None else runtime.read_runtime_record()
    if not isinstance(rec, dict) or not rec.get("port"):
        return False
    port = int(rec["port"])
    key = static_key()
    body = json.dumps({"page": "server", "action": "identity", "args": {}}).encode("utf-8")
    headers = {TOKEN_HEADER: key or "", "X-Studio-Channel": "cli", "Content-Type": "application/json"}
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/action", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return False
    if not isinstance(payload, dict) or not payload.get("ok"):
        return False
    ident = payload.get("result") if isinstance(payload.get("result"), dict) else payload.get("data")
    if isinstance(ident, dict) and ident.get("pid") is not None:
        try:
            expected = rec.get("pid")
            if expected is not None and int(expected) != int(ident.get("pid")):
                return False
        except (TypeError, ValueError):
            return False
    return True


def live_runtime_record(*, clean_stale: bool = True, timeout: float = 1.5) -> dict[str, Any] | None:
    """The running server's record, removing a stale record when the pid/port is dead."""
    rec = runtime.read_runtime_record()
    if rec is None:
        return None
    if server_alive(rec, timeout=timeout):
        return rec
    if clean_stale:
        runtime.remove_runtime_record()
    return None


def server_url(record: dict[str, Any] | None = None) -> str | None:
    override = (os.environ.get("SACLI_SERVER_URL") or "").strip().rstrip("/")
    if override:
        return override
    rec = record if record is not None else runtime_record()
    if not rec:
        return None
    port = rec.get("port")
    if not port:
        return None
    return f"http://127.0.0.1:{int(port)}"


class ApiClient:
    def __init__(self, base_url: str | None = None, *, key: str | None = None, timeout: float = 30.0) -> None:
        self.base_url = (base_url or server_url() or "").rstrip("/")
        self.key = key if key is not None else static_key()
        self.timeout = timeout

    def action(self, page: str, action: str, args: dict[str, Any] | None = None, *, confirm: str | None = None, credentials: dict[str, Any] | None = None, options: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
        if not self.base_url:
            raise CliError("unreachable", "no running studio server; start one with `sacli server start`")
        body: dict[str, Any] = {"page": page, "action": action, "args": args or {}}
        if confirm:
            body = {"action": "confirm", "confirm": confirm}
            if credentials:
                body["credentials"] = credentials
            if options:
                body["options"] = options
        else:
            if credentials:
                body["credentials"] = credentials
            if options:
                body["options"] = options
        req_headers = {TOKEN_HEADER: self.key or "", "X-Studio-Channel": "cli"}
        if headers:
            req_headers.update(headers)
        request = urllib.request.Request(
            f"{self.base_url}/api/action",
            data=json.dumps(body).encode("utf-8"),
            headers=req_headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
                if resp.status == 200:
                    return payload
                raise self._http_error(resp.status, payload)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                payload = {}
            raise self._http_error(int(exc.code), payload) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise CliError("unreachable", str(exc)) from None

    def _http_error(self, status: int, payload: dict[str, Any]) -> CliError:
        err = payload.get("error") if isinstance(payload, dict) else {}
        if isinstance(err, dict):
            kind = str(err.get("code") or err.get("kind") or "failed")
            message = str(err.get("message") or "request failed")
        else:
            kind, message = "failed", str(err or "request failed")
        if status == 403:
            kind = kind if kind in ("key_mismatch", "invalid_token") else "unauthorized"
        return CliError(kind, message, status=status, payload=payload)

    def identity(self) -> dict[str, Any]:
        reply = self.action("server", "identity", {})
        return reply.get("result") or reply.get("data") or reply


def _ledger_connection():
    import state_db
    path = runtime.state_db_path()
    if not Path(path).is_file():
        return None
    return state_db.connect(Path(path), readonly=False)


def queue_rows() -> list[dict[str, Any]]:
    conn = _ledger_connection()
    if conn is None:
        return []
    try:
        rows = conn.execute(
            "SELECT j.operation_id, j.profile, j.line, j.state, j.phase, j.reason, j.attempts, j.target_resource_id, j.created_at, j.updated_at, o.channel, o.origin FROM jobs j JOIN operations o ON o.id=j.operation_id ORDER BY j.operation_id"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def job_status(job_id: str) -> dict[str, Any] | None:
    conn = _ledger_connection()
    if conn is None:
        return None
    try:
        try:
            key = int(str(job_id))
        except ValueError:
            return None
        row = conn.execute("SELECT j.*, o.kind, o.origin, o.channel, o.error_json FROM jobs j JOIN operations o ON o.id=j.operation_id WHERE j.operation_id=?", (key,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def profile_rows() -> list[dict[str, Any]]:
    import profiles as profiles_mod
    out = []
    for name, profile in profiles_mod.load_all().items():
        out.append({
            "name": name,
            "mode": getattr(profile, "mode", "salad"),
            "gateway": getattr(profile, "gateway", ""),
            "checkpoints": list(getattr(profile, "checkpoints", []) or []),
            "autostart": False,
            "idle_timeout_s": None,
            "lease_ceiling_s": None,
        })
    return out


def start_server(*, port: int = 0, timeout: float = 20.0) -> int:
    """Spawn a headless studio server and wait until its runtime record answers."""
    root = Path(__file__).resolve().parents[1]
    cmd = [sys.executable, "-m", "salad_studio", "--headless"]
    if port:
        cmd += ["--port", str(port)]
    log_path = runtime.path(runtime.SERVER_LOG_NAME)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(log_path, "a", encoding="utf-8")
    try:
        proc = subprocess.Popen(cmd, cwd=str(root), stdout=log_file, stderr=subprocess.STDOUT, text=True)
    finally:
        log_file.close()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            tail = ""
            try:
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-600:]
            except OSError:
                pass
            raise CliError("spawn_failed", f"studio server exited with code {proc.returncode}: {tail.strip()}")
        rec = runtime.read_runtime_record()
        if rec is not None and str(rec.get("pid")) == str(proc.pid) and server_alive(rec):
            return int(proc.pid)
        time.sleep(0.1)
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    raise CliError("server_not_ready", f"studio server did not become ready within {timeout:g}s")
