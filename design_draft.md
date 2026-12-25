# Salad Studio CLI (`sacli`)

*   **Author:** Victor Kozyrev
*   **Status:** Draft
*   **Date:** 2026-12-24

--------------------------------------------------------------------------------

## Overview

Salad Studio is a local Windows tool made of a Python standard-library HTTP server on loopback and an Angular page. Every studio operation is an entry in one action table reached through `POST /api/action`. The server owns the single core thread, the render queue, the profile and token stores, and the API authentication token.

This design adds a command-line interface, working name `sacli`, for other repositories and LLM agents. The CLI is a client of the studio's own server: it drives the existing action table over the authenticated HTTP API and uses the same server queue as the page. It adds the pieces an external caller needs: CLI parameters for profile and option selection, a static stored API key, ephemeral per-call provider keys, the existing confirmation flow with an explicit confirm option, optional start or rent of a profile's instance with server-side guardrails, resource leases that stop or destroy only app-started instances after idle, durable queue jobs in a per-user SQLite database with provider-agnostic target reassignment, and a documented output and exit-code contract with machine-readable help.

There is one shared studio server process per operating-system user. The CLI starts it headless when none is running, the page attaches to it when it is present, and the CLI-launched server exits after idle cleanup when its work and resources are gone.

## The Problem

Other repositories and LLM agents need to run and manage renders, inspect and change studio configuration, and start or clean up paid instances without a person driving the browser page. Today the studio is shaped for the browser session, and that leaves gaps outside it:

- **No stable external entry point.** The HTTP API needs a run token minted at every server start and printed only to the terminal. A static profile of server address, port, and credentials for other programs does not exist, and the server is written to refuse arbitrary local programs.
- **Page-shaped actions and shared state.** Actions read in-memory form values, the active profile, the editor JSON, and controller selections set by earlier calls. A CLI that replays select-then-act sequences can interleave with another caller or an open page, and a failure halfway through leaves changed state behind.
- **No safe spending boundary for external callers.** Some handlers that spend money or change cloud configuration have no confirmation step, and autostart guardrails would exist only in a CLI wrapper unless the server owns them. There is no structured callback to show what will be spent before a caller approves it.
- **Secrets on the command line.** Passing provider keys or the studio API key as command-line values exposes them in process listings and shell history. There is no request-scoped way to use a provider key for one call without writing it to the studio token store.
- **In-memory queue and fixed targets.** Queued jobs disappear when the server restarts. A job is bound to the endpoint chosen when it was created; if a Vast.ai instance is shut down by its owner or a Salad group stops, the job retries a dead endpoint and then fails, and it cannot move to another capable instance.
- **Idle cleanup is coarse.** One server-wide timeout applies per profile line, counts from the last job, and only stops Salad groups. Vast.ai instances have no stored ownership or delete path, and a timeout tied to the global queue can be held open forever by one stuck or waiting job.
- **Thin machine contract and audit trail.** There is no stable structured result, exit-code table, durable job record, progress reason, or per-caller trace. The studio log is a bounded memory buffer, and nothing records who asked for a rent, stop, or delete.

Paid resources make these gaps costly: a job that cannot recover or an instance that never reaches cleanup keeps billing, and an agent that cannot tell refusal from success or a retryable failure from an accepted render will make the wrong next call.

## Goals

*   Provide one CLI (`sacli`) that gives other repositories and LLM agents the same capabilities as the studio's HTTP API, plus named convenience verbs, using the existing action table and server mechanisms.
*   Make the studio server's API key static, stored per user at `~/.config/salad/studio-api-key`, changed only by explicit configuration change, and read by both server and CLI without ever appearing as a plain value on argv.
*   Keep one shared studio server process per operating-system user as the single owner of stores, queue, jobs, leases, idle timers, confirmations, credential scope, and audit. The CLI attaches to it or starts it headless; the page attaches to it or starts it; a CLI-launched server exits when idle with no work or clients.
*   Support per-call ephemeral provider keys through file, stdin, or environment channels with a defined no-key sentinel, falling back to the existing token resolution chain and never writing passed values to studio storage.
*   Enforce spending and destructive-operation authority on the server: every handler that spends, provisions, destroys, or changes cloud configuration uses the existing confirm-token flow, and autostart guardrails live in the server actions so that every caller, including generic `call`, receives the same limits.
*   Give the CLI a clear confirmation contract through `--confirm yes|no|all` and `--confirm-token`, with structured confirmation results, zero side effects before confirmation, approval text printed before redemption, and typed terminal outcomes that do not depend on `ok` alone.
*   Serialize compound CLI verbs per invocation with a server-side lock and snapshot/restore of shared state so concurrent external callers cannot interleave their select-edit-generate changes.
*   Replace the global queue-empty idle clock with durable per-resource leases: a resource is idle based on its own assigned work and operations, the default idle timeout is 15 minutes for all app-started resources, and CLI overrides apply only to leases that call starts or adopts.
*   Bound every non-progressing state: waiting-for-target jobs have a maximum wait, leases carry an absolute ceiling, and legacy records receive startup grace. On expiry, stop app-started Salad groups and destroy app-started Vast.ai instances only after confirmed provider success.
*   Persist jobs, attempts, operations, leases, ownership, finished records, and the recovery report in a per-user SQLite database in WAL mode. Pending jobs resume after restart; a job resolves a capable target per attempt across Salad, Vast.ai, or a future hosting adapter; an accepted render is never re-POSTed.
*   Keep the failure taxonomy safe: a request that never reached an instance is safe to reassign, a payload or graph error fails terminal with its reason surfaced, a sent-but-unanswered request is marked interrupted/unknown and requires explicit retry, and a retry of a job whose ephemeral key is gone fails distinctly.
*   Define a machine contract for agents: blocking default with periodic status, TTY progress to stderr, one NDJSON stream ending in exactly one `result` record on every parsed invocation under `--json`, `--quiet`, idempotency keys with duplicate reporting, blocking timeouts that leave the job persisted, a documented exit-code matrix (0 through 9), and a structured error envelope with phase, retryability, side-effect certainty, correlation and job ids, target detail, and hint.
*   Generate a full action catalogue and `--help`/`--help --json` from server metadata, support `--args-file`/`@path`/stdin for large action payloads, provide per-verb option and result schemas, accept kebab-case flags, add `--version`, and define which verbs may auto-start the server, how `server stop` treats live work, and how `doctor` reports health.
*   Make operations observable and auditable: a persisted causal trace across invocation, action, confirmation, job, attempt, target, lease, and timer; a durable per-resource lifecycle record and billing-risk view; a bounded, fail-closed rotated JSONL audit log; a startup recovery report; credential provenance without values; a health snapshot; and admission limits that reject excess work.
*   Migrate safely: server-first rollout with a capability/version handshake and skew exit code, one-time import of legacy `studio-queue.json` records, one-time provider token migration to `~/.config/salad/studio-tokens.json`, a downgrade guard, and an additive-only versioned JSON record schema.

## Non-Goals

*   A separate CLI user profile store, CLI-owned copies of studio profiles, or a separate CLI token store.
*   Persisting provider keys passed on a CLI call, or writing them into the studio token store.
*   A new task-argument action layer for the CLI; the CLI drives the existing actions.
*   Changing the rule that an accepted render is never re-POSTed, or stopping or destroying resources the app did not start.
*   Starting a Salad group in the failed or down state.
*   Automatic re-dispatch of a sent-but-unanswered request.
*   Session hold commands, or general spend and rate caps beyond the lease ceiling and the admission limits in the design.
*   Separate UI and CLI server processes over the same user stores.
*   Docker registry credentials; the ComfyUI image is public.
*   Unattended prompt-improvement or art-quality loops.

## Open Questions

None remain from the brainstorm. The implementation constants that were left for drafting (SQLite filename and tables, audit rotation size, admission limits, and profile option storage) are fixed in the Detailed Implementation Plan.

## Critical User Journeys (CUJs)

### CUJ 1: Another repository runs a render with its own provider keys

*   **Given**: The studio server runs for the current user, and the repository has a named profile and its own provider keys.
*   **When**: It runs `sacli generate --profile <name> ... --keys-file <path>` with `--confirm no` first, then repeats with `--confirm yes` or `--confirm-token`.
*   **Then**: The first call shows the confirmation and exits 3 without side effects; the confirmed call enqueues one durable job using the ephemeral keys, returns its job id, and later `sacli wait` exits with the terminal result and plate path while the stored studio keys remain unchanged.

### CUJ 2: An LLM agent follows a job without parsing prose

*   **Given**: An agent has an action catalogue from `sacli --help --json` and a studio server it can attach to.
*   **When**: It runs a blocking command with `--json`, or `--no-wait` followed by `status` and `wait`.
*   **Then**: Stdout is one NDJSON stream ending in a single `result` record, progress and errors carry typed codes, retryability, side-effect certainty, and ids, and the exit code selects the next step (retry, ask for confirmation, or report failure).

### CUJ 3: A Vast.ai instance disappears during a render

*   **Given**: A pending or running job was assigned to an app-started Vast.ai instance, and Vast.ai shuts that instance down before the request is accepted.
*   **When**: The next attempt finds the target gone.
*   **Then**: A request that never reached an instance is reassigned to any available capable target across Salad, Vast.ai, or another registered adapter; if another target is needed, autostart applies the stored policy and confirm flow; a payload error fails without resubmission; an accepted or sent-but-unanswered request is not auto-re-POSTed and is marked interrupted/unknown for explicit retry.

### CUJ 4: Idle cleanup removes only the app's own paid resources

*   **Given**: The studio server owns an app-started Vast.ai instance and an app-started Salad group, plus a manually started group and one waiting-for-target job.
*   **When**: The 15-minute lease timeout passes with no assigned work on the Vast.ai instance and an empty queue.
*   **Then**: Cleanup destroys the app-started Vast.ai instance through the provider delete call, stops the app-started Salad group, and leaves the manually started group and unrelated resources alone; unknown delete outcomes remain visible and retried, and `status`/`doctor` shows the lease decisions and billing-risk view.

### CUJ 5: Page and CLI share one server

*   **Given**: No studio server is running; a user runs a CLI command from another repository.
*   **When**: The CLI finds no runtime record and starts the server headless, and later the user opens `python -m salad_studio`.
*   **Then**: The page opens against the running server's URL with the static key instead of starting a second server; when the CLI-launched server's queue, owned resources, clients, and idle grace are all empty it exits and releases its lock and runtime record, while a page-launched server stays until stopped.

--------------------------------------------------------------------------------

## Technical Plan (Architecture)

### 1. Ownership and process shape

One studio server process per operating-system user owns every durable store and every mutable runtime structure: the action table, core thread, queue and job state, resource leases, idle timer, confirmation tokens, ephemeral credential scope, runtime record, single-instance lock, and audit. The Angular page and the new CLI are both clients of that process.

```text
  sacli (CLI client) ---- HTTP /api/action, /api/events ----+
  Angular page (browser) -- HTTP /api/action, /api/events --+--> one studio server (per OS user)
                                                                  |
                                                                  +-- Core thread + action table
                                                                  +-- engine: confirm tokens, invocation lock,
                                                                  |   credential scope, correlation ids
                                                                  +-- queue / jobs / targets / leases
                                                                  +-- provider adapters (Salad, Vast.ai, future)
                                                                  +-- SQLite WAL: jobs, attempts, operations,
                                                                  |   leases, ownership, finished rows, recovery
                                                                  +-- JSON stores: profiles, vast, images,
                                                                  |   prompt history/catalog (existing files)
                                                                  +-- studio-tokens.json (moved per user)
                                                                  +-- studio-api-key, runtime record, lock
                                                                  +-- audit JSONL, rotating server log
```

- **CLI client (`sacli`)** is a new client module. It parses verbs and options, speaks the existing HTTP action protocol with the static key header and an invocation header, renders human and NDJSON output, maps outcomes to exit codes, reads secret channels (stdin, file, environment), and for read-only verbs reads the SQLite ledger directly when no server is running.
- **Studio server** keeps its current modules (`web/server.py`, `web/engine.py`, `web/actions.py`, `web/core.py`, `web/services.py`, `web/shell.py`, page controllers) and adds the single-owner pieces: static key, lock and runtime record, channel/correlation/invocation context at the engine boundary, the confirmation and guardrail changes in handlers, the SQLite-backed queue and lease store, provider adapters, and tracing, audit, recovery, and health.
- **Provider adapters** are capability objects for Salad, Vast.ai, and future hosting types. Each adapter answers what it can serve (checkpoints/graph capability), whether a target is available or ready, how to start, rent, stop, or destroy it, and what ownership evidence the provider returns. The queue and lease logic talks to this interface only; Salad's existing `salad_status._group_action` and Vast's existing `vast` helpers stay underneath the adapters.
- **State files.** Existing JSON stores remain for profiles, vast rows, image settings, prompt history, and catalog. Provider tokens move to `~/.config/salad/studio-tokens.json`. Durable queue, operation, and lease state lives in a new per-user SQLite database in WAL mode under `~/.config/salad/` (schema version in a meta table). Audit, server log, runtime record, lock, and API key live in the same user directory. This keeps every file per user on a shared checkout and gives one writer for each file.

The core thread remains the single owner of in-memory state. SQLite writes and the off-core audit writer run behind that ownership boundary; read-only CLI verbs may read the SQLite file without starting a server.

### 2. Server discovery, authentication, and lifecycle

- **Static API key.** `~/.config/salad/studio-api-key` holds the server run token (high-entropy, user-only permissions). First start creates it atomically while holding the per-user lock; later starts read it. `sacli auth` accepts the value from stdin, `--api-key-file`, or environment, writes the file atomically, never takes a plain value on argv, and reports or runs `server restart`. The server reads the key at start; a CLI call that receives an authentication refusal because the running server holds another key exits with code 6 and names `server restart`.
- **Single-instance lock and runtime record.** The server takes an OS-level lock keyed to the user's store root, writes a runtime record (port, pid, version, schema version, log path, launched-by `ui` or `cli`, no token), and removes it on clean stop. Every server start checks the lock; a second server refuses instead of binding. `python -m salad_studio` checks the runtime record and lock: if a server owns the stores it opens the page against that server's URL with the static key; if none runs it starts one as today. A CLI call attaches to the running server or starts the same server headless (no page build, no browser) and records it as CLI-launched. Ports are per-user chosen or ephemeral and recorded; write access to the runtime record and key file is serialized by the lock.
- **Channels and identity.** Every action request carries `channel=ui|cli` plus an invocation id and correlation id. The engine returns the correlation id and server version/schema in the reply. A capability/version handshake runs before the first mutating call; an incompatible CLI/server pair exits with code 7. Authentication failure maps to exit 6; no listener or spawn failure maps to 4; a listener that is not a studio server is reported as unreachable, not silently used.
- **Lifecycle verbs.** `server start`, `server restart`, `server status`, `server stop`, and `doctor` are explicit CLI verbs. Mutating verbs may auto-start the server; `status`, `wait`, `queue list`, `server status`, and `doctor` never spawn one. `server stop` refuses while live jobs or owned resources exist and prints them, unless `--drain` or `--force` is given; `--force` warns about owned resources and leaves lease records for the next start. `doctor` is read-only and exits 0 healthy or 9 unhealthy. A CLI-launched server exits when the queue is empty, no owned resource remains, no page or event-stream client is connected, and a server idle grace (one default idle timeout) passes with no request; a page-launched server stays until stopped, and the CLI never stops it. The pre-lock start of a legacy studio process is detected from the runtime record/lock and reported as a warning before upgrade.

### 3. Action table, confirmation, and server-side guardrails

- **Action metadata and catalogue.** The registry (`web/actions.py` and controllers) gains declarative metadata per action: summary, required and optional argument fields with type, default, and description, confirmation requirement, async behavior, and stable result projection. The server serves this as a catalogue used by `--help --json` and the CLI. Existing actions keep their names and payloads; `call` exposes the same table. New server actions are limited to capabilities that must be shared by page and CLI: a Salad start action for a stopped group, the Vast delete call, and identity/health reads. No per-action task-argument layer is added for the CLI.
- **Confirmation protocol.** The existing confirm token remains the only consent mechanism: call an action with `confirmed=False`, receive a `confirm` effect containing token, title, body, and resolved target/price fields, then post `{"confirm": token}` to run it with `confirmed=True`.
  - Every handler that spends, provisions, destroys, or changes cloud config checks `ctx.confirmed` before its side-effectful work. `config.replace_destroyed` and `config.apply_policy` gain the existing confirm branch; existing gated handlers stay.
  - When issuing a token, the handler resolves and binds the arguments the confirmed run needs: offer id, GPU, price, ceiling, and image for rent/replace; criteria, row key, image, and chosen offer for `replace_destroyed`; gateway and policy snapshot for `apply_policy`; bound ids for history/LoRA/Vast removals; gateway for reallocate. The confirmed branch reads those payload arguments and does not read mutable controller selection. The existing handler checks run as before; no extra re-validation step is added.
  - The confirm effect is the preview: title/body names the target, offer, GPU, `$/hr`, and stored ceiling; it also carries structured fields for JSON output.
- **Autostart guardrails live in the server actions.** The shared rent/replace/start path in the action handlers, not the CLI, enforces: stored `replace.enabled` required; stored `gpu_names` and `max_price` used (the page's criteria builder stops using controller defaults/in-memory GPU text); a per-call ceiling may lower but not raise the stored price; single-flight per target; create-intent record written before the provider call; timeout reconciliation by listing provider resources before any retry; lease and ownership record creation; stored provider keys only for Vast rental. `sacli call config.rent_offer` and `sacli call config.replace_destroyed` therefore pass the same guards as the autostart verb. Enabling the stored policy uses the same confirm flow.
- **Typed terminal outcome.** A classifier maps handler results and effects into the terminal outcome (`success`, `refused`, `failed`, `confirmation_required`, `pending`, `interrupted/unknown`) using `errorDetail`, dialog/note refusals that arrive with `ok: true` and HTTP 200, and job state. CLI exit codes and JSON errors derive from this classification, never from `ok` alone.
- **CLI confirm option.** `--confirm no|yes|all` plus `--confirm-token <token>`, per call and never persisted. `no` (default) prints the confirmation result and exits 3 only after proving zero side effects (validation and confirmation collection happen before mutation; compound verbs restore state if they stop). `yes` prints the confirmation text and bound target, then redeems the fresh token. `all` prints every confirmation text and target before redeeming each. `--confirm-token` redeems a token returned by an earlier exit-3 result so what was shown is what executes. No interactive TTY prompt is used; help states that `no` exits 3 and a prompt option may be added later.

### 4. Invocation lock and shared state

- The CLI sends `X-Studio-Invocation: <id>` on every call belonging to a compound mutating verb (`generate`, `import convert`, and other sequences). The engine keeps a FIFO mutex over mutating actions keyed by invocation id, held from the first mutating call until the invocation ends, pauses for confirmation, fails, or its short TTL expires. Other CLI invocations and untagged UI actions contend for the same lock; read-only actions do not.
- While holding the lock, the server snapshots shared state the sequence touches (active profile, form values, editor JSON, controller selections). On failure, confirmation pause, or after the request is durably enqueued, it restores the snapshot so a CLI verb cannot leave the page's state changed or half-changed. The queued job carries its own resolved profile/request and checksum, so restoration does not lose the work.
- Each named verb has a documented option set, the shared-state mutations it performs, its result fields, and its partial-failure behavior. Concurrent `generate` invocations serialize on the lock rather than interleaving.

### 5. Ephemeral credentials and secret channels

- **Input channels.** The static studio key and provider keys never appear as plain CLI value flags. `sacli auth` reads stdin, `--api-key-file`, or environment. Provider overrides for `salad`, `huggingface`, `civitai`, `deepseek`, and `vast` use `--keys-file <path>` (JSON map), `--keys-stdin`, or environment variables, with an explicit no-key sentinel (empty value or JSON null/`""`); unset kinds fall through to the existing chain (`studio-tokens.json`, `~/.config` provider files, `DEEPSEEK_API_KEY`).
- **Server credential scope.** Keys travel in a separate request credential field, never in action `args`. The engine turns them into a memory-only scope object bound to the action invocation, any confirmation it redeems, and any job it queues. Contract: `tokens.read_token(kind, scope)` (or an equivalent context variable) resolves `scope override → existing chain`; provider modules and controllers stop calling the global reader directly. A scope lives on the core thread's memory, drops when its last bound work turns terminal or on server restart, and returns a distinct "caller key no longer available" failure for a later retry unless the retry supplies the key again.
- **Redaction and exclusion.** Live ephemeral values join the redaction set on registration (not through the token-file mtime cache), and usage-error output is redacted too. Scopes never enter replies, state, effects, SSE frames, logs, checksums, SQLite rows, or the audit file. `request_checksum` and idempotency keys are computed from a secret-free canonical request. Credential provenance records kind, source (`override`, store, default file, environment, none), keyed fingerprint, and server key generation without storing values.
- **Vast rental.** Vast creates an instance with `HF_TOKEN` and `CIVITAI_API_TOKEN` in its environment for the instance lifetime, so that path uses stored keys only; the confirm effect says so and ignores ephemeral overrides for that operation.

### 6. Queue, targets, failover, and SQLite persistence

- **SQLite store.** A per-user SQLite database in WAL mode under `~/.config/salad/` owns the durable job state with typed records and one shared integer/operation id space:
  - `operations` / `jobs` — id, kind, parent id, state, request `history_key` and checksum, profile, line, state, attempts count, timestamps, origin/channel, invocation id, correlation id, target/resource id, result path, error fields, idempotency key, retention timestamp.
  - `attempts` — job id, attempt number, target/resource id, start/end time, failure class and reason, provider status, request id.
  - `resources` / `leases` — provider, resource id, profile/line, endpoint/gateway, ownership provenance (`started_by_app`, origin), timeout, last active, deadlines, lifecycle state, provisioning evidence, destroy outcome state and retry time.
  - `meta` — schema version and counters; `idempotency` — key to operation id; `recovery_reports`.
  Receipts are small; the request body is referenced by `history_key` in prompt history, never copied into the database. Terminal rows are pruned after the finished retention window; non-terminal rows stay until terminal, with bounded compaction and a documented maximum size. A failed write is returned as an action error, not a logged warning.
- **Job states and target resolution.** A job holds `queued`, `waiting_for_target`, `running`, `accepted`, `succeeded`, `failed`, `cancelled`, or `interrupted/unknown`. Each attempt asks a target resolver over the provider adapters for a resource that can serve the request's checkpoint/graph and is available or can be started under authorization. Jobs serialize per profile line and profile line is keyed to the request's routing target; a job may move to any suitable profile/resource across providers on retry or after target loss. A job waiting for a target has no assignment, marks no resource busy, and fails as retryable after the 30-minute default wait (CLI-overridable). Pending never-submitted jobs reload from SQLite on server start and resume in order.
- **Failure taxonomy.** A transport failure before reaching the instance (no endpoint, connection refused, DNS/TLS, gateway not running) is `no contact`; nothing rendered and the job can be reassigned. A reachable instance that answers an error (4xx, validation, payload/graph/weight problem) is terminal `failed` with its reason surfaced for diagnosis and is never auto-resubmitted. An accepted render is terminal; any failure after acceptance is never re-POSTed. A request sent with no response (504/524, connection reset after send) is `interrupted/unknown` and requires explicit retry; on the plain ComfyUI 8188 path the existing prompt id is checked against `/history` first. The existing busy-code retry loop remains for a reachable-but-not-ready target.
- **Restart reconciliation.** Startup reconciles create intents against provider listings, retries pending deletes with backoff, resumes pending jobs, marks submitted-without-answer jobs interrupted/unknown, and writes a durable recovery report (incarnation, schema versions, salvaged/dropped rows, resumed/interrupted jobs, reconciled intents, pending delete retries, leases whose downtime was excluded or expired, duration) shown in `status`, `doctor`, and the startup log. Downtime is not counted as idleness: live leases set `last_active_at = max(stored, now)`.

### 7. Resource leases, autostart, and idle cleanup

- Every app-started resource has a lease record with provider, resource id/contract or group gateway, profile, endpoint, `started_by_app`, origin, `timeout_s`, `last_active_at`, `idle_deadline`, absolute `expires_at`, `state`, `provisioned_at`, and lifecycle evidence.
- A resource is busy only when a non-terminal job is assigned to it or an active provider operation (start, rent, readiness wait, stop, destroy) is running on it. Unassigned `waiting_for_target` jobs never hold a resource busier. Idle cleanup evaluates each lease independently; the global queue-empty condition is used only for CLI-launched server self-exit.
- Defaults: idle timeout 15 minutes for all app-started resources; a per-call `--idle` applies only to leases that call starts or adopts and is stored on those leases; target-less waiting maximum 30 minutes (CLI-overridable); absolute lease ceiling 2 hours (`0` disables; CLI/profile overridable) that cleanup honors even if a stale job reference remains. Vast destruction discards the instance disk and downloaded models; `--idle` remains the escape hatch and session hold stays deferred.
- On expiry: an app-started Salad group is stopped through the existing control-plane stop call; an app-started Vast.ai instance is destroyed through a new Vast API delete call. Only confirmed provider success marks a row destroyed. Unknown or deferred delete outcomes stay visible, retry with backoff and a retry cap, and remain in the billing-risk view. Instances started by hand are never stopped or destroyed.
- Legacy `studio-queue.json` container rows import once as `legacy` leases with the effective default timeout and startup grace; finished rows import as history only. `DEFAULT_IDLE_STOP_S` and the shipped metadata become 900; a user metadata value still at the old shipped 3600 migrates to 900 unless marked explicit.
- Autostart is an opt-in CLI flag and profile setting. For a stopped Salad group the shared server start action runs; a failed or down group stays refused. For a missing or destroyed Vast.ai profile target the server action uses the stored `replace` policy (must be enabled), stored GPU list and max price, single-flight per target, a recorded create intent before the provider call, timeout reconciliation, and stored keys only. The existing confirm effect previews offer, GPU, `$/hr`, and ceiling before the spend.
- `status`, `doctor`, and autostart output show each lease's timeout, last active, deadlines, pause reason, and provider evidence. Idle decisions and skips are logged and audited.

### 8. Output, verbs, help, and error contract

- **Verbs.** `sacli call <page>.<action> --args <json>` (or `--args-file`, `@path`, stdin) covers the action table; `--args` is the action's argument object. Named verbs: `generate`, `queue list|cancel|retry`, `status`, `wait`, `validate` (editor/request validation), `import convert`, `check` (provider/key checks), `profile list`, `server start|restart|status|stop|doctor`, and `auth` (set/show the static API key). Flags are kebab-case; `--version` prints CLI, server, and schema versions. `status` reports job status; `server status` reports process status.
- **Help and catalogue.** `--help` lists verbs, options, key precedence, confirmation rule, and the exit-code matrix. `--help --json` returns the same structured data plus the full action catalogue from server metadata (name, summary, required/optional fields, types, defaults, descriptions, confirmation requirement, async behavior, result fields). `call` accepts large JSON through `--args-file`/`@path`/stdin.
- **Output streams.** Blocking is the default. Human mode writes the final result to stdout and periodic status to stderr every 2 seconds when attached to a TTY, showing queue position, wait reason, container state, readiness, and elapsed time; `--quiet` suppresses progress; non-TTY emits no periodic progress unless `--progress`. `--json` writes one NDJSON stream to stdout of typed records (`status`, `event`, `result`) with a schema version on each record, change-only events with a minimum interval, and exactly one terminal `result` record on every parsed invocation including exits 2–9; stderr is fatal diagnostics only. `--quiet` never suppresses the result record.
- **Exit codes.** 0 success; 1 action failed or refused; 2 usage error; 3 confirmation required; 4 cannot reach or start the studio server; 5 job interrupted/unknown; 6 authentication/key mismatch (running server holds another key); 7 CLI/server version or capability skew; 8 blocking wait timeout (job persists); 9 doctor recovery unhealthy. `status` exits 0 on a successful query carrying job state; `wait` exits with the terminal job outcome; duplicate submission is success returning the original id with `duplicate: true`; doctor exits 0 healthy or 9 unhealthy.
- **Structured errors.** Every error record carries code/kind, failed phase, retryable flag, side-effect certainty (`none`, `possible`, `accepted`), correlation/job/operation ids, target and provider detail, hint, and versions on skew; messages include the server's `errorDetail.kind`.
- **Idempotency and timeout.** Submit verbs accept `--idempotency-key` (auto-generated per invocation, reusable after a timeout); a duplicate returns the original id and `duplicate: true`. A blocking verb accepts `--timeout`; on expiry the job remains persisted and the CLI exits 8 printing its id and state. Progress and status name the blocking reason: phase, wait reason and detail, blocking job or resource, last progress time, next retry time, target/provider, last redacted error, and stall age.
- **Read-only behavior and stop rules.** `status`, `wait`, `queue list`, `server status`, and `doctor` never spawn a server; when no server runs they read the SQLite ledger or runtime record read-only. `server stop` refuses while live jobs or owned resources exist and lists them, unless `--drain` or `--force` is given.

### 9. Observability, audit, and admission limits

- **Causal trace.** Every invocation, action, confirmation, job, attempt, target, lease, timer evaluation, and provider call carries a trace context: correlation id, invocation id, job/operation id, attempt id, parent/causal id, server incarnation, channel, target/resource id, and provider contract/instance id where available. The context is persisted with non-terminal jobs and leases and appears in replies, errors, logs, events, audit rows, and SQLite, filterable by correlation, job, or resource in `status`/`doctor`/diagnostic reads.
- **Resource lifecycle and billing risk.** Each resource has a durable lifecycle record (desired state, observed state, ownership evidence, expiry, last decision and reason, next retry, provider response evidence, state transitions). Timer evaluations, including deliberate skips, are audited. `status`, `doctor`, and CLI results expose a billing-risk view of active owned resources, unknown ownership, unconfirmed deletes, and stale leases; unknown is never shown as complete.
- **Audit log.** Append-only rotated JSONL at `~/.config/salad/studio-audit.jsonl` with a single writer (the studio server), unique sequence and event id, bounded rotation size and file count, redaction before write, pure read actions excluded or coalesced, an off-core bounded writer, and a defined failure policy: spending or destructive actions fail closed or return `audit_degraded` when the append cannot be guaranteed. Each row carries ISO 8601 timestamp with offset, sequence, correlation id, invocation id, channel (`ui`/`cli`/`timer`), action, target, redacted argument digest, confirmation text and mechanism, outcome, and duration. Server log lines carry dates and offsets. The headless server writes a rotating log under `~/.config/salad/` whose path is in the runtime record and `doctor`; log/audit health is reported there.
- **Credential and auth diagnostics.** Provenance records kind, source, keyed fingerprint, and running server key generation; bounded authentication failures and stale-key mismatches are audited. `doctor` compares on-disk and running key fingerprints, performs a read-only authenticated probe, shows server kind, port, process id, version, started-by, uptime, log path, and owned resources, and gives remediation; key values are never logged or printed.
- **Health snapshot and admission.** Cheap in-memory counters and timestamps expose core-loop lag and maximum queue wait, last successful timer tick, busy conflicts, SSE subscriber count and drops, SQLite write errors and duration, and provider call counts/latency/status, with named stale/stalled thresholds. Admission limits reject excess work with a documented outcome (defaults in draft: 64 pending jobs per profile line, 256 non-terminal jobs server-wide, 4 concurrent renders, and a per-origin mutation rate limit). Readiness and container state come from a TTL-cached single-flight provider probe, not a provider call per poll; status and wait are SQLite reads, not page-state rebuilds.

### 10. Migration, rollout, and rollback

- Rollout is server-first: static key, lock/runtime record, action metadata/confirm changes, guardrails, credential scope, SQLite queue and leases, Vast delete/ownership, trace/audit/recovery, and health ship before the CLI depends on them. A capability/version handshake runs before that dependency is exercised; incompatible skew exits 7.
- The SQLite schema version lives in a meta table. Migrations are explicit and logged in the durable startup recovery report; legacy `studio-queue.json` rows import once as history and legacy leases and are not rewritten in place. Provider tokens migrate once from the repo file to `~/.config/salad/studio-tokens.json`: the new store wins, cleared slots are not re-seeded, a marker prevents re-reading the repo copy, and nothing copies between OS users on a shared checkout. New profile-level fields use `policy` or SQLite settings so an old writer that serializes `SaladProfile` cannot strip them.
- A downgrade guard refuses to run an older writer while non-terminal jobs or leases exist. Rollback instructions require listing, stopping, or handing over owned resources first, and keeping lease records so nothing is orphaned. JSON records carry a schema version and change additively; unknown record kinds are ignored.
- Startup recovery acts before serving actions: it reconciles created intents, retries pending deletes, resumes pending jobs, marks sent-unanswered jobs interrupted/unknown, applies startup grace to live leases, and writes the recovery report users and agents can read.

--------------------------------------------------------------------------------

## Alternatives Considered

### Alternative A: Separate CLI user profile store with import from `studio-profiles.json`

*   **Pros**: A CLI-owned settings file could hold connection details and render defaults independently of the studio's layout, and importing from `studio-profiles.json` could bootstrap it.
*   **Cons**: It duplicates profile and token state, creates two answers for gateway, image, and settings, and needs synchronization whenever either side changes.
*   **Reason for Rejection**: Rejected by author: the CLI can use `studio-profiles.json` and the existing stores directly through the studio server, so a second profile store would drift and add split-brain rules.

### Alternative B: Persist provider keys passed on the CLI (or overwrite `studio-tokens.json` slots)

*   **Pros**: A key supplied once would remain available to later calls and queued jobs without re-entry, and the existing token store already handles saving.
*   **Cons**: Passing a key would silently change the account used by the page and other callers; retries would inherit authority after the caller's intent expired; stored keys create a larger secret-at-rest surface.
*   **Reason for Rejection**: Rejected by author: passed keys are ephemeral to the call and its jobs; the studio token store is not modified by CLI overrides, and unset kinds fall through to the existing resolution chain.

### Alternative C: Store provider keys in a CLI profile

*   **Pros**: A single file could hold all provider keys for command-line use.
*   **Cons**: It adds another secret store, duplicates the studio Tokens page, and bypasses the existing seeding and precedence chain.
*   **Reason for Rejection**: Rejected by author: keys resolve through the existing chain when not supplied, and CLI-side key storage is not added.

### Alternative D: Caller-supplied persisted run token and `auth` store (original decision)

*   **Pros**: A caller could supply the port and token on each call or store it once with `auth`, and the server could start with a known token.
*   **Cons**: The token would be a long-lived master credential on disk and may appear in process listings or shell history; first-run creation races and rotation mismatches are possible.
*   **Reason for Rejection**: Replaced during ideation: the API key becomes a static stored key at `~/.config/salad/studio-api-key`, read by both server and CLI, changed only by explicit configuration change through safe input channels.

### Alternative E: Server-minted token with a rendezvous file (reviewer suggestion)

*   **Pros**: The server keeps minting its own per-run token, and the CLI reads a runtime file to discover it; no caller-supplied password is needed.
*   **Cons**: The key changes on each server start, so callers cannot rely on a stable stored value unless they always read the rendezvous record.
*   **Reason for Rejection**: Not chosen: the author wants a static, controllable, readable, stored key that the CLI and other tools can rely on across restarts.

### Alternative F: Docker registry key slot

*   **Pros**: A private container image could be pulled with a stored registry credential.
*   **Cons**: It adds a token kind and secret handling for a case this pipeline does not have.
*   **Reason for Rejection**: Dropped by author: the ComfyUI image is public and needs no registry credential.

### Alternative G: Profile-level autostart authorizing other spending actions

*   **Pros**: Once a profile opts into autostart, fewer per-call confirmation flags would be needed.
*   **Cons**: A profile setting would become a standing grant for unrelated rents, replacements, and deletions; accidental or agent-driven spend could happen with no per-action check.
*   **Reason for Rejection**: Rejected by author: autostart authorizes only bringing up that profile's own target; other spending and deletion require the server confirm flow.

### Alternative H: `--yes` boolean flag

*   **Pros**: A simple yes flag is familiar from scriptable command-line tools.
*   **Cons**: It cannot distinguish accepting the single planned confirmation from accepting every prompt an invocation encounters, and it invites sticky approval.
*   **Reason for Rejection**: Replaced by author with `--confirm yes|no|all` (plus `--confirm-token` for a previously issued token), per-call only and never persisted.

### Alternative I: Server-side plan/risk-tier layer and re-validating in the confirmed branch

*   **Pros**: A read-only plan endpoint and central risk metadata would make previews uniform and could re-check prices or targets at redemption time.
*   **Cons**: It adds a new protocol and registry metadata layer when the server already has single-use confirm tokens bound to action arguments.
*   **Reason for Rejection**: Not adopted: the existing confirm flow is kept, the two ungated handlers are gated with its confirm effect, bound target arguments are used when confirmed, the confirm effect itself carries the offer/GPU/price preview, and no plan endpoint or extra re-validation step is added.

### Alternative J: Additive explicit-argument task action layer for the CLI

*   **Pros**: Each CLI verb could call one new action carrying profile, options, and target ids, removing UI-state sequencing and races.
*   **Cons**: It duplicates the action table, adds a second API surface to maintain, and still needs the existing handlers' behavior underneath.
*   **Reason for Rejection**: Rejected by author: the CLI must use the existing action mechanisms; concurrency is handled with a per-invocation lock and state snapshot instead.

### Alternative K: Separate UI and CLI server processes per user with a warning

*   **Pros**: Each front end has its own lifetime and memory, and the CLI can exit without touching the page server.
*   **Cons**: Two processes write whole-file JSON stores with process-local locks, run two queues and two idle timers, hold separate confirmation tables and credential scopes, and can rent or destroy against each other's work. A warning cannot serve as a concurrency boundary.
*   **Reason for Rejection**: Rejected after the second fresh review: replaced by one shared per-user server that both the CLI and the page use. A per-user store-keeper with stateless frontends was also considered and recorded as heavier than needed.

### Alternative L: Keep the existing one-hour idle default and Salad-only stop

*   **Pros**: No metadata migration, no Vast delete API, no ownership schema change, and no new destruction path.
*   **Cons**: Vast.ai instances have no automated cleanup and can bill indefinitely; the one-hour default and global queue-empty clock keep unused instances alive; there is no way to tune idle time per call.
*   **Reason for Rejection**: Replaced: 15-minute default for all app-started resources, CLI-configurable per call, per-resource lease clock, and Vast destruction with confirmed-only destroyed marking.

### Alternative M: Mirror all actions as 60 hand-written verbs

*   **Pros**: Each action would have a tailored command and help text.
*   **Cons**: Maintaining two contracts for about 60 actions would drift on every change and would duplicate the action table in the CLI.
*   **Reason for Rejection**: Replaced by the generic `call` verb for full coverage plus a small named set for common flows, with help and the action catalogue generated from server metadata.

### Alternative N: Extending `studio-queue.json` and the existing JSON stores in place for durable state

*   **Pros**: Reuses existing file paths and loaders; no new storage engine or schema.
*   **Cons**: Existing whole-file read-modify-write loaders strip unknown fields on save, so old writers erase jobs, leases, and ownership; write amplification rewrites everything on each state change; old id counters collide; two processes can lose updates.
*   **Reason for Rejection**: Rejected: replaced by a per-user SQLite WAL database for jobs, attempts, operations, leases, ownership, finished records, and the recovery report, with legacy JSON imported once and new versioned schema checks.

### Alternative O: Deferring Vast destruction and provider-agnostic failover out of v1

*   **Pros**: Avoids the new Vast delete call, Vast ownership schema, resource state machine, and cross-provider target resolver in the first version.
*   **Cons**: Leaves paid Vast instances without automatic cleanup and leaves jobs failing against dead endpoints instead of moving to any capable instance.
*   **Reason for Rejection**: Rejected by author: both Vast destruction and provider-agnostic failover stay in v1 as decided.

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Security and privacy**: API key and provider keys never appear as plain value flags on argv, in replies, events, logs, audit rows, SQLite rows, or checksums. The static key file and runtime record use user-only permissions. Secret input channels are file, stdin, or environment. Spending and destructive handlers require server-issued confirm tokens bound to resolved target arguments. Confirmed target ids cannot be redirected by later selection changes.
*   **Performance and resource use**: `status`, `wait`, `queue list`, `server status`, and `doctor` read SQLite or runtime records without rebuilding page state or spawning a server. Readiness and container state use a TTL-cached single-flight provider probe. NDJSON progress is change-only with a minimum interval and bounded fields. Admission limits bound pending work (64 per profile line, 256 non-terminal server-wide, 4 concurrent renders, 120 mutating actions per minute per origin). The audit writer and server log are bounded and rotated.
*   **Reliability and cost control**: Accepted renders are never re-POSTed. Per-resource leases govern idle cleanup independently; unassigned waiting jobs cannot pin resources. Destroy marks a row destroyed only on confirmed provider success and retries unknown outcomes with backoff and a cap. Durable jobs resume after restart; startup reconciliation never treats downtime as idleness.
*   **Rollout and rollback**: Server-first staging with capability/version handshake and exit code 7 on skew. SQLite schema versions and migrations are logged in the recovery report. Legacy queue records and tokens import once with markers. A downgrade guard refuses old writers while non-terminal jobs or leases exist, and rollback instructions list or hand over owned resources first.

--------------------------------------------------------------------------------

### Additional Resources

*   `concepts_brief.md` — finalized brainstorm brief and decision record.
*   `salad_studio/README.md` — server, stores, queue, and page manual.
*   `docs/workflow/23-salad-container-group-deployment.md` — Salad container group and Vast.ai deployment reference.
*   `docs/workflow/21-klein-image-handoff.md` — Klein prefetch and image handoff reference.
*   `tests/_studio.py` — the existing temporary-studio harness used as the base for CLI integration tests.

### Future Improvements

*   **Session hold for multi-step workflows**: a bounded hold/renew/release command on a resource lease so an agent can keep one warm instance between steps without disabling idle cleanup.
*   **Spend metering and budgets**: record rental and destroy cost evidence per profile/origin and enforce configurable budgets beyond the admission limits.
*   **Prompt and quality loops**: optional workflows where a model critiques a generated plate, proposes prompt corrections, and re-renders under explicit limits; kept out of this CLI scope.
*   **Additional provider adapters**: new hosting types implementing the target adapter interface without queue conditionals.
*   **Interactive confirmation prompt**: an optional TTY prompt mode alongside the default exit-3 confirmation flow.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

### Target Files to Create/Modify

This plan adds no third-party dependencies. SQLite uses the standard-library `sqlite3` module; HTTP and subprocess control use existing standard-library modules. Paths below are relative to the repository root `salad-studio/`.

#### 1. `sacli.py` (Create)

*   **Type / Scope**: Root CLI launcher.
*   **Proposed Changes**: Bind store modules and `sys.path` the same way `run_salad_studio.py` does, then call `salad_studio.cli.main()`. This is the command other repositories invoke; `python -m salad_studio.cli` remains the module entry point for tests.

#### 2. `salad_studio/cli.py` (Create)

*   **Type / Scope**: CLI entry, verb table, argument parser, request planning.
*   **Proposed Changes**: Implement `main(argv)` and the verb definitions: `call`, `generate`, `queue list|cancel|retry`, `status`, `wait`, `validate`, `import convert`, `check`, `profile list`, `server start|restart|status|stop|doctor`, `auth`, plus `--version` and `--help`/`--help --json`. Parse kebab-case options, `--args`/`--args-file`/`@path`/stdin, `--confirm yes|no|all`, `--confirm-token`, `--idempotency-key`, `--timeout`, `--no-wait`, `--quiet`, `--progress`, `--json`, `--idle`, `--autostart`/`--no-autostart`, `--max-price`, `--api-key-file`, `--keys-file`, `--keys-stdin`. Implement secret input from stdin/file/environment with no plain value flags; define the no-key sentinel. Run confirmation preflight and zero-side-effect ordering for compound verbs, validate option combinations as usage errors, and dispatch to `cli_client` and `cli_format`. It holds no action risk list.

#### 3. `salad_studio/cli_client.py` (Create)

*   **Type / Scope**: CLI HTTP/SSE client, server discovery, server lifecycle, read-only ledger reads.
*   **Proposed Changes**: Implement the authenticated action caller (`POST /api/action` with `X-Studio-Token`, `X-Studio-Channel: cli`, `X-Studio-Invocation`, and a top-level credentials map), event-stream subscription for progress, and polling fallback. Read the runtime record and lock to attach to a running server; when absent, acquire the spawn lock, run the server headless with `python -m salad_studio --headless --port <port>` and `launched_by=cli`, wait for a bounded readiness probe, and re-probe/attach on bind conflict. Implement server control calls for `server start|restart|status|stop|doctor`, mapping auth mismatch to exit 6, skew to 7, unreachable/spawn failure to 4, and timeout to 8. For `status`, `wait`, `queue list`, `server status`, and `doctor` when no server runs, open the SQLite database or runtime files read-only without spawning a server.

#### 4. `salad_studio/cli_format.py` (Create)

*   **Type / Scope**: Output writer, progress, help and error rendering, exit-code mapping.
*   **Proposed Changes**: Implement human output (final result on stdout, 2-second progress on stderr only when attached to a TTY; `--quiet` suppresses progress; `--progress` enables non-TTY progress) and the NDJSON writer (`status`, `event`, `result` records with a schema version; change-only events with a minimum interval; exactly one terminal `result` record on every parsed invocation including exits 2–9; stderr fatal only). Render the confirmation-required record with action, bound target, text, token, and price; render structured errors with code/kind, phase, retryable, side-effect certainty, ids, detail, and hint; redact secret values from all messages including usage errors. Render `--help`, `--help --json`, `--version`, and the per-verb option/result tables; map typed outcomes to the 0–9 exit-code matrix.

#### 5. `salad_studio/web/runtime.py` (Create)

*   **Type / Scope**: Per-user server runtime, static key, lock, version and capability constants.
*   **Proposed Changes**: Define canonical paths under `~/.config/salad/`: `studio-api-key`, `studio-runtime.json`, `studio-server.lock`, `studio-server.log`, `studio-state.sqlite3`, `studio-audit.jsonl`, and `studio-tokens.json`. Implement an OS-level single-instance lock keyed to the user store root (acquire, release, stale-owner detection), atomic runtime record read/write/remove with port, pid, version, schema version, log path, launched-by, and start time (never the token), atomic exclusive creation and rotation of the API key with user-only permissions (Windows ACL restricted to the current user), key fingerprint/generation, and server capability/version constants used by the CLI/server handshake.

#### 6. `salad_studio/web/action_catalog.py` (Create)

*   **Type / Scope**: Declarative action metadata and catalogue builder.
*   **Proposed Changes**: Define `ActionSpec` records for every registered action: name/page, summary, required and optional fields with type/default/description, confirmation requirement, async behavior, result projection fields, and whether it mutates shared UI state. Populate specs beside handler registration in controllers and page modules. Build the catalogue JSON returned by `--help --json` and used by `call` validation hints. Add a completeness check that every registered action has a spec and every spending/destructive handler declares confirmation.

#### 7. `salad_studio/web/pages/server.py` (Create)

*   **Type / Scope**: Server control controller (page `server`).
*   **Proposed Changes**: Register `server.identity` (server version, schema version, pid, capabilities, channel support), `server.status` (health snapshot, lease/resource summary, audit health, runtime info), and `server.shutdown` (graceful stop after reply, accepting `drain` or `force`, refusing with live job/owned resource list unless forced). Expose no visible UI page; register the controller in `web/pages/__init__.py`. Wire shutdown to the studio's stop path on the core thread.

#### 8. `salad_studio/web/invocations.py` (Create)

*   **Type / Scope**: Per-invocation FIFO lock and shared-state snapshot/restore.
*   **Proposed Changes**: Implement a mutex keyed by invocation id with FIFO ordering, TTL release, and contention from other invocations and untagged UI actions. Provide snapshot/restore hooks for the shared fields a compound verb touches: active profile, form values, editor JSON, and controller selections. Release on sequence end, confirmation pause, failure, or TTL; restore the snapshot on failure, confirmation pause, and after durable enqueue. Track the active invocation for trace context and health.

#### 9. `salad_studio/web/outcomes.py` (Create)

*   **Type / Scope**: Typed terminal outcome classifier and error envelope.
*   **Proposed Changes**: Classify action replies, effects, dialog/note refusals returned with `ok: true`, confirm effects, and job states into `success`, `refused`, `failed`, `confirmation_required`, `pending`, and `interrupted/unknown`. Build the structured error envelope with code/kind, failed phase, retryable flag, side-effect certainty (`none`, `possible`, `accepted`), correlation/job/operation ids, target and provider detail, hint, and versions on skew. Map outcomes to exit codes 0–9 for the CLI and structured replies for the server.

#### 10. `salad_studio/web/health.py` (Create)

*   **Type / Scope**: Cheap in-memory health snapshot.
*   **Proposed Changes**: Maintain counters and timestamps for core-loop lag and maximum queue wait, last successful timer tick, busy conflicts, SSE subscriber count and dropped events, SQLite write errors and duration, and provider call counts/latency/status. Expose a `snapshot()` with named stale/stalled thresholds and wire increments at core, services, events, state database, and provider adapter call sites.

#### 11. `salad_studio/state_db.py` (Create)

*   **Type / Scope**: Per-user SQLite WAL database, migrations, typed repositories.
*   **Proposed Changes**: Implement connection setup (WAL, busy timeout, foreign keys), schema version in `meta`, and tables for `operations`, `jobs`, `attempts`, `resources`/leases, `idempotency`, and `recovery_reports`. Define columns for ids, parent/operation links, history key and checksum, profile/line, state, attempts, timestamps, origin/channel, invocation/correlation ids, target/provider ids, result path, error/outcome JSON, idempotency key, retention time, waiting start/deadline, lease fields, destroy state/retry time, and lifecycle/provider evidence. Provide a shared id space, create/update/query methods, idempotency lookup, finished retention pruning with compaction and size bounds, recovery report persistence, and read-only query methods for CLI `status`/`wait`/`queue list`. Raise a typed storage error on write failure so actions report it instead of logging a warning. Never store secrets or large request bodies; store `history_key` and checksum only.

#### 12. `salad_studio/provider_adapters.py` (Create)

*   **Type / Scope**: Capability-based target adapters for Salad, Vast.ai, and future hostings.
*   **Proposed Changes**: Define a `TargetAdapter` interface: provider kind, checkpoint/graph capability match against profiles/rows, availability and readiness probe, ensure/start or rent under policy, stop, destroy, ownership evidence, and provider identifiers for traces. Implement `SaladAdapter` over `salad_status` (including the new start call, failed-group refusal, existing stop) and `VastAdapter` over `vast` (fetch/reconcile, rent/replace, new destroy call, stored-key-only rental environment). Keep an adapter registry so future hostings register without queue conditionals. Adapters accept a credential resolver/scope and never read token files directly.

#### 13. `salad_studio/resource_leases.py` (Create)

*   **Type / Scope**: Durable resource leases, busy predicate, idle cleanup, autostart orchestration.
*   **Proposed Changes**: Implement the `ResourceLease` record and repository over `state_db`: lease creation on start/adopt/rent, single-flight per target key, create-intent recording before provider calls, timeout reconciliation via adapter listing, per-resource busy predicate from assigned non-terminal jobs and active operations, idle evaluation using each lease's timeout and deadlines, startup grace (`last_active_at = max(stored, now)`), absolute ceiling, destroy outcome state machine with backoff/retry cap and confirmed-only destroyed marking, legacy `studio-queue.json` import as `legacy` leases, and server-exit eligibility (queue empty, no owned resources, no clients, idle grace). Provide billing-risk and lease visibility snapshots for status/doctor and audit timer decisions including skips.

#### 14. `salad_studio/credential_scope.py` (Create)

*   **Type / Scope**: Memory-only per-call credential scope and provenance.
*   **Proposed Changes**: Implement a core-thread-owned registry of scope ids to key maps, bound action/job/confirmation ids, creation time, and expiry. Provide resolution (`override → existing chain`) for `tokens.read_token`, live-key registration for redaction, scope drop at terminal state or restart, explicit no-key sentinel handling, retry-failure when the scope is gone, and credential provenance records (kind, source, keyed fingerprint, server key generation) without values. Exclude secrets from serialization and checksums. Integrate with the engine and queue job records.

#### 15. `salad_studio/trace.py` (Create)

*   **Type / Scope**: Persisted causal trace context.
*   **Proposed Changes**: Define trace fields (correlation id, invocation id, job/operation id, attempt id, parent/causal id, server incarnation, channel, target/resource id, provider ids) and helpers to create child contexts, carry them into replies/errors/logs/events/audit/SQLite rows, and filter by correlation/job/resource for status and doctor. Provide generation on server start and per action request.

#### 16. `salad_studio/audit.py` (Create)

*   **Type / Scope**: Bounded off-core JSONL audit writer and rotation.
*   **Proposed Changes**: Implement a single-writer append-only JSONL log at `~/.config/salad/studio-audit.jsonl` with a bounded queue and worker, unique event id and sequence, rotation at 10 MB with 5 retained files, ISO 8601 timestamp with offset, redaction before write, pure-read exclusion/coalescing, health counters, and failure semantics: spending/destructive actions fail closed or return `audit_degraded` when append cannot be guaranteed; other actions log the degradation. Provide the audit record fields (invocation/correlation ids, channel, action, target, redacted argument digest, confirmation text and mechanism, outcome, duration).

#### 17. `docs/workflow/24-salad-studio-cli.md` (Create)

*   **Type / Scope**: CLI and operational documentation.
*   **Proposed Changes**: Document installation/invocation (`sacli.py` or `python -m salad_studio.cli`), verbs and per-verb option/result schemas, exit codes 0–9, `--json` NDJSON contract, confirmation flow, key channels and precedence, server lifecycle and headless mode, provider adapters, queues/leases/autostart/idle cleanup, SQLite/token/audit paths, migration and rollback, and troubleshooting with `doctor`. Include worked examples for other repositories and agents in PowerShell.

#### 18. `salad_studio/__main__.py` (Modify)

*   **Type / Scope**: Module entry point.
*   **Proposed Changes**: Accept `--headless` and `--port <n>` for the CLI-started server path, set `launched_by=cli`, skip page build and browser open in headless mode, and route normal `python -m salad_studio` through runtime discovery so it opens the page against an existing server instead of starting a second one. Keep `--prefetch-cutout` unchanged.

#### 19. `run_salad_studio.py` (Modify)

*   **Type / Scope**: Store binding and launcher.
*   **Proposed Changes**: Add the new top-level modules (`state_db`, `provider_adapters`, `resource_leases`, `credential_scope`, `trace`, `audit`, `studio_log` already bound) to `_STORES` so both import spellings remain one object; keep `sacli.py` using the same binding path.

#### 20. `salad_studio/web/app.py` (Modify)

*   **Type / Scope**: Studio assembly, serving, lifetime.
*   **Proposed Changes**: Acquire the per-user lock and runtime record; load the static API key instead of minting a per-start token; expose a `launched_by` value and CLI headless start path. Detect an existing server via runtime record/lock so page launch opens the existing URL. Start startup recovery before serving actions. Wire provider adapters, leases, SQLite store, audit writer, health snapshot, and recovery report into services. Implement client/resource/queue idle grace for CLI-launched server exit and clean release of lock/runtime record on stop; keep page-launched server alive until stopped.

#### 21. `salad_studio/web/server.py` (Modify)

*   **Type / Scope**: HTTP transport and auth.
*   **Proposed Changes**: Read the static API key from runtime; write the runtime record after binding; expose version/schema/capability headers; parse channel, invocation, and correlation headers and a top-level `credentials` field on action requests; return structured auth failures including when the running server holds a different key; count requests/connections for health and client tracking; remove the per-start token mint while keeping loopback, Origin, and token checks; ensure request bodies and logs never echo secrets.

#### 22. `salad_studio/web/engine.py` (Modify)

*   **Type / Scope**: Action dispatch boundary.
*   **Proposed Changes**: Build request trace, channel, invocation id, credential scope, and confirm context before dispatch; wrap mutating actions in the invocation lock; attach typed outcome and error envelope to replies; include correlation/server version/schema in replies and published events; record audit rows and health counters per action; carry bound confirm arguments and target-binding; ensure pending/durable ids and `action_done` events carry trace ids; preserve existing confirm redemption semantics.

#### 23. `salad_studio/web/actions.py` (Modify)

*   **Type / Scope**: Action registry and error shaping.
*   **Proposed Changes**: Support `ActionSpec` metadata and catalogue generation; keep required-field validation while exposing optional/result metadata; extend `to_error` with kind/hint/retryability helpers; add outcome helper APIs used by the classifier; ensure secret fields and credentials are never accepted inside action `args` or echoed.

#### 24. `salad_studio/web/registry.py` (Modify)

*   **Type / Scope**: Contexts and controller registration.
*   **Proposed Changes**: Extend `ActionContext` with channel, invocation id, correlation/trace context, credential scope, outcome metadata, and snapshot hooks; add controller snapshot registration; allow the server controller registration without adding a visible UI page; preserve existing `Controllers.call` behavior for tests and internal calls. Update `PAGE_IDS`/page registration only where the server page requires it, keeping the rail page list unchanged.

#### 25. `salad_studio/web/shell.py` (Modify)

*   **Type / Scope**: Shell state, confirms, profile/form.
*   **Proposed Changes**: Source the run token from the static key/runtime module for page URLs; add snapshot/restore helpers delegating to invocation snapshots for active profile, form, and selection state; keep confirm token issuance but ensure callers bind resolved arguments; expose shell state fields needed for health/trace; keep existing page URL token contract.

#### 26. `salad_studio/web/services.py` (Modify)

*   **Type / Scope**: Timers, queue services, credentials, health, recovery.
*   **Proposed Changes**: Replace the old queue wiring with the SQLite-backed queue and lease repository; run startup recovery and lease reconciliation before service timers; evaluate idle checks per lease instead of global queue; cache readiness/container state with TTL and single-flight probes; maintain health counters; register live ephemeral keys with the redaction set; write rotating server log file; wire audit writer and typed outcomes; stop/flush audit, database, and lease timers on shutdown; obey client/resource/server idle grace for CLI-launched exit; suppress UI-only 2-second `queue_changed` ticks when no UI client is attached; route provider calls through adapters and scoped credentials. Keep `generate_sync` behavior but make it persist attempts and results and support durable job retry without in-memory closures.

#### 27. `salad_studio/web/events.py` (Modify)

*   **Type / Scope**: Event hub and SSE.
*   **Proposed Changes**: Track connected subscribers for client count and health drops; include trace/correlation ids in event frames; support progress/state events needed by CLI `wait`/progress while keeping SSE an optimization; bound subscriber queues and report drops to health.

#### 28. `salad_studio/web/controllers.py` (Modify)

*   **Type / Scope**: Shell actions and tokens page.
*   **Proposed Changes**: Route token reads/writes/checks through the new token path and credential resolver; record credential provenance for probes; update `shell.generate` to enqueue durable jobs with history key, checksum, idempotency, origin, and trace, returning the job id; update `check_salad`, `clean_gallery`, and `open_plate` for typed outcomes/audit; keep `tokens.reveal` never echoed in events and audit-safe; preserve existing page behavior.

#### 29. `salad_studio/web/pages/config.py` (Modify)

*   **Type / Scope**: Config page actions, Vast/Salad policy, autostart guardrails.
*   **Proposed Changes**: Add confirm gating to `replace_destroyed` and `apply_policy`, binding resolved target arguments (gateway, policy snapshot, criteria, row key, image, chosen offer/price) in issued tokens and using them when confirmed. Bind offer id/GPU/price and image in `rent_offer`; bind stable Vast row keys; put offer/GPU/`$/hr`/ceiling in the confirm effect. Use the shared server rent/replace/start path with stored `replace.enabled`, stored `gpu_names`/`max_price` (not `_criteria` defaults or in-memory GPU box), lower-only per-call ceiling, single-flight, create intent, timeout reconciliation, and lease record. Add a shared start action for stopped Salad groups and expose profile-level autostart/idle options through `policy["cli"]` or a config action while preserving old-writer compatibility. Stop sharing mutable selection across confirmation.

#### 30. `salad_studio/web/pages/queue.py` (Modify)

*   **Type / Scope**: Queue page state and actions.
*   **Proposed Changes**: Read rows from the durable SQLite queue and leases; include origin/channel, phase, wait reason/detail, blocking resource, last progress, next retry, target/provider, last redacted error, and attempt summary; use bound job ids for selection/cancel/retry; retry re-runs the persisted job spec and target resolver instead of a stored closure; clear finished prunes retained rows; surface lease deadlines and pause reasons in queue/status state.

#### 31. `salad_studio/web/pages/history.py` (Modify)

*   **Type / Scope**: Prompt History actions.
*   **Proposed Changes**: Resolve the selected entry id at confirm issue time, pass it in the confirm token args, and delete only that bound id when confirmed (refuse if missing). Keep rate/reuse behavior, surface typed outcomes/errors, and never let a changed selection redirect a confirm.

#### 32. `salad_studio/web/pages/loras.py` (Modify)

*   **Type / Scope**: LoRA page actions and Civitai verification.
*   **Proposed Changes**: Bind the selected LoRA id into the remove-selected confirm token and use it when confirmed; route Civitai verification/fetch token reads through the credential resolver/scope; report typed outcomes.

#### 33. `salad_studio/web/pages/catalog.py` (Modify)

*   **Type / Scope**: Prompt Catalog actions.
*   **Proposed Changes**: Ensure catalog delete confirmation uses the bound entry id from token arguments, not controller selection; return typed outcomes/errors; keep existing dialog text.

#### 34. `salad_studio/web/pages/settings.py` (Modify)

*   **Type / Scope**: Prompt Settings actions and token checks.
*   **Proposed Changes**: Use credential-scoped token reads for token checks/provenance; preserve profile/knob form behavior; ensure typed terminal outcomes for validation/dialog failures and snapshot hooks for form state.

#### 35. `salad_studio/web/pages/assist.py` (Modify)

*   **Type / Scope**: Prompt Assist actions.
*   **Proposed Changes**: Resolve DeepSeek/local credentials through the credential resolver/scope, record provenance without values, bind any confirm args, and return typed outcomes for help/commit failures.

#### 36. `salad_studio/web/pages/import_page.py` (Modify)

*   **Type / Scope**: Import actions and Civitai fetch.
*   **Proposed Changes**: Use scoped credential resolution for Civitai fetch, return typed outcomes/errors, and support large pasted/graph payloads through the CLI `--args-file`/stdin path without changing existing action names.

#### 37. `salad_studio/web/pages/editor.py` (Modify)

*   **Type / Scope**: Editor state and validation.
*   **Proposed Changes**: Register editor JSON in the invocation snapshot/restore hooks; return typed validation outcomes for `editor.validate`; keep existing actions and graph state.

#### 38. `salad_studio/web/pages/logs.py` (Modify)

*   **Type / Scope**: Logs page actions.
*   **Proposed Changes**: Point log/status reads at the headless log file/health snapshot and scoped Salad key where used; add date+offset formatting via `studio_log`; report typed outcomes.

#### 39. `salad_studio/web/pages/__init__.py` (Modify)

*   **Type / Scope**: Page controller installation.
*   **Proposed Changes**: Register the new `ServerController` in the controllers table without adding a visible page tab; keep existing page list and rail unchanged.

#### 40. `salad_studio/salad_queue.py` (Modify)

*   **Type / Scope**: Queue logic and persistence.
*   **Proposed Changes**: Replace the in-memory/JSON ledger state with repository calls into `state_db`; model durable jobs, attempts, waiting-for-target, target resolution per attempt through provider adapters, failure taxonomy, sent-unanswered interrupt rule, 8188 `/history` check, pending-job resume, idempotency/dedupe, secret-free checksum, retention pruning, and `resources`/lease callbacks. Keep the public queue behaviors relied on by existing page/tests where they remain valid; remove dependency on `Job.work` closures for persisted retries.

#### 41. `salad_studio/generator.py` (Modify)

*   **Type / Scope**: Render POST and result handling.
*   **Proposed Changes**: Make one-attempt execution target-agnostic through the provider adapter interface (endpoint/headers/transport), accept a credential scope/resolver, keep 8188 vs 3000 differences inside the attempt, capture prompt id on 8188 for `/history` reconciliation, return `Attempt` with failure class/side-effect certainty and final outcome details, and stop reading Civitai tokens directly. Keep prompt/history result wiring and plate writing behavior.

#### 42. `salad_studio/tokens.py` (Modify)

*   **Type / Scope**: Provider token store, resolution, provenance, redaction.
*   **Proposed Changes**: Move `LOCAL_PATH` to `~/.config/salad/studio-tokens.json`; add one-time copy/merge from the legacy repo file with a marker, new-store precedence, no re-seeding of cleared slots, and no cross-user copy. Add the scoped `read_token(kind, scope)` seam/context and environment fallbacks for the five kinds as configured; expose keyed fingerprint/provenance helpers; register live keys with redaction; never persist CLI overrides; keep `seed_from_defaults`, `write_token`, `probe_token`, and existing API compatibility for tests.

#### 43. `salad_studio/profiles.py` (Modify)

*   **Type / Scope**: Profile persistence and CLI options.
*   **Proposed Changes**: Add helpers to read/write CLI automation options (`autostart`, `idle_timeout_s`) inside the existing free-form `policy["cli"]` object so old writers serialize and preserve them; validate values; keep `SaladProfile` top-level fields unchanged to avoid old-writer stripping. Expose serving/family helpers needed by provider adapters and stored replace policy access.

#### 44. `salad_studio/vast.py` (Modify)

*   **Type / Scope**: Vast.ai API client and store.
*   **Proposed Changes**: Add the destroy/delete instance API call with outcome states (requested, provider confirmed, already absent, outcome unknown), idempotency by contract id, retry/backoff metadata hooks, and a refusal to infer deletion from a truncated listing. Extend store handling/versioning so new ownership/destroy fields survive round trips (or keep ownership in SQLite and only mark row destroyed); add single-flight create-intent reconciliation hooks; provide stored replace criteria validation and a rent/replace path that accepts the resolved offer, price ceiling, and stored keys from the caller rather than controller defaults. Keep existing listing/auth helpers and tests compatible.

#### 45. `salad_studio/salad_status.py` (Modify)

*   **Type / Scope**: Salad control-plane lifecycle.
*   **Proposed Changes**: Expose `start` through the existing generic group action and `ContainerLifecycle.start`; keep stop; refuse failed/down groups and treat unknown state as refusal to auto-start; retain stop/resolution by gateway DNS; route key reads through the caller/credential resolver; add readiness/state reads usable by the adapter cache.

#### 46. `salad_studio/studio_meta.py` (Modify)

*   **Type / Scope**: Studio metadata defaults and validation.
*   **Proposed Changes**: Set `DEFAULT_IDLE_STOP_S` to 900; implement migration of a user metadata document still carrying the old shipped 3600 to 900 with a marker, keeping other explicit values; add defaults/constants for waiting-job maximum (1800 s), lease ceiling (7200 s, 0 disables), server idle grace, admission limits (64 pending per line, 256 non-terminal server-wide, 4 concurrent renders, 120 mutating actions per minute per origin), audit rotation (10 MB × 5), and any server/CLI limits; validate/normalise them and update docstrings.

#### 47. `salad_studio/studio-metadata.json` (Modify)

*   **Type / Scope**: Shipped metadata document.
*   **Proposed Changes**: Set `queue.idle_stop_s` to 900 (or remove it to use the constant) and add any new default sections for automation limits if chosen, keeping the document in sync with `studio_meta.py` and its tests.

#### 48. `salad_studio/studio_log.py` (Modify)

*   **Type / Scope**: Log formatting, redaction, file rotation.
*   **Proposed Changes**: Emit ISO date and offset timestamps alongside the time; add live-scope secret registration/redaction support; provide a rotating file sink helper for the headless server log (size/count bounded) used by services; keep existing redaction behavior and log event format compatible.

#### 49. `salad_studio/atomic.py` (Modify)

*   **Type / Scope**: File write safety.
*   **Proposed Changes**: Add an atomic exclusive-create helper (used for API key first creation and migration markers) and a user-only permission helper for Windows/Linux; keep `write_text` behavior and add tests for the new helpers.

#### 50. `salad_studio/hostings.py` (Modify)

*   **Type / Scope**: Hosting adapter metadata.
*   **Proposed Changes**: Expose the hosting kinds/capabilities that provider adapters map to Salad, Vast.ai, and future entries; keep existing URL/gateway helpers unchanged.

#### 51. `salad_studio/lora_store.py` (Modify)

*   **Type / Scope**: LoRA verification and token use.
*   **Proposed Changes**: Replace the direct `tokens.read_token("civitai")` import with the credential resolver/scope so CLI overrides work and live keys are redacted; keep verification behavior.

#### 52. `salad_studio/web/form.py` (Modify)

*   **Type / Scope**: Shared form state.
*   **Proposed Changes**: Register form state fields in the invocation snapshot/restore and expose form values needed by `generate` for snapshot comparison; keep profile/form serialization behavior.

#### 53. `README.md` (Modify)

*   **Type / Scope**: Repository orientation.
*   **Proposed Changes**: Add the CLI quick start (`python sacli.py --help`, `auth`, `generate`, `queue`, `server`, `doctor`), new layout entries and storage paths, updated test counts/commands, and migration/rollback notes.

#### 54. `salad_studio/README.md` (Modify)

*   **Type / Scope**: Server and stores manual.
*   **Proposed Changes**: Document the CLI client layer, action catalogue/confirm changes, server runtime/key/lock/headless lifecycle, SQLite state database, token store move and migration, resource leases/autostart/idle policy, audit/recovery/health, and updated layer table.

#### 55. `tests/test_layers.py` (Modify)

*   **Type / Scope**: Layer boundary checks.
*   **Proposed Changes**: Include the new CLI modules, `state_db`, `provider_adapters`, `resource_leases`, `credential_scope`, `trace`, `audit`, and `web` helpers in the allowed import map and assert none imports a UI toolkit.

#### 56. `tests/test_docs_match.py` (Modify)

*   **Type / Scope**: Documentation consistency checks.
*   **Proposed Changes**: Update expected docs/CLI references for the new `docs/workflow/24-salad-studio-cli.md`, READMEs, and argparse/CLI script checks.

#### 57. `tests/test_entrypoint.py` (Modify)

*   **Type / Scope**: Module entry checks.
*   **Proposed Changes**: Cover `--headless`, `--port`, existing-server attach, and `sacli.py` launcher dispatch alongside existing `--prefetch-cutout`/page-open behavior.

#### 58. `tests/_paths.py` (Modify)

*   **Type / Scope**: Test store isolation.
*   **Proposed Changes**: Redirect the new per-user API key, runtime record, lock, server log, SQLite database, audit file, and moved token store paths to temporary directories; ensure tests never touch the real home store.

#### 59. `tests/_studio.py` (Modify)

*   **Type / Scope**: Test studio harness.
*   **Proposed Changes**: Build the studio with temporary SQLite database, runtime paths, static key, and provider-adapter fakes; provide helpers for action calls with trace/channel/credentials and for CLI integration tests; keep timer/probe behavior off by default as today.

#### 60. `tests/test_tokens.py` (Modify)

*   **Type / Scope**: Token store tests.
*   **Proposed Changes**: Cover the new `~/.config/salad/studio-tokens.json` path, one-time legacy copy and marker, precedence/no-re-seeding, scoped `read_token` overrides, provenance/fingerprint, environment fallbacks, and redaction registration.

#### 61. `tests/test_profiles.py` (Modify)

*   **Type / Scope**: Profile store tests.
*   **Proposed Changes**: Cover `policy["cli"]` autostart/idle option round trips, preservation under old-writer-like save, and helper validation; keep existing profile behavior tests.

#### 62. `tests/test_vast.py` (Modify)

*   **Type / Scope**: Vast client tests.
*   **Proposed Changes**: Cover the new destroy call and its outcome states/backoff/idempotency, refusal to infer destruction from truncated listings, stored replace criteria/price ceiling resolution, ownership field preservation or SQLite ownership, and stored-key rental env.

#### 63. `tests/test_salad_status.py` (Modify)

*   **Type / Scope**: Salad lifecycle tests.
*   **Proposed Changes**: Cover `start` support through the group action and `ContainerLifecycle`, failed/down refusal, unknown-state refusal, and key flow through the resolver.

#### 64. `tests/test_salad_queue.py` (Modify)

*   **Type / Scope**: Queue tests.
*   **Proposed Changes**: Update for SQLite-backed durable jobs, attempts, waiting-for-target, per-attempt target resolution, provider-agnostic reassignment, failure classes (no-contact, payload error, accepted, sent-unanswered), pending resume, idempotency/dedupe, and retention/compaction; keep busy-retry and accepted-never-reposted assertions.

#### 65. `tests/test_generator.py` (Modify)

*   **Type / Scope**: Generator tests.
*   **Proposed Changes**: Cover target-agnostic attempts, scoped credential use, 8188 prompt-id `/history` reconciliation, failure/side-effect classification, secret-free checksum behavior, and result/attempt recording.

#### 66. `tests/test_lora_store.py` (Modify)

*   **Type / Scope**: LoRA verification token path.
*   **Proposed Changes**: Verify Civitai key resolution through the credential scope and redaction; keep existing fetch/verify tests.

#### 67. `tests/test_studio_meta.py` (Modify)

*   **Type / Scope**: Metadata tests.
*   **Proposed Changes**: Cover the 900 default, legacy 3600 migration with marker, explicit-value preservation, waiting/ceiling/server-idle/admission/audit constants, and shipped metadata sync.

#### 68. `tests/test_studio_log.py` (Modify)

*   **Type / Scope**: Logging tests.
*   **Proposed Changes**: Cover date+offset timestamps, live-scope secret redaction, rotating file sink bounds, and existing redaction/format tests.

#### 69. `tests/test_atomic.py` (Modify)

*   **Type / Scope**: Atomic write tests.
*   **Proposed Changes**: Cover atomic exclusive create and user-only permission helper, including concurrent creation behavior.

#### 70. `tests/test_web_actions.py` (Modify)

*   **Type / Scope**: Action registry tests.
*   **Proposed Changes**: Cover `ActionSpec` metadata/catalogue completeness, required/optional validation, typed error fields, confirmation declarations for spending/destructive actions, and secret rejection from action args.

#### 71. `tests/test_web_engine.py` (Modify)

*   **Type / Scope**: Engine tests.
*   **Proposed Changes**: Cover trace/channel/invocation extraction, credential scope binding, typed outcome envelopes, correlation ids, audit/health callbacks, invocation lock wrapping, and existing confirm/pending flow.

#### 72. `tests/test_web_http.py` (Modify)

*   **Type / Scope**: HTTP transport tests.
*   **Proposed Changes**: Cover static key auth, auth mismatch diagnostics, identity/version headers, channel/invocation headers, top-level credential field handling, and unchanged origin/token refusal behavior.

#### 73. `tests/test_web_app.py` (Modify)

*   **Type / Scope**: Studio assembly/lifecycle tests.
*   **Proposed Changes**: Cover lock/runtime record creation/removal, page attach to an existing server, CLI headless start, CLI-launched idle exit conditions, page-launched lifetime, startup recovery before serving, and clean shutdown.

#### 74. `tests/test_web_shell.py` (Modify)

*   **Type / Scope**: Shell/state tests.
*   **Proposed Changes**: Cover static run token source, snapshot/restore of profile/form/selection state, confirm token bound arguments, and shell state fields used by health/trace.

#### 75. `tests/test_web_contracts.py` (Modify)

*   **Type / Scope**: Web contract tests.
*   **Proposed Changes**: Update expected action/page contracts for typed outcomes, new queue fields, server control actions, and confirmation/preflight contracts.

#### 76. `tests/test_web_pages_config.py` (Modify)

*   **Type / Scope**: Config page tests.
*   **Proposed Changes**: Cover confirm gating and bound arguments for `replace_destroyed`, `apply_policy`, `rent_offer`, `reallocate`, `remove_vast`, and delete-profile; verify stored replace criteria/price ceiling and confirm preview fields; no selection redirection.

#### 77. `tests/test_web_pages_config_vast.py` (Modify)

*   **Type / Scope**: Vast config page tests.
*   **Proposed Changes**: Cover image/env handling with scoped stored keys, stable row-key binding, destroy ownership/lease integration, and provider-adapter calls.

#### 78. `tests/test_web_pages_queue.py` (Modify)

*   **Type / Scope**: Queue page tests.
*   **Proposed Changes**: Update row/state assertions for SQLite jobs/leases, origin/wait/blocking fields, retry without closures, clear-finished pruning, and lease visibility.

#### 79. `tests/test_web_pages_history.py` (Modify)

*   **Type / Scope**: History page tests.
*   **Proposed Changes**: Cover selected-entry binding in the delete confirm token and missing-target refusal; keep rate/reuse tests.

#### 80. `tests/test_web_pages_loras.py` (Modify)

*   **Type / Scope**: LoRA page tests.
*   **Proposed Changes**: Cover bound LoRA id confirm args and scoped Civitai token use.

#### 81. `tests/test_web_pages_catalog.py` (Modify)

*   **Type / Scope**: Catalog page tests.
*   **Proposed Changes**: Verify delete confirm uses bound entry id and typed outcomes.

#### 82. `tests/test_web_pages_tokens.py` (Modify)

*   **Type / Scope**: Tokens page tests.
*   **Proposed Changes**: Cover moved token path, provenance/fingerprint display, scoped probes, and no secret echo in events/audit.

#### 83. `tests/test_web_pages_settings.py` (Modify)

*   **Type / Scope**: Prompt Settings tests.
*   **Proposed Changes**: Cover scoped token checks, typed validation outcomes, and snapshot hook behavior.

#### 84. `tests/test_web_pages_assist.py` (Modify)

*   **Type / Scope**: Prompt Assist tests.
*   **Proposed Changes**: Cover credential-scope resolution for DeepSeek/local calls, provenance, and typed failure outcomes.

#### 85. `tests/test_web_pages_import.py` (Modify)

*   **Type / Scope**: Import page tests.
*   **Proposed Changes**: Cover scoped Civitai fetch key use and typed outcomes without changing action names.

#### 86. `tests/test_cli.py` (Create)

*   **Type / Scope**: Unit tests for the CLI contract.
*   **Proposed Changes**: Test parser/verbs/options, `--help` and `--help --json` action catalogue, secret input channels and no-key sentinel, redaction of usage errors, `--confirm` preflight/`--confirm-token`/`--confirm all` display, idempotency and duplicate result, `--timeout`, `--version`, NDJSON terminal `result` on every exit path, human/progress/non-TTY behavior, and exit-code mapping.

#### 87. `tests/test_cli_client.py` (Create)

*   **Type / Scope**: CLI client, discovery, lifecycle, and read-only reads.
*   **Proposed Changes**: Test runtime-record discovery and attach, headless spawn and bind-conflict attach, auth mismatch/skew/unreachable mapping, read-only SQLite reads without spawning, `server stop` drain/force/refusal, `doctor` exit 0/9, client/resource/idle-grace server exit, and channel headers.

#### 88. `tests/test_state_db.py` (Create)

*   **Type / Scope**: SQLite store tests.
*   **Proposed Changes**: Test WAL setup, schema version/migrations, typed records and transitions, shared id space, idempotency uniqueness, finished retention/compaction bounds, write-failure error surfacing, recovery report persistence, and read-only connections.

#### 89. `tests/test_resource_leases.py` (Create)

*   **Type / Scope**: Lease and idle tests.
*   **Proposed Changes**: Test per-resource busy predicate, unassigned waiting jobs not pinning resources, CLI override scope, 15-minute default/30-minute wait/2-hour ceiling/startup grace, legacy import and metadata migration, single-flight and create-intent reconciliation, destroy outcome states/backoff/retry cap, confirmed-only destroyed marking, manual-instance protection, billing-risk view, and timer skip auditing.

#### 90. `tests/test_provider_adapters.py` (Create)

*   **Type / Scope**: Provider adapter and failover tests.
*   **Proposed Changes**: Test capability matching for Salad/Vast/fake future adapter, start/rent/stop/destroy calls, single-flight and timeout reconciliation, failure taxonomy mapping, 8188 `/history` check, stored-key-only Vast rental, and provider-agnostic target reassignment.

#### 91. `tests/test_credential_scope.py` (Create)

*   **Type / Scope**: Credential scope tests.
*   **Proposed Changes**: Test scope resolution precedence, action/job/confirm binding, redaction live registration and usage errors, exclusion from args/replies/state/events/logs/checksums/SQLite/audit, terminal drop and restart invalidation, retry failure with missing scope, explicit no-key sentinel, and provenance/fingerprint behavior.

#### 92. `tests/test_audit.py` (Create)

*   **Type / Scope**: Audit and recovery report tests.
*   **Proposed Changes**: Test off-core bounded writer, rotation size/count, sequence/event ids, redaction before write, pure-read exclusion/coalescing, fail-closed/`audit_degraded` behavior for spending/destructive actions, health counters, and recovery report contents/surfacing.

#### 93. `tests/test_web_invocations.py` (Create)

*   **Type / Scope**: Invocation lock and snapshot tests.
*   **Proposed Changes**: Test FIFO lock across invocation ids, UI contention, TTL expiry, snapshot/restore on failure, confirmation pause, and after enqueue, and that no action argument schema changes.

#### 94. `tests/test_web_pages_server.py` (Create)

*   **Type / Scope**: Server control action tests.
*   **Proposed Changes**: Test `server.identity`, status/health/lease output, shutdown refusal with live work, drain/force modes, and auth/authorization behavior.

#### 95. `tests/test_cli_e2e.py` (Create)

*   **Type / Scope**: End-to-end CLI flows against a temporary studio.
*   **Proposed Changes**: Drive a temporary studio/CLI with mocked provider adapters through generate, confirmation refusal/approval/token redemption, ephemeral keys, autostart preview/rent, idle cleanup/Vast destroy, queue status/wait, timeout/duplicate/idempotency, and shutdown, asserting outputs and persisted state.

#### 96. `tests/test_observability.py` (Create)

*   **Type / Scope**: Trace, health, credential provenance, and recovery tests.
*   **Proposed Changes**: Test trace context propagation into replies/errors/events/audit/SQLite and status/doctor filters; health snapshot thresholds; credential provenance non-secret fields; doctor fingerprint/probe/remediation; and recovery report rendering.

#### 97. `tests/test_action_catalog.py` (Create)

*   **Type / Scope**: Action catalogue tests.
*   **Proposed Changes**: Test that every registered action has a complete spec, catalogue JSON fields, required/optional validation hints, confirmation classification, async/result metadata, and that the CLI help output matches the catalogue.

### Verification Plan

*   **Compilation / import check**: Run `python -c "import salad_studio.cli, salad_studio.state_db, salad_studio.provider_adapters"` and the existing suites; there is no separate build for the CLI. Confirm no new third-party packages are needed.
*   **Unit tests**: `python -m unittest discover -s tests -p "test_*.py"` (all existing and new test modules), run from the repo root. Run `python test_salad_comfy_live_findings.py` for root structural checks and `cd salad_klein && python -m unittest discover -p "test_*.py"` for the Klein suite.
*   **Legacy and migration tests**: temp-home tests covering v1 `studio-queue.json` import, user metadata `3600 → 900` migration with marker/explicit-value preservation, repo `studio-tokens.json` one-time copy with marker and no re-seeding, and a downgrade-guard check while non-terminal jobs or leases exist.
*   **Contract tests**: `--help --json` against the catalogue; NDJSON output parser tests across exits 0–9; confirm-token binding tests with selection changed between issue and redeem; auth mismatch/skew/timeout/doctor exit-code tests; credential redaction sentinel tests checking logs, events, SQLite, audit, and JSON output.
*   **Page regression**: `cd ui && npx ng build` (no UI source change expected, but the page still consumes the same token URL/header/confirm payload) and the page's suite `cd ui && npx ng test` if the build environment is available; run `tests/test_web_app.py`/`test_web_http.py` for server attach and auth behavior.
*   **Manual / live smoke**: In a temporary user home, start `python -m salad_studio --headless`, run `sacli auth`, `server status`, `doctor`, `profile list`, a mocked or local generate/queue flow, `status`/`wait`, and `server stop`. With provider mocks, verify autostart preview and idle cleanup; verify the real Vast delete request format against the provider API in a controlled live smoke before claiming the destroy path is complete.
*   **Static/layer checks**: `tests/test_layers.py`, `tests/test_docs_match.py`, and `tests/test_entrypoint.py` must pass; no module under `salad_studio/` may import a UI toolkit.

*Drafted with EGM*
