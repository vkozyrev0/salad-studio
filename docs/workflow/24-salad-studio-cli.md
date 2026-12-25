# Salad Studio CLI (`sacli`)

`sacli` is a command-line client for other repositories and agents. It drives the shared per-user studio server over its existing action API and reads the durable SQLite ledger for status/queue views.

## Invocation

From the repository root:

```powershell
python sacli.py --help
python sacli.py --help --json
python sacli.py <verb> --help
python sacli.py server stop --help
python sacli.py --version
python sacli.py call server.identity --json
```

Global `--help` lists every command with its usage, flags, subcommands, examples, common options, and exit codes. `sacli <verb> --help` and `sacli <verb> <sub-verb> --help` show that command's usage, options, and examples; add `--json` for the structured help payload.

From another checkout, use the absolute launcher path or set `PYTHONPATH` to this checkout:

```powershell
python C:\path\to\salad-studio\sacli.py status 12 --json
$env:PYTHONPATH = "C:\path\to\salad-studio"
python -m salad_studio.cli profile list --json
```

No packaging or console entry point is created; the launcher binds the stores once and calls the CLI module.

## Authentication and server

The static API key lives at `~/.config/salad/studio-api-key` (or under `SACLI_STORE_ROOT`). `sacli auth show --json` returns path/source/fingerprint without the value. `sacli auth set` reads stdin, `--api-key-file`, or `SACLI_API_KEY`; while a server is running it requires `--restart`.

The CLI attaches to the running per-user server from the runtime record, or starts it headless for mutating/server verbs. Read-only verbs (`status`, `wait`, `queue list`, `profile list`, `doctor`, `validate`, `--help`, `--version`, `auth show`) never spawn a server.

## Verbs

- `call <page>.<action>` with `--args JSON`, `--args-file PATH`, `@PATH`, or stdin JSON.
- `generate` with render/request options; `--request-file` supplies the resolved request.
- `queue list`, `queue cancel`, `queue retry`.
- `status <job_id>`, `wait <job_id> [--timeout]`.
- `validate` — pure local request JSON validation.
- `import convert` — conversion through the server action.
- `check` — provider readiness checks through server actions.
- `profile list`.
- `server start`, `server restart`, `server status`, `server stop`, `server attach`.
- `doctor`, `downgrade check`.
- `auth set`, `auth show`.

Common flags: `--json`, `--quiet`, `--progress`, `--help`, `--version`, `--confirm yes|no|all`, `--confirm-token TOKEN`, `--keys-file PATH`, `--keys-stdin`, `SACLI_*_KEY`, `--api-key-file PATH`, `--timeout`, `--idempotency-key`.

## Confirmation and costs

Spend/destructive actions issue confirm effects. With no `--confirm`/`--confirm-token`, the CLI exits 3 and prints the confirmations. `--confirm yes` approves one planned step; `--confirm all` prints and approves each step; `--confirm-token` redeems an earlier token. Preflight performs no persisted or provider-mutating side effects.

## Output and exit codes

`--json` writes one NDJSON stream ending in a single `result` record with `schema: 1`. Human mode writes the result to stdout and diagnostics to stderr; `--quiet` suppresses progress only.

Exit codes: 0 success; 1 action failed/refused; 2 usage error; 3 confirmation required; 4 cannot reach/start server; 5 interrupted/unknown; 6 authentication/key mismatch; 7 version skew; 8 blocking wait timeout; 9 doctor unhealthy.

## Stores and migration

Per-user state lives under `~/.config/salad/` (override with `SACLI_STORE_ROOT`): `studio-api-key`, `studio-runtime.json`, `studio-state.sqlite3`, `studio-audit.jsonl`, `studio-tokens.json`, and the JSON profile/vast/history/catalog stores. Provider tokens migrate once from the legacy repo file with a `studio-tokens.migrated` marker and tombstoned cleared slots. Metadata `queue.idle_stop_s` migrates from 3600 to 900 with `meta_version` 2.

Upgrade is server-first: start the new server, verify `doctor`, then use the CLI. Rollback: run `sacli downgrade check --json`, list and hand over owned resources, stop the server, keep SQLite/lease/audit files, and restore the previous revision.

## Verification examples

```powershell
python sacli.py --help --json
python sacli.py validate --request-file request.json --json
python sacli.py profile list --json
python sacli.py status 1 --json
python sacli.py doctor --json
```
