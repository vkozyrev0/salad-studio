"""The Studio metadata document: what a unet family is, and the AI layer's hints.

One JSON document carries the two things that used to be code literals:

- ``routing.families`` — what counts as a unet family: the checkpoints that
  belong to it (``unets``), the substrings that catch a variant (``markers``),
  and the container image that runs it (``image``, informational). **Which
  profile serves which checkpoint is not here**: that is each profile's own
  ``checkpoints`` list (:mod:`profiles`), so growing it is a Config-page edit.
  This section is the seed a new built-in profile starts from and the table that
  tells two checkpoints apart when a list is checked for mixing families.
- ``routing.families.<family>.startup_probe`` / ``readiness_probe`` — the probe
  settings that family's container runs: its ``path``, ``port``,
  ``initial_delay_seconds``, ``period_seconds``, ``timeout_seconds`` and
  ``failure_threshold``. They are what a config with nothing stored starts from,
  and what the Config page falls back to when neither its stored policy nor a
  live group read answers.
- ``routing.families.<family>.deployment`` — what it takes to run that family's
  image on a host: the build context, the base image, the build arg, the ports
  the container answers on, and the environment entries it reads (with the
  token slot or literal that supplies each one). The Config page's Container images
section renders this;
  :mod:`image_deploy` builds the deploy commands from it.
- ``queue.idle_stop_s`` — how long a container may sit idle before the queue
  stops it, in seconds (one hour by default).
- ``prompt`` — the instruction the AI layer sends: role, task, house rules and
  the reply contract.

Search order: the user's document (``~/.config/salad/studio-metadata.json``)
when it is present and usable, else the shipped default beside this module.
Editing either one changes the family table and the AI instruction with no code
edit.

Both consumers take the loaded document as a parameter, so a test points at a
temp file and observes the effect without monkeypatching.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import atomic

CONFIG_HOME = Path.home() / ".config"
USER_PATH = (Path(__import__("os").environ["SACLI_STORE_ROOT"]).expanduser() if __import__("os").environ.get("SACLI_STORE_ROOT") else CONFIG_HOME / "salad") / "studio-metadata.json"
DEFAULT_PATH = Path(__file__).resolve().parent / "studio-metadata.json"

# Routing keys, in the document's own vocabulary.
IMAGE = "image"
UNETS = "unets"
MARKERS = "markers"

# Per-family deployment settings: where the image is built from and what a host
# has to be told. ``env`` entries name a Tokens-tab slot (``token``) or carry a
# literal (``value``), so a page can show a secret masked and a command can use
# the real one.
DEPLOYMENT = "deployment"
CONTEXT = "context"
BASE_IMAGE = "base_image"
BUILD_ARG = "build_arg"
PORTS = "ports"
PORT_API = "api"
PORT_COMFY = "comfy"
ENV = "env"
ENV_NAME = "name"
ENV_VALUE = "value"
ENV_TOKEN = "token"
ENV_NOTE = "note"
GPU = "gpu"
DISK_GB = "disk_gb"
VCPU = "vcpu"
MEMORY_GB = "memory_gb"

# Per-family probe settings: the document's names for the two probes, the
# policy's names for what it carries (``startup`` / ``readiness``), and the six
# settings each one is made of.
STARTUP_PROBE = "startup_probe"
READINESS_PROBE = "readiness_probe"
STARTUP = "startup"
READINESS = "readiness"
PROBE_KEYS = (
    "path",
    "port",
    "initial_delay_seconds",
    "period_seconds",
    "timeout_seconds",
    "failure_threshold",
)

# The queue's idle-stop timeout, in seconds, when the document does not say.
DEFAULT_IDLE_STOP_S = 900
IDLE_STOP = "idle_stop_s"
META_VERSION = 2
META_VERSION_KEY = "meta_version"

# Shared server/CLI constants (Phase 0 of designs/salad-studio-cli.md).
SERVER_VERSION = "0.1.0"
SCHEMA_VERSION = 1
MIN_SUPPORTED_SCHEMA = 1
WAIT_MAX_S = 1800
LEASE_CEILING_S = 7200
IDLE_TICK_S = 15
SERVER_IDLE_GRACE_S = 900
MAINTENANCE_LOCK_CAP_MS = 5000
RECONCILE_PROVIDER_DEADLINE_S = 30
STATE_DB_MAX_BYTES = 256 * 1024 * 1024
SPEC_BUDGET_BYTES = int(0.6 * STATE_DB_MAX_BYTES)
CORE_PRUNE_TICK_S = 60
PRUNE_BATCH_ROWS = 500
CONFIRM_TTL_S = 600
INVOCATION_TTL_S = 120
LOCK_WAIT_S = 30
MAX_LOCK_WAITERS = 16
UI_PRIORITY_WAIT_S = 5
MAX_PENDING_PER_LINE = 64
MAX_NONTERMINAL = 256
MAX_CONCURRENT_RENDERS = 4
MAX_MUTATIONS_PER_MIN = 120
MAX_OWNED_PAID_RESOURCES = 4
OUTBOX_EXPORT_QUEUE = 4096
OUTBOX_EXPORT_BATCH = 256
OUTBOX_EXPORT_INTERVAL_S = 1
AUTH_FAILURE_BUFFER = 100
OUTBOX_PRUNE_S = 86400
CLI_READY_TIMEOUT_S = 30
BIND_REPROBE_S = 2
MAX_ATTEMPTS = 6
RETRY_SLEEP_S = 8
DESTROY_MAX_ATTEMPTS = 6
DESTROY_BACKOFF_S = (60, 300, 900, 3600, 7200, 7200)
AUDIT_ROTATE_BYTES = 10 * 1024 * 1024
AUDIT_ROTATE_COUNT = 5
IDEMPOTENCY_RETENTION_S = 100800
FINISHED_RETENTION_S = 14400


def _empty(source: str, error: str) -> dict[str, Any]:
    """A document with nothing in it, plus why it could not be read."""
    return {
        "version": 0,
        "meta_version": 0,
        "routing": {"families": {}},
        "queue": {IDLE_STOP: DEFAULT_IDLE_STOP_S},
        "prompt": {"role": "", "task": "", "rules": [], "reply_contract": "", "provenance": ""},
        "source": source,
        "error": error,
    }


def idle_stop_s(value: Any) -> int:
    """A positive idle timeout in seconds, or the one-hour default.

    A hand-edited ``0``, a negative number or a word would either stop a
    container the moment it went quiet or never stop it, so anything that is not
    a positive whole number reads as the default.
    """
    try:
        seconds = int(float(value))
    except (TypeError, ValueError):
        return DEFAULT_IDLE_STOP_S
    return seconds if seconds > 0 else DEFAULT_IDLE_STOP_S


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _text_list(value: Any) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = _text(item)
        if text and text not in out:
            out.append(text)
    return out


def _probe(raw: Any) -> dict[str, Any]:
    """One probe's documented settings, and only those.

    A hand-edited document can carry a key the policy has never heard of, so
    only the six named settings pass through; a probe the document does not
    describe at all reads as ``{}``.
    """
    if not isinstance(raw, dict):
        return {}
    return {key: raw[key] for key in PROBE_KEYS if key in raw}


def _env_entries(raw: Any) -> list[dict[str, str]]:
    """The documented environment entries, each with a name and what supplies it.

    An entry with neither a token slot nor a literal is dropped: it would only
    show a name the deploy commands could not fill in.
    """
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = _text(item.get(ENV_NAME))
        if not name:
            continue
        entry = {
            ENV_NAME: name,
            ENV_VALUE: _text(item.get(ENV_VALUE)),
            ENV_TOKEN: _text(item.get(ENV_TOKEN)),
            ENV_NOTE: _text(item.get(ENV_NOTE)),
        }
        if entry[ENV_VALUE] or entry[ENV_TOKEN]:
            out.append(entry)
    return out


def _deployment(raw: Any) -> dict[str, Any]:
    """One family's deployment settings, and only the keys this app knows.

    A hand-edited document can carry anything, so the ports, the env list and
    the numbers are coerced here: what reaches a page or a command line is what
    the app can actually use. A family that documents nothing reads as ``{}``.
    """
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {
        CONTEXT: _text(raw.get(CONTEXT)),
        BASE_IMAGE: _text(raw.get(BASE_IMAGE)),
        BUILD_ARG: _text(raw.get(BUILD_ARG)),
        GPU: _text(raw.get(GPU)),
        ENV: _env_entries(raw.get(ENV)),
    }
    ports = raw.get(PORTS) if isinstance(raw.get(PORTS), dict) else {}
    out[PORTS] = {
        key: _port(ports.get(key)) for key in (PORT_API, PORT_COMFY)
    }
    for key in (DISK_GB, VCPU, MEMORY_GB):
        out[key] = _positive_int(raw.get(key))
    if not any(
        (
            out[CONTEXT],
            out[BASE_IMAGE],
            out[BUILD_ARG],
            out[GPU],
            out[ENV],
            any(out[PORTS].values()),
            out[DISK_GB],
            out[VCPU],
            out[MEMORY_GB],
        )
    ):
        return {}
    return out


def _port(value: Any) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError):
        return 0
    return port if 0 < port < 65536 else 0


def _positive_int(value: Any) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _families(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for key, entry in raw.items():
        name = _text(key)
        if not name:
            continue
        data = entry if isinstance(entry, dict) else {}
        out[name] = {
            IMAGE: _text(data.get(IMAGE)),
            UNETS: _text_list(data.get(UNETS)),
            MARKERS: _text_list(data.get(MARKERS)),
            DEPLOYMENT: _deployment(data.get(DEPLOYMENT)),
            STARTUP_PROBE: _probe(data.get(STARTUP_PROBE)),
            READINESS_PROBE: _probe(data.get(READINESS_PROBE)),
        }
    return out


def normalise(data: dict[str, Any], *, source: str = "") -> dict[str, Any]:
    """A parsed document in one shape, with the fields a hand-edit can break filled in."""
    routing = data.get("routing") if isinstance(data.get("routing"), dict) else {}
    queue = data.get("queue") if isinstance(data.get("queue"), dict) else {}
    prompt = data.get("prompt") if isinstance(data.get("prompt"), dict) else {}
    version = data.get("version")
    try:
        version = int(version)
    except (TypeError, ValueError):
        version = 0
    meta_version = data.get(META_VERSION_KEY)
    try:
        meta_version = int(meta_version)
    except (TypeError, ValueError):
        meta_version = 0
    return {
        "version": version,
        "meta_version": meta_version,
        "routing": {"families": _families(routing.get("families"))},
        "queue": {IDLE_STOP: idle_stop_s(queue.get(IDLE_STOP))},
        "prompt": {
            "role": _text(prompt.get("role")),
            "task": _text(prompt.get("task")),
            "rules": _text_list(prompt.get("rules")),
            "reply_contract": _text(prompt.get("reply_contract")),
            "provenance": _text(prompt.get("provenance")),
        },
        "source": source,
        "error": "",
    }


def _read(path: Path) -> tuple[dict[str, Any] | None, str]:
    """``(document, error)`` for one file. Never raises on a bad file."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as e:
        return None, f"cannot read {path}: {e}"
    if not raw.strip():
        return None, f"{path} is empty"
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as e:
        return None, f"{path} is not JSON: {e}"
    if not isinstance(data, dict):
        return None, f"{path} is not a JSON object"
    return data, ""


def migrate_user_document(data: dict[str, Any], path: Path) -> tuple[dict[str, Any], str]:
    """Rewrite a pre-v2 user document whose idle timeout is the old shipped 3600.

    Only the shipped legacy value is migrated; any other value is an explicit
    override. The rewrite is atomic; a write failure leaves the migrated values
    in memory and returns a warning for ``error``.
    """
    if not isinstance(data, dict):
        return data, ""
    queue = data.get("queue") if isinstance(data.get("queue"), dict) else {}
    raw_version = data.get(META_VERSION_KEY)
    try:
        has_version = int(raw_version) >= META_VERSION
    except (TypeError, ValueError):
        has_version = False
    if has_version:
        return data, ""
    try:
        idle = int(float(queue.get(IDLE_STOP)))
    except (TypeError, ValueError):
        return data, ""
    if idle != 3600:
        return data, ""
    migrated = json.loads(json.dumps(data))
    migrated[META_VERSION_KEY] = META_VERSION
    migrated.setdefault("queue", {})[IDLE_STOP] = DEFAULT_IDLE_STOP_S
    try:
        atomic.write_text(path, json.dumps(migrated, indent=2) + "\n")
    except OSError as exc:
        return migrated, f"migration write failed for user metadata: {exc}"
    return migrated, ""


def load(path: Path | None = None) -> dict[str, Any]:
    """The metadata document, normalised, from ``path`` or the search order.

    A broken user document falls back to the shipped default rather than
    aborting startup; the reason is carried in the ``error`` field so the app
    can log it instead of silently using different rules.
    """
    if path is not None:
        target = Path(path)
        data, error = _read(target)
        if data is None:
            return _empty(str(target), error)
        return normalise(data, source=str(target))
    if USER_PATH.is_file():
        data, error = _read(USER_PATH)
        if data is not None:
            migrated, warning = migrate_user_document(data, USER_PATH)
            doc = normalise(migrated, source=str(USER_PATH))
            if warning:
                doc["error"] = warning
            return doc
        fallback, _ = _read(DEFAULT_PATH)
        if fallback is None:
            return _empty(str(USER_PATH), error)
        doc = normalise(fallback, source=str(DEFAULT_PATH))
        doc["error"] = error
        return doc
    data, error = _read(DEFAULT_PATH)
    if data is None:
        return _empty(str(DEFAULT_PATH), error)
    return normalise(data, source=str(DEFAULT_PATH))


def families(doc: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """The routing table: family name to its group, image, unets, markers and probes."""
    routing = (doc or {}).get("routing")
    if not isinstance(routing, dict):
        return {}
    found = routing.get("families")
    return found if isinstance(found, dict) else {}


_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def default() -> dict[str, Any]:
    """The document from the search order, cached until that file changes.

    Routing asks for it once per graph node, so the file is read once and
    re-read only when its mtime moves: editing the document takes effect in a
    running app with no restart.
    """
    target = USER_PATH if USER_PATH.is_file() else DEFAULT_PATH
    try:
        stamp = target.stat().st_mtime
    except OSError:
        stamp = -1.0
    key = str(target)
    hit = _CACHE.get(key)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    doc = load()
    _CACHE[key] = (stamp, doc)
    return doc


def family_for_unet(unet: str, doc: dict[str, Any] | None) -> str:
    """Which family serves this checkpoint, or ``""`` when the document is silent.

    An exact name listed under a family wins. Otherwise the family whose marker
    appears **earliest** in the name wins, longest marker breaking a tie: the
    SNOFS cut is named ``snofs…_distilledV12KleinFp8`` and matches both families,
    and a marker test that ran in the wrong order would send it to the plain
    Klein group. ``""`` means "no metadata entry", which the caller refuses.
    """
    name = _text(unet)
    if not name:
        return ""
    low = name.lower()
    table = families(doc)
    for family, entry in table.items():
        if any(low == listed.lower() for listed in entry.get(UNETS, [])):
            return family
    best: tuple[int, int, int, str] | None = None
    for order, (family, entry) in enumerate(table.items()):
        for marker in entry.get(MARKERS, []):
            at = low.find(marker.lower())
            if at < 0:
                continue
            score = (at, -len(marker), order, family)
            if best is None or score < best:
                best = score
    return best[3] if best is not None else ""


def entry_for_family(family: str, doc: dict[str, Any] | None) -> dict[str, Any]:
    """The family's entry: its checkpoints, markers, image, deployment and probes."""
    return families(doc).get(
        family,
        {
            IMAGE: "",
            UNETS: [],
            MARKERS: [],
            DEPLOYMENT: {},
            STARTUP_PROBE: {},
            READINESS_PROBE: {},
        },
    )


def image_for_family(family: str, doc: dict[str, Any] | None) -> str:
    """The container image recorded for ``family``, informational."""
    return _text(entry_for_family(family, doc).get(IMAGE))


def deployment_for_family(family: str, doc: dict[str, Any] | None) -> dict[str, Any]:
    """What it takes to run ``family``'s image on a host, or ``{}``.

    The ports, the build arg, the base image and the environment entries the
    container reads, with the token slot or literal that supplies each entry.
    A family the document does not document, or one whose entry carries no
    deployment block, comes back ``{}`` rather than raising.
    """
    entry = entry_for_family(_text(family), doc).get(DEPLOYMENT)
    return dict(entry) if isinstance(entry, dict) else {}


def probe_settings_for_family(
    family: str, doc: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The documented probe settings for ``family``: ``startup`` and ``readiness``.

    Each kind carries the six settings the document names and only those, so a
    stray key in a hand-edited document never reaches a policy. A kind the
    document does not document is left out, and a family it does not name comes
    back ``{}``: a broken document must leave the Config page's fields empty, not
    abort the page reading them.
    """
    if not isinstance(doc, dict):
        return {}
    entry = entry_for_family(_text(family), doc)
    out: dict[str, Any] = {}
    for kind, key in ((STARTUP, STARTUP_PROBE), (READINESS, READINESS_PROBE)):
        probe = _probe(entry.get(key))
        if probe:
            out[kind] = probe
    return out


def idle_stop_seconds(doc: dict[str, Any] | None) -> int:
    """The queue's idle-stop timeout from the document, one hour by default."""
    queue = (doc or {}).get("queue")
    if not isinstance(queue, dict):
        return DEFAULT_IDLE_STOP_S
    return idle_stop_s(queue.get(IDLE_STOP))


def instruction(doc: dict[str, Any] | None) -> str:
    """The AI layer's system message, assembled from the document.

    Nothing here is a literal: the role, the task, the rules and the reply
    contract all come from the metadata, so editing the document changes the
    instruction that is actually sent.
    """
    prompt = (doc or {}).get("prompt")
    if not isinstance(prompt, dict):
        return ""
    parts = [_text(prompt.get("role")), _text(prompt.get("task"))]
    parts += [f"- {rule}" for rule in _text_list(prompt.get("rules"))]
    parts.append(_text(prompt.get("reply_contract")))
    return "\n".join(part for part in parts if part)
