"""`sacli`: CLI client and named verbs over the Salad Studio action API."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import studio_meta as meta
from salad_studio import cli_client, cli_format
from salad_studio.web import action_catalog, runtime

EXIT_OK = 0
EXIT_USAGE = 2


class Usage(Exception):
    pass


def _option_value(args: list[str], name: str, default: Any = None) -> Any:
    if name in args:
        idx = args.index(name)
        if idx + 1 < len(args) and not args[idx + 1].startswith("-"):
            return args[idx + 1]
    return default


def _has(args: list[str], name: str) -> bool:
    return name in args


def _read_text(args: list[str], *, allowed: tuple[str, ...] = ("--args", "--args-file", "--request-file")) -> str | None:
    if "--args-file" in args:
        return Path(str(_option_value(args, "--args-file"))).read_text(encoding="utf-8")
    if "--request-file" in args:
        return Path(str(_option_value(args, "--request-file"))).read_text(encoding="utf-8")
    if "--args" in args:
        idx = args.index("--args")
        if idx + 1 >= len(args):
            raise Usage("--args needs a JSON value")
        value = args[idx + 1]
        if value == "-" or value == "@-":
            return sys.stdin.read()
        if value.startswith("@"):
            return Path(value[1:]).read_text(encoding="utf-8")
        return value
    for token in args:
        if token.startswith("@"):
            return Path(token[1:]).read_text(encoding="utf-8")
    if "-" in args and any(a in args for a in ("--args", "--request-file")):
        return sys.stdin.read()
    return None


def _credentials(args: list[str]) -> dict[str, Any] | None:
    if "--keys-file" in args:
        path = _option_value(args, "--keys-file")
        if not path:
            raise Usage("--keys-file needs a path")
        data = json.loads(Path(str(path)).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise Usage("keys file must contain a JSON object")
        return data
    if "--keys-stdin" in args:
        data = json.loads(sys.stdin.read())
        if not isinstance(data, dict):
            raise Usage("keys on stdin must be a JSON object")
        return data
    env_map = {
        "SACLI_SALAD_KEY": "salad", "SACLI_HUGGINGFACE_KEY": "huggingface",
        "SACLI_CIVITAI_KEY": "civitai", "SACLI_DEEPSEEK_KEY": "deepseek",
        "SACLI_VAST_KEY": "vast",
    }
    out = {kind: os.environ[name] for name, kind in env_map.items() if name in os.environ}
    return out or None


def _base_url(args: list[str]) -> str | None:
    return _option_value(args, "--url")


def _emit(rec: dict[str, Any], args: list[str]) -> int:
    return cli_format.emit_result(rec, json_mode="--json" in args, quiet="--quiet" in args)


def _error(kind: str, message: str, args: list[str], **fields: Any) -> int:
    from salad_studio.web import outcomes
    env = outcomes.error_envelope(kind, message, **fields)
    rec = cli_format.result_record(ok=False, outcome="failed", error=env)
    return _emit(rec, args)


def _confirm_effects(reply: dict[str, Any]) -> list[dict[str, Any]]:
    return [e for e in (reply.get("effects") or []) if isinstance(e, dict) and e.get("kind") == "confirm"]


def _confirm_mode(args: list[str]) -> str:
    if "--confirm" not in args:
        return "no"
    value = _option_value(args, "--confirm")
    if value is None:
        raise Usage("--confirm needs one of: yes, no, all")
    mode = str(value).strip().lower()
    if mode not in ("yes", "no", "all"):
        raise Usage("--confirm must be yes, no, or all")
    return mode


def _invoke_action(client: cli_client.ApiClient, page: str, action: str, payload: dict[str, Any], args: list[str], *, credentials: dict[str, Any] | None = None) -> dict[str, Any]:
    """Call an action, redeeming confirm effects according to --confirm-token/--confirm."""
    token = _option_value(args, "--confirm-token")
    if token:
        return client.action(page, action, payload, confirm=str(token), credentials=credentials)
    mode = _confirm_mode(args)
    reply = client.action(page, action, payload, credentials=credentials)
    if mode == "no":
        return reply
    approvals = 0
    seen: set[str] = set()
    while True:
        confirms = [e for e in _confirm_effects(reply) if str(e.get("token") or "") and str(e.get("token")) not in seen]
        if not confirms:
            return reply
        if mode == "yes" and approvals >= 1:
            return reply
        if approvals >= 20:
            return reply
        token_value = str(confirms[0]["token"])
        seen.add(token_value)
        reply = client.action(page, action, payload, confirm=token_value, credentials=credentials)
        approvals += 1


def _action_from_reply(reply: dict[str, Any], args: list[str]) -> int:
    if isinstance(reply, dict) and reply.get("errorDetail"):
        env = reply["errorDetail"]
        rec = cli_format.result_record(ok=False, outcome="failed", error=env, correlation_id=reply.get("correlation_id"))
        return _emit(rec, args)
    if isinstance(reply, dict):
        confirms = _confirm_effects(reply)
        if confirms:
            rec = cli_format.result_record(ok=False, outcome="confirmation_required", data={"confirmations": confirms}, error=None)
            return _emit(rec, args)
    data = reply.get("result") if isinstance(reply, dict) and "result" in reply else reply
    rec = cli_format.result_record(ok=bool(reply.get("ok", True)), outcome="success", data=data, correlation_id=reply.get("correlation_id") if isinstance(reply, dict) else None)
    return _emit(rec, args)


def _make_client(args: list[str]) -> cli_client.ApiClient:
    key = cli_client.static_key()
    if "--api-key-file" in args:
        key_path = _option_value(args, "--api-key-file")
        if not key_path:
            raise Usage("--api-key-file needs a path")
        key = Path(str(key_path)).read_text(encoding="utf-8").strip()
    return cli_client.ApiClient(_base_url(args), key=key)


CLI_HELP: list[dict[str, Any]] = [
    {
        "name": "call",
        "summary": "Call any studio action through the shared server.",
        "usage": "sacli call <page>.<action> [--args JSON | --args-file PATH | @PATH | -] [options]",
        "options": [
            {"flag": "--args", "description": "Action argument JSON object (inline, @path, or - for stdin)."},
            {"flag": "--args-file", "description": "Path to a JSON file with the action argument object."},
            {"flag": "@PATH", "description": "Shorthand for --args-file PATH."},
            {"flag": "--keys-file", "description": "JSON map of per-call provider keys (salad, huggingface, civitai, deepseek, vast)."},
            {"flag": "--keys-stdin", "description": "Read the JSON provider-key map from stdin."},
            {"flag": "--api-key-file", "description": "Override the static studio API key file for this call."},
            {"flag": "--confirm", "description": "Confirmation approval mode: yes|no|all (default no)."},
            {"flag": "--confirm-token", "description": "Redeem a token from an earlier exit-3 confirmation result."},
            {"flag": "--request-file", "description": "Path to a JSON file with the action argument object (same as --args-file)."},
            {"flag": "--json", "description": "Emit one NDJSON result stream."},
            {"flag": "--url", "description": "Override the server URL (normally read from the runtime record)."},
        ],
        "examples": [
            "sacli call server.identity --json",
            "sacli call config.load_profile --args '{\"name\":\"klein\"}' --json",
            "sacli call shell.generate --args-file request.json --json",
            "sacli call tokens.reveal --args '{\"id\":\"salad\"}' --json",
        ],
        "subcommands": [],
    },
    {
        "name": "generate",
        "summary": "Queue a render on the shared server using the Prompt Editor request JSON.",
        "usage": "sacli generate --request-file PATH [--idle DURATION] [--confirm yes|no|all] [--json]",
        "options": [
            {"flag": "--request-file", "description": "ComfyUI /prompt request JSON to set and enqueue."},
            {"flag": "--idle", "description": "Idle timeout for leases started by this call, e.g. 15m."},
            {"flag": "--confirm", "description": "Approval mode for spend confirmations: yes|no|all."},
            {"flag": "--json", "description": "Emit one NDJSON result stream."},
        ],
        "examples": [
            "sacli generate --request-file request.json --no-wait --json",
            "sacli generate --request-file request.json --confirm yes",
        ],
        "subcommands": [],
    },
    {
        "name": "queue",
        "summary": "Inspect or manipulate durable jobs in the SQLite queue ledger.",
        "usage": "sacli queue <list|cancel|retry> [options]",
        "options": [
            {"flag": "--state STATE", "description": "With list, filter by durable job state."},
            {"flag": "--json", "description": "Emit one NDJSON result stream."},
        ],
        "examples": [
            "sacli queue list --json",
            "sacli queue list --state queued --json",
            "sacli queue cancel 12 --json",
        ],
        "subcommands": [
            {"name": "list", "summary": "List durable jobs from the SQLite ledger (read-only)."},
            {"name": "cancel", "summary": "Cancel an unsubmitted job by id."},
            {"name": "retry", "summary": "Retry a failed or interrupted job by id."},
        ],
    },
    {
        "name": "status",
        "summary": "Read a durable job's status from the SQLite ledger without spawning a server.",
        "usage": "sacli status <job_id> [--json]",
        "options": [{"flag": "--json", "description": "Emit one NDJSON result stream."}],
        "examples": ["sacli status 12 --json"],
        "subcommands": [],
    },
    {
        "name": "wait",
        "summary": "Poll a durable job until it reaches a terminal state or the timeout expires.",
        "usage": "sacli wait <job_id> [--timeout DURATION] [--json]",
        "options": [
            {"flag": "--timeout", "description": "Maximum wait duration in seconds or <n>s|m|h (default 1800)."},
            {"flag": "--json", "description": "Emit one NDJSON result stream."},
        ],
        "examples": ["sacli wait 12 --timeout 10m --json"],
        "subcommands": [],
    },
    {
        "name": "validate",
        "summary": "Validate request JSON locally; never spawns a server or touches stores.",
        "usage": "sacli validate [--request-file PATH | --args JSON | -] [--json]",
        "options": [
            {"flag": "--request-file", "description": "Path to request JSON to validate."},
            {"flag": "--args", "description": "Inline request JSON or @path."},
            {"flag": "--json", "description": "Emit one NDJSON result stream."},
        ],
        "examples": [
            "sacli validate --request-file request.json --json",
            "Get-Content request.json -Raw | sacli validate --json",
        ],
        "subcommands": [],
    },
    {
        "name": "import",
        "summary": "Convert pasted Civitai/Comfy generation data through the server import action.",
        "usage": "sacli import convert [--paste-file PATH] [--json]",
        "options": [{"flag": "--paste-file", "description": "File containing pasted generation/workflow text."},
                    {"flag": "--json", "description": "Emit one NDJSON result stream."}],
        "examples": ["sacli import convert --paste-file paste.txt --json"],
        "subcommands": [{"name": "convert", "summary": "Convert pasted generation data into a request."}],
    },
    {
        "name": "check",
        "summary": "Ask the server to check provider/container readiness.",
        "usage": "sacli check [--json]",
        "options": [{"flag": "--json", "description": "Emit one NDJSON result stream."}],
        "examples": ["sacli check --json"],
        "subcommands": [],
    },
    {
        "name": "profile",
        "summary": "Inspect profiles from the existing profile store.",
        "usage": "sacli profile list [--json]",
        "options": [{"flag": "--json", "description": "Emit one NDJSON result stream."}],
        "examples": ["sacli profile list --json"],
        "subcommands": [{"name": "list", "summary": "List profiles, checkpoints, and CLI option summaries."}],
    },
    {
        "name": "server",
        "summary": "Inspect or control the shared per-user studio server.",
        "usage": "sacli server <start|restart|status|stop|attach> [options]",
        "options": [
            {"flag": "--port", "description": "Port for start; 0 chooses a free port."},
            {"flag": "--drain", "description": "With stop/restart, stop accepting work and wait for queue/active ops."},
            {"flag": "--timeout", "description": "With drain, maximum wait duration."},
            {"flag": "--force", "description": "With stop/restart, force shutdown (requires --abandon when paid resources exist)."},
            {"flag": "--abandon", "description": "Explicitly acknowledge stopping with owned paid resources."},
            {"flag": "--json", "description": "Emit one NDJSON result stream."},
        ],
        "examples": [
            "sacli server status --json",
            "sacli server start --headless --port 0",
            "sacli server attach --json",
            "sacli server stop --force --json",
        ],
        "subcommands": [
            {"name": "start", "summary": "Start the shared server if none is running."},
            {"name": "restart", "summary": "Stop and restart the server."},
            {"name": "status", "summary": "Show the recorded runtime status."},
            {"name": "stop", "summary": "Refuse, drain, or force-stop the server."},
            {"name": "attach", "summary": "Return the page URL/token for the running server."},
        ],
    },
    {
        "name": "doctor",
        "summary": "Run read-only recovery and configuration checks.",
        "usage": "sacli doctor [--json]",
        "options": [{"flag": "--json", "description": "Emit one NDJSON result stream."}],
        "examples": ["sacli doctor --json"],
        "subcommands": [],
    },
    {
        "name": "downgrade",
        "summary": "Check whether rollback is safe with the current ledger state.",
        "usage": "sacli downgrade check [--json]",
        "options": [{"flag": "--json", "description": "Emit one NDJSON result stream."}],
        "examples": ["sacli downgrade check --json"],
        "subcommands": [{"name": "check", "summary": "Refuse when non-terminal jobs or active leases exist."}],
    },
    {
        "name": "auth",
        "summary": "Show or change the static per-user studio API key.",
        "usage": "sacli auth <set|show> [options]",
        "options": [
            {"flag": "--api-key-file", "description": "Read the new key from a file."},
            {"flag": "--stdin", "description": "With set, read the new key from stdin."},
            {"flag": "--restart", "description": "With set while a server runs, stop/restart to load the new key."},
            {"flag": "--abandon", "description": "With restart, acknowledge paid resources when stopping."},
            {"flag": "--json", "description": "Emit one NDJSON result stream."},
        ],
        "examples": [
            "sacli auth show --json",
            "Get-Content new-key.txt -Raw | sacli auth set --restart",
            "sacli auth set --api-key-file new-key.txt",
        ],
        "subcommands": [
            {"name": "show", "summary": "Print key path, source, and non-secret fingerprint."},
            {"name": "set", "summary": "Write a new key from stdin, --api-key-file, or SACLI_API_KEY."},
        ],
    },
]

COMMON_OPTIONS = [
    {"flag": "--json", "description": "Emit one NDJSON stream ending in one result record."},
    {"flag": "--quiet", "description": "Suppress progress, never the result."},
    {"flag": "--help", "description": "Show global help or help for a verb/sub-verb."},
    {"flag": "--version", "description": "Print CLI/schema versions and the running server version if up."},
    {"flag": "--confirm", "description": "Confirmation mode: yes|no|all (default no)."},
    {"flag": "--confirm-token", "description": "Redeem a prior confirmation token."},
    {"flag": "--keys-file", "description": "Per-call provider key JSON map."},
    {"flag": "--keys-stdin", "description": "Read provider key JSON map from stdin."},
    {"flag": "--timeout", "description": "Maximum wait duration."},
    {"flag": "--idempotency-key", "description": "Caller-supplied idempotency key for submit verbs."},
]


EXIT_MEANINGS: list[dict[str, Any]] = [
    {"code": 0, "meaning": "success"},
    {"code": 1, "meaning": "action failed or refused"},
    {"code": 2, "meaning": "usage or help-topic error"},
    {"code": 3, "meaning": "confirmation required"},
    {"code": 4, "meaning": "cannot reach or start the server"},
    {"code": 5, "meaning": "interrupted or unknown outcome"},
    {"code": 6, "meaning": "authentication or API key mismatch"},
    {"code": 7, "meaning": "client/server version skew"},
    {"code": 8, "meaning": "blocking wait timeout"},
    {"code": 9, "meaning": "doctor unhealthy"},
]

GLOBAL_USAGE = "python sacli.py <verb> [options]  (or: python -m salad_studio.cli <verb> [options])"
GLOBAL_EXAMPLES: list[str] = [
    "python sacli.py --help",
    "python sacli.py --help --json",
    "python sacli.py call server.identity --json",
    "python sacli.py queue list --json",
    "python sacli.py server status --json",
    "python sacli.py validate --request-file request.json --json",
    "python sacli.py server --help",
]

# Sub-verb help detail. Options not listed here fall back to the parent verb's
# options; every sub-verb gets explicit usage and examples so JSON consumers and
# terminal users see the right invocation instead of only the parent summary.
SUBCOMMAND_DETAILS: dict[tuple[str, str], dict[str, Any]] = {
    ("queue", "list"): {
        "usage": "sacli queue list [--state STATE] [--json]",
        "flags": ["--state", "--json"],
        "examples": ["sacli queue list --json", "sacli queue list --state queued --json"],
    },
    ("queue", "cancel"): {
        "usage": "sacli queue cancel <job_id> [--json]",
        "flags": ["--json"],
        "examples": ["sacli queue cancel 12 --json"],
    },
    ("queue", "retry"): {
        "usage": "sacli queue retry <job_id> [--json]",
        "flags": ["--json"],
        "examples": ["sacli queue retry 12 --json"],
    },
    ("import", "convert"): {
        "usage": "sacli import convert [--paste-file PATH] [--json]",
        "flags": ["--paste-file", "--json"],
        "examples": ["sacli import convert --paste-file paste.txt --json"],
    },
    ("profile", "list"): {
        "usage": "sacli profile list [--json]",
        "flags": ["--json"],
        "examples": ["sacli profile list --json"],
    },
    ("server", "start"): {
        "usage": "sacli server start [--port PORT] [--json]",
        "flags": ["--port", "--json"],
        "examples": ["sacli server start --port 0 --json"],
    },
    ("server", "restart"): {
        "usage": "sacli server restart [--port PORT] [--drain|--force] [--timeout DURATION] [--abandon] [--json]",
        "flags": ["--port", "--drain", "--force", "--timeout", "--abandon", "--json"],
        "examples": ["sacli server restart --force --json"],
    },
    ("server", "status"): {
        "usage": "sacli server status [--json]",
        "flags": ["--json"],
        "examples": ["sacli server status --json"],
    },
    ("server", "stop"): {
        "usage": "sacli server stop [--drain|--force] [--timeout DURATION] [--abandon] [--json]",
        "flags": ["--drain", "--force", "--timeout", "--abandon", "--json"],
        "examples": ["sacli server stop --force --json", "sacli server stop --drain --timeout 300 --json"],
    },
    ("server", "attach"): {
        "usage": "sacli server attach [--json]",
        "flags": ["--json"],
        "examples": ["sacli server attach --json"],
    },
    ("downgrade", "check"): {
        "usage": "sacli downgrade check [--json]",
        "flags": ["--json"],
        "examples": ["sacli downgrade check --json"],
    },
    ("auth", "set"): {
        "usage": "sacli auth set [--api-key-file PATH | --stdin] [--restart] [--abandon] [--json]",
        "flags": ["--api-key-file", "--stdin", "--restart", "--abandon", "--json"],
        "examples": [
            "Get-Content new-key.txt -Raw | sacli auth set --restart --json",
            "sacli auth set --api-key-file new-key.txt --json",
        ],
    },
    ("auth", "show"): {
        "usage": "sacli auth show [--json]",
        "flags": ["--json"],
        "examples": ["sacli auth show --json"],
    },
}


def _select_options(entry: dict[str, Any], flags: list[str] | None) -> list[dict[str, Any]]:
    options = list(entry.get("options", []))
    if flags is None:
        return options
    wanted = set(flags)
    selected = [opt for opt in options if str(opt.get("flag", "")).split()[0] in wanted]
    return selected or options


def _enrich_subcommand(verb_name: str, sub: dict[str, Any], parent: dict[str, Any]) -> dict[str, Any]:
    detail = SUBCOMMAND_DETAILS.get((verb_name, sub["name"]), {})
    return {
        **sub,
        "help_command": f"sacli {verb_name} {sub['name']} --help",
        "usage": detail.get("usage", parent.get("usage", "")),
        "options": _select_options(parent, detail.get("flags")),
        "examples": detail.get("examples", list(parent.get("examples", []))),
    }


def _enrich_verb(entry: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(entry)
    enriched["help_command"] = f"sacli {entry['name']} --help"
    enriched["subcommands"] = [
        _enrich_subcommand(entry["name"], sub, entry) for sub in entry.get("subcommands", [])
    ]
    return enriched


def _find_help_entry(name: str | None) -> dict[str, Any] | None:
    if not name:
        return None
    for entry in CLI_HELP:
        if entry["name"] == name:
            return entry
    return None


def _help_payload(target: str | None = None, sub: str | None = None) -> dict[str, Any]:
    enriched_verbs = [_enrich_verb(entry) for entry in CLI_HELP]
    if target:
        entry = next((item for item in enriched_verbs if item["name"] == target), None)
        if entry is None:
            return {
                "schema": 1,
                "error": f"unknown verb {target}",
                "verbs": enriched_verbs,
                "common_options": COMMON_OPTIONS,
                "exit_codes": list(range(10)),
                "exit_meanings": EXIT_MEANINGS,
            }
        data = dict(entry)
        selected_subcommand: dict[str, Any] | None = None
        if sub:
            selected_subcommand = next((item for item in entry.get("subcommands", []) if item["name"] == sub), None)
            if selected_subcommand is None:
                return {
                    "schema": 1,
                    "error": f"unknown sub-verb {sub} for {target}",
                    "verb": entry,
                    "common_options": COMMON_OPTIONS,
                    "exit_codes": list(range(10)),
                    "exit_meanings": EXIT_MEANINGS,
                }
            data = {
                **entry,
                "selected_subcommand": selected_subcommand,
                "subcommand": selected_subcommand,
                "usage": selected_subcommand["usage"],
                "options": selected_subcommand["options"],
                "examples": selected_subcommand["examples"],
                "help_command": selected_subcommand["help_command"],
            }
        data["common_options"] = COMMON_OPTIONS
        payload: dict[str, Any] = {
            "schema": 1,
            "verb": data,
            "usage": data.get("usage", ""),
            "options": data.get("options", []),
            "examples": data.get("examples", []),
            "common_options": COMMON_OPTIONS,
            "actions": action_catalog.catalogue() if target == "call" else [],
            "exit_codes": list(range(10)),
            "exit_meanings": EXIT_MEANINGS,
        }
        if selected_subcommand is not None:
            payload["subcommand"] = selected_subcommand
            payload["verb_name"] = target
        return payload
    return {
        "schema": 1,
        "cli": {
            "name": "sacli",
            "usage": GLOBAL_USAGE,
            "verbs": enriched_verbs,
            "common_options": COMMON_OPTIONS,
            "examples": GLOBAL_EXAMPLES,
        },
        "usage": GLOBAL_USAGE,
        "examples": GLOBAL_EXAMPLES,
        "common_options": COMMON_OPTIONS,
        "actions": action_catalog.catalogue(),
        "exit_codes": list(range(10)),
        "exit_meanings": EXIT_MEANINGS,
    }


def _print_help(target: str | None = None, sub: str | None = None, *, as_json: bool = False) -> int:
    payload = _help_payload(target, sub)
    if as_json:
        print(json.dumps(payload, indent=2, default=str))
        return EXIT_USAGE if payload.get("error") else 0
    if payload.get("error"):
        print(f"sacli: {payload['error']}", file=sys.stderr)
        return EXIT_USAGE
    if target:
        entry = payload.get("verb")
        if not entry:
            print(f"sacli: {payload.get('error', 'unknown help topic')}", file=sys.stderr)
            return EXIT_USAGE
        if "selected_subcommand" in entry:
            sub_entry = entry["selected_subcommand"]
            print(f"{entry['name']} {sub_entry['name']} - {sub_entry['summary']}")
            print(f"\nUsage: {sub_entry.get('usage', entry['usage'])}")
            print("\nOptions:")
            for opt in sub_entry.get("options", entry.get("options", [])):
                print(f"  {opt['flag']:<22} {opt['description']}")
            if sub_entry.get("examples"):
                print("\nExamples:")
                for ex in sub_entry["examples"]:
                    print(f"  {ex}")
            return 0
        print(f"{entry['name']} - {entry['summary']}")
        print(f"\nUsage: {entry['usage']}")
        if entry.get("subcommands"):
            print("\nSubcommands:")
            for sub_entry in entry["subcommands"]:
                print(f"  {sub_entry['name']:<12} {sub_entry['summary']}")
        print("\nOptions:")
        for opt in entry.get("options", []):
            print(f"  {opt['flag']:<22} {opt['description']}")
        if entry.get("examples"):
            print("\nExamples:")
            for ex in entry["examples"]:
                print(f"  {ex}")
        return 0
    print("sacli - Salad Studio CLI\n")
    print("Usage: python sacli.py <verb> [options]")
    print("       python -m salad_studio.cli <verb> [options]")
    print("\nCommands:")
    for entry in CLI_HELP:
        print(f"  {entry['name']:<12} {entry['summary']}")
        print(f"               usage: {entry['usage']}")
        if entry.get("subcommands"):
            print(f"               subcommands: {', '.join(s['name'] for s in entry['subcommands'])}")
        if entry.get("options"):
            flags = ", ".join(opt["flag"] for opt in entry["options"])
            print(f"               options: {flags}")
        print(f"               details: python sacli.py {entry['name']} --help")
    print("\nCommon options:")
    for opt in COMMON_OPTIONS:
        print(f"  {opt['flag']:<22} {opt['description']}")
    print("\nExamples:")
    print("  python sacli.py --help --json")
    print("  python sacli.py call server.identity --json")
    print("  python sacli.py queue list --json")
    print("  python sacli.py server status --json")
    print("  python sacli.py validate --request-file request.json --json")
    print("  python sacli.py server --help")
    print("\nExit codes: 0 success; 1 action failed/refused; 2 usage; 3 confirmation required; 4 server unreachable/spawn; 5 interrupted/unknown; 6 auth/key mismatch; 7 version skew; 8 wait timeout; 9 doctor unhealthy.")
    return 0


def _run_call(args: list[str]) -> int:
    positional = [a for a in args[1:] if not a.startswith("-")]
    if not positional:
        raise Usage("call needs <page>.<action>")
    target = positional[0]
    if "." not in target:
        raise Usage("call action must be <page>.<action>")
    page, action = target.split(".", 1)
    raw = _read_text(args)
    payload = json.loads(raw) if raw and raw.strip() else {}
    if not isinstance(payload, dict):
        raise Usage("action arguments must be a JSON object")
    client = _make_client(args)
    reply = _invoke_action(client, page, action, payload, args, credentials=_credentials(args))
    return _action_from_reply(reply, args)


def _run_validate(args: list[str]) -> int:
    import request_json
    raw = _read_text(args)
    if raw is None:
        raw = "" if sys.stdin.isatty() else sys.stdin.read()
    result = request_json.validate_request_text(raw or "")
    rec = cli_format.result_record(ok=bool(result.get("valid")), outcome="success" if result.get("valid") else "failed", data=result, error=None if result.get("valid") else {"kind": "refused", "message": "; ".join(result.get("errors") or [])})
    return _emit(rec, args)


def _run_queue(args: list[str]) -> int:
    sub = args[1] if len(args) > 1 and not args[1].startswith("-") else "list"
    if sub in ("list",):
        rows = cli_client.queue_rows()
        state_filter = _option_value(args, "--state")
        if state_filter:
            rows = [r for r in rows if r.get("state") == state_filter]
        rec = cli_format.result_record(ok=True, outcome="success", data=rows)
        return _emit(rec, args)
    if sub in ("cancel", "retry"):
        key = next((a for a in args[2:] if not a.startswith("-")), None)
        if not key:
            raise Usage(f"queue {sub} needs a job id")
        client = _make_client(args)
        reply = _invoke_action(client, "queue", sub, {"key": key}, args)
        return _action_from_reply(reply, args)
    raise Usage(f"unknown queue sub-verb {sub}")


def _run_status(args: list[str]) -> int:
    job_id = next((a for a in args[1:] if not a.startswith("-")), None)
    if not job_id:
        raise Usage("status needs a job id")
    row = cli_client.job_status(job_id)
    if row is None:
        return _error("not_found", f"no job {job_id}", args)
    rec = cli_format.result_record(ok=True, outcome="success", data=row, job_id=str(row.get("operation_id")))
    return _emit(rec, args)


def _run_wait(args: list[str]) -> int:
    job_id = next((a for a in args[1:] if not a.startswith("-")), None)
    if not job_id:
        raise Usage("wait needs a job id")
    timeout = float(_option_value(args, "--timeout", 1800) or 1800)
    deadline = time.time() + timeout
    while True:
        row = cli_client.job_status(job_id)
        if row is None:
            return _error("not_found", f"no job {job_id}", args)
        state = row.get("state")
        if state in ("succeeded", "failed", "cancelled", "interrupted_unknown"):
            outcome = "success" if state in ("succeeded", "cancelled") else ("interrupted_unknown" if state == "interrupted_unknown" else "failed")
            err = None if state in ("succeeded", "cancelled") else {"kind": "failed" if state == "failed" else "interrupted_unknown", "message": str(row.get("reason") or state)}
            rec = cli_format.result_record(ok=err is None, outcome=outcome, data=row, job_id=str(row.get("operation_id")), error=err)
            return _emit(rec, args)
        if time.time() >= deadline:
            return _error("timeout", "wait timed out; job persists", args)
        time.sleep(0.05)


def _run_profile(args: list[str]) -> int:
    sub = args[1] if len(args) > 1 else ""
    if sub != "list":
        raise Usage("profile sub-verb is list")
    rec = cli_format.result_record(ok=True, outcome="success", data=cli_client.profile_rows())
    return _emit(rec, args)


def _run_doctor(args: list[str]) -> int:
    checks: list[dict[str, Any]] = []
    rec_path = runtime.runtime_record_path()
    runtime_ok = cli_client.live_runtime_record() is not None
    checks.append({"id": "lock_runtime", "status": "ok" if runtime_ok else "skipped", "detail": str(rec_path), "remediation": None})
    db_path = runtime.state_db_path()
    db_exists = db_path.is_file()
    checks.append({"id": "sqlite_integrity", "status": "ok" if db_exists else "skipped", "detail": str(db_path), "remediation": None})
    checks.append({"id": "key_schema", "status": "ok" if runtime.read_api_key() else "failed", "detail": "static API key", "remediation": "run `sacli auth set`"})
    healthy = all(c["status"] != "failed" for c in checks)
    data = {"healthy": healthy, "server_running": runtime_ok, "checks": checks, "db_present": db_exists}
    rec = cli_format.result_record(ok=healthy, outcome="success" if healthy else "failed", data=data, error=None if healthy else {"kind": "doctor_unhealthy", "message": "doctor found unhealthy checks"})
    return _emit(rec, args)


def _run_downgrade(args: list[str]) -> int:
    if len(args) < 2 or args[1] != "check":
        raise Usage("downgrade check")
    from salad_studio import cli_client as cc
    conn = cc._ledger_connection()
    jobs = leases = 0
    if conn is not None:
        try:
            jobs = int(conn.execute("SELECT COUNT(*) FROM jobs WHERE state NOT IN ('succeeded','failed','cancelled','interrupted_unknown')").fetchone()[0])
            leases = int(conn.execute("SELECT COUNT(*) FROM resources WHERE state NOT IN ('destroyed')").fetchone()[0])
        finally:
            conn.close()
    blocked = bool(jobs or leases)
    data = {"blocked": blocked, "non_terminal_jobs": jobs, "active_leases": leases, "handover": []}
    rec = cli_format.result_record(ok=not blocked, outcome="failed" if blocked else "success", data=data, error={"kind": "downgrade_blocked", "message": "non-terminal work exists"} if blocked else None)
    return _emit(rec, args)


def _run_auth(args: list[str]) -> int:
    import hashlib
    sub = args[1] if len(args) > 1 else ""
    if sub == "show":
        key = cli_client.static_key()
        data = {"path": str(runtime.api_key_path()), "source": "SACLI_API_KEY" if os.environ.get("SACLI_API_KEY") else "file", "fingerprint": runtime.fingerprint(key) if key else ""}
        return _emit(cli_format.result_record(ok=True, outcome="success", data=data), args)
    if sub == "set":
        raw = None
        if "--api-key-file" in args:
            raw = Path(str(_option_value(args, "--api-key-file"))).read_text(encoding="utf-8")
        elif os.environ.get("SACLI_API_KEY"):
            raw = os.environ.get("SACLI_API_KEY")
        elif "--stdin" in args or not sys.stdin.isatty():
            raw = sys.stdin.read()
        if not raw or not raw.strip():
            raise Usage("auth set needs the key from stdin, --api-key-file, or SACLI_API_KEY")
        running = cli_client.live_runtime_record() is not None
        if running and "--restart" not in args:
            return _error("restart_required", "a server is running; pass --restart or stop it first", args)
        if running and "--restart" in args:
            try:
                _run_server(["server", "stop", "--force"] + (["--abandon"] if "--abandon" in args else []))
            except Exception:
                pass
        path = runtime.write_api_key(raw.strip())
        running_after = cli_client.live_runtime_record() is not None
        if running_after and "--restart" in args:
            cli_client.start_server()
        data = {"path": str(path), "fingerprint": runtime.fingerprint(raw.strip())}
        return _emit(cli_format.result_record(ok=True, outcome="success", data=data), args)
    raise Usage("auth set|show")


def _run_server(args: list[str]) -> int:
    sub = args[1] if len(args) > 1 else "status"
    if sub == "status":
        rec = cli_client.live_runtime_record()
        data = {"running": rec is not None, "port": (rec or {}).get("port"), "pid": (rec or {}).get("pid"), "version": (rec or {}).get("version"), "schema_version": (rec or {}).get("schema_version"), "launched_by": (rec or {}).get("launched_by"), "uptime_s": None, "health": {}, "billing_risk": {}}
        return _emit(cli_format.result_record(ok=True, outcome="success", data=data), args)
    if sub == "attach":
        client = _make_client(args)
        reply = client.action("server", "attach", {})
        data = reply.get("result") or reply.get("data") or reply
        return _emit(cli_format.result_record(ok=bool(reply.get("ok", True)), outcome="success", data=data), args)
    if sub == "start":
        rec = cli_client.live_runtime_record()
        if rec is not None:
            return _emit(cli_format.result_record(ok=True, outcome="success", data={"ok": True, "action": "start", "state": "running", "pid": rec.get("pid"), "port": rec.get("port")}), args)
        port = int(_option_value(args, "--port", 0) or 0)
        pid = cli_client.start_server(port=port)
        rec = cli_client.live_runtime_record()
        return _emit(cli_format.result_record(ok=True, outcome="success", data={"ok": True, "action": "start", "state": "running", "pid": pid, "port": (rec or {}).get("port")}), args)
    if sub in ("stop", "restart"):
        client = _make_client(args)
        mode = "drain" if "--drain" in args else ("force" if "--force" in args else "refuse")
        if mode == "refuse" and cli_client.live_runtime_record() is None:
            return _emit(cli_format.result_record(ok=True, outcome="success", data={"ok": True, "action": "stop", "state": "stopped"}), args)
        reply = client.action("server", "shutdown", {"mode": mode, "abandon": "--abandon" in args})
        data = reply.get("result") or reply.get("data") or reply
        if sub == "restart" and data.get("ok") and mode != "drain":
            cli_client.start_server(port=int(_option_value(args, "--port", 0) or 0))
        return _emit(cli_format.result_record(ok=bool(reply.get("ok", data.get("ok", True))), outcome="success", data=data), args)
    raise Usage(f"unknown server sub-verb {sub}")


def _run_generate(args: list[str]) -> int:
    client = _make_client(args)
    options = {}
    idle = _option_value(args, "--idle")
    if idle:
        options["idle_timeout_s"] = idle
    raw = _read_text(args, allowed=("--request-file",))
    if raw is None:
        return _error("preflight_unavailable", "generate preflight requires --request-file in this build", args)
    request = json.loads(raw)
    if not isinstance(request, dict):
        raise Usage("request file must contain a JSON object")
    view = client.action("editor", "view", {})
    if isinstance(view, dict) and view.get("errorDetail"):
        return _action_from_reply(view, args)
    state = (view.get("state") if isinstance(view, dict) else {}) or {}
    try:
        rev = int(state.get("rev") or 0)
    except (TypeError, ValueError):
        rev = 0
    # editor.set_json needs the text and the revision it was typed into.
    seeded = client.action("editor", "set_json", {"text": raw, "base": rev})
    if isinstance(seeded, dict) and seeded.get("errorDetail"):
        return _action_from_reply(seeded, args)
    reply = _invoke_action(client, "shell", "generate", {}, args)
    return _action_from_reply(reply, args)


def _run_check(args: list[str]) -> int:
    client = _make_client(args)
    reply = client.action("shell", "check_salad", {})
    return _action_from_reply(reply, args)


def _run_import(args: list[str]) -> int:
    if len(args) < 2 or args[1] != "convert":
        raise Usage("import convert")
    client = _make_client(args)
    payload: dict[str, Any] = {}
    if "--paste-file" in args:
        payload["paste"] = Path(str(_option_value(args, "--paste-file"))).read_text(encoding="utf-8")
    reply = client.action("import", "convert", payload)
    return _action_from_reply(reply, args)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        as_json = "--json" in args
        if args[0] == "help":
            target = args[1] if len(args) > 1 and not args[1].startswith("-") else None
            sub = args[2] if len(args) > 2 and not args[2].startswith("-") else None
            return _print_help(target, sub, as_json=as_json)
        if args[0] == "--help":
            target = args[1] if len(args) > 1 and not args[1].startswith("-") else None
            sub = args[2] if len(args) > 2 and not args[2].startswith("-") else None
            return _print_help(target, sub, as_json=as_json)
        if "--help" in args:
            verb = args[0]
            sub = args[1] if len(args) > 1 and not args[1].startswith("-") and args[1] != "--help" else None
            return _print_help(verb, sub, as_json=as_json)
        if "--version" in args:
            rec = runtime.read_runtime_record()
            print(json.dumps({"cli_version": meta.SERVER_VERSION, "schema_version": meta.SCHEMA_VERSION, "server_version": (rec or {}).get("version")}))
            return 0
        if not args:
            print("usage: sacli <verb> [options]; see --help", file=sys.stderr)
            return EXIT_USAGE
        verb = args[0]
        if verb == "call":
            return _run_call(args)
        if verb == "validate":
            return _run_validate(args)
        if verb == "queue":
            return _run_queue(args)
        if verb == "status":
            return _run_status(args)
        if verb == "wait":
            return _run_wait(args)
        if verb == "profile":
            return _run_profile(args)
        if verb == "doctor":
            return _run_doctor(args)
        if verb == "downgrade":
            return _run_downgrade(args)
        if verb == "auth":
            return _run_auth(args)
        if verb == "server":
            return _run_server(args)
        if verb == "generate":
            return _run_generate(args)
        if verb == "check":
            return _run_check(args)
        if verb == "import":
            return _run_import(args)
        raise Usage(f"unknown verb {verb}")
    except Usage as exc:
        if "--json" in args:
            return _error("bad_payload", str(exc), args)
        print(f"sacli: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except cli_client.CliError as exc:
        return _error(exc.kind, exc.message, args)
    except Exception as exc:  # noqa: BLE001 - fatal CLI errors are typed
        return _error("failed", cli_format.redact(f"{type(exc).__name__}: {exc}"), args)


if __name__ == "__main__":
    raise SystemExit(main())
