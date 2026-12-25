"""Per-user store root, runtime record, API key, and runtime constants."""
from __future__ import annotations

import getpass
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

import atomic
import studio_meta as meta

STORE_ROOT_ENV = "SACLI_STORE_ROOT"
API_KEY_NAME = "studio-api-key"
RUNTIME_RECORD_NAME = "studio-runtime.json"
SERVER_LOCK_NAME = "studio-server.lock"
SPAWN_LOCK_NAME = "studio-spawn.lock"
SERVER_LOG_NAME = "studio-server.log"
STATE_DB_NAME = "studio-state.sqlite3"
AUDIT_LOG_NAME = "studio-audit.jsonl"
TOKENS_NAME = "studio-tokens.json"
TOKENS_MARKER_NAME = "studio-tokens.migrated"

SERVER_VERSION = meta.SERVER_VERSION
SCHEMA_VERSION = meta.SCHEMA_VERSION
MIN_SUPPORTED_SCHEMA = meta.MIN_SUPPORTED_SCHEMA
CAPABILITIES = (
    "credentials", "options", "invocation_lock", "confirm_binding",
    "server_control", "readonly_sqlite", "ndjson", "resolved_binding",
    "downgrade_check",
)


def store_root() -> Path:
    override = (os.environ.get(STORE_ROOT_ENV) or "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "salad"


def path(name: str) -> Path:
    return store_root() / name


def api_key_path() -> Path:
    return path(API_KEY_NAME)


def runtime_record_path() -> Path:
    return path(RUNTIME_RECORD_NAME)


def state_db_path() -> Path:
    return path(STATE_DB_NAME)


def tokens_path() -> Path:
    return path(TOKENS_NAME)


def tokens_marker_path() -> Path:
    return path(TOKENS_MARKER_NAME)


def is_local_disk(target: Path | None = None) -> bool:
    root = Path(target) if target is not None else store_root()
    text = str(root)
    if text.startswith("\\\\") or text.startswith("//"):
        return False
    if os.name == "nt":
        try:
            import ctypes
            drive = root.resolve().anchor.rstrip("\\/")
            if drive:
                kind = ctypes.windll.kernel32.GetDriveTypeW(drive + "\\")
                return kind in (2, 3)  # removable or fixed local drive
        except Exception:
            pass
    return True


def fingerprint(value: str) -> str:
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()[:12]


def credential_fingerprint(credentials: dict[str, str | None]) -> str:
    parts: dict[str, str] = {}
    for kind in sorted(credentials):
        value = credentials[kind]
        if value is None or str(value).strip() == "":
            parts[kind] = "none"
        else:
            parts[kind] = hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]
    return hashlib.sha256(
        json.dumps(parts, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:12]


def ensure_api_key(target: Path | None = None) -> str:
    key_path = Path(target) if target is not None else api_key_path()
    if key_path.is_file():
        value = key_path.read_text(encoding="utf-8").strip()
        if value:
            return value
    key_path.parent.mkdir(parents=True, exist_ok=True)
    value = os.urandom(32).hex()
    try:
        atomic.exclusive_create(key_path, value + "\n")
    except FileExistsError:
        return key_path.read_text(encoding="utf-8").strip()
    return value


def write_api_key(value: str, target: Path | None = None) -> Path:
    key_path = Path(target) if target is not None else api_key_path()
    atomic.write_text(key_path, (value or "").strip() + "\n")
    atomic.set_user_only(key_path)
    return key_path


def read_api_key(target: Path | None = None) -> str:
    key_path = Path(target) if target is not None else api_key_path()
    try:
        return key_path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def read_runtime_record(target: Path | None = None) -> dict[str, Any] | None:
    rec_path = Path(target) if target is not None else runtime_record_path()
    try:
        data = json.loads(rec_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def write_runtime_record(record: dict[str, Any], target: Path | None = None) -> Path:
    rec_path = Path(target) if target is not None else runtime_record_path()
    atomic.write_text(rec_path, json.dumps(record, indent=2) + "\n")
    return rec_path


def remove_runtime_record(target: Path | None = None) -> None:
    rec_path = Path(target) if target is not None else runtime_record_path()
    try:
        rec_path.unlink()
    except FileNotFoundError:
        pass


class FileLock:
    """A non-blocking OS file lock (msvcrt on Windows, fcntl on POSIX)."""
    def __init__(self, target: Path) -> None:
        self.path = Path(target)
        self._fd: int | None = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if os.name == "nt":
                import msvcrt
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def release(self) -> None:
        if self._fd is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(self._fd, 0, os.SEEK_SET)
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._fd, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            try:
                os.close(self._fd)
            finally:
                self._fd = None

    def __enter__(self):
        if not self.acquire():
            raise BlockingIOError(f"lock busy: {self.path}")
        return self

    def __exit__(self, *_exc):
        self.release()


def server_lock_path() -> Path:
    return path(SERVER_LOCK_NAME)


def spawn_lock_path() -> Path:
    return path(SPAWN_LOCK_NAME)


def check_local_store_root(target: Path | None = None) -> str:
    """Return an actionable refusal message, or "" when the root is usable."""
    root = Path(target) if target is not None else store_root()
    if is_local_disk(root):
        return ""
    local = str(Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "salad")
    return f"store root {root} is on a network/roamed path; set SACLI_STORE_ROOT={local}"
