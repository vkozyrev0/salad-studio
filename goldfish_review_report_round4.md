# Goldfish Annotated Review Report — Round 4

**Status:** resolved

**Target:** `docs/designs/salad-studio-cli.md` (`full file, lines 1-1074`)

**Round:** 4 (all eight reviewers completed)

**Resolution summary:** 33 PROPOSE FIX items accepted and applied (issues 1, 3-32, 37, 38); 5 CONTEST (issues 2, 33-36, settled scope/concurrency decisions); 0 ESCALATE; 0 DECLINE; 0 unaddressed.

**Clean-round determination:** not clean (Blockers/Majors raised before fixes).

## Prioritized Findings & AI Suggestions

### 1. Design is written at implementation altitude - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-4-1`)
*   **Affected Scope:** §6 228-247, §11 287-305, §13 331, Detailed Plan 492-1053, Verification 1055-1072, Glossary 70-103.
*   **Discrepancy Description:** Full DDL/constants/JSON schemas/per-file test checklists and tuning values sit in the design; unresolved hedges (`or removed`, `if needed`, `plus added actions`) contradict "no open decisions".
*   **Rationale:** Implementation-level brittleness/duplication; design should hold architecture, ownership, invariants, external contracts.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Keep one canonical contract/constants table and move DDL/file-by-file/test checklists to the implementation plan/appendix; resolve hedges deterministically.
*   **Proposed Edit:** Move full DDL and item-level schemas to an appendix/implementation plan referenced by §6; remove hedge clauses (decide mutates_shared_state, enumerate added actions, decide hostings metadata); keep architecture/contracts; update line 66 to name any intentionally implementation-level values.

### 2. v1 scope is a speculative platform rather than minimal solution (CONTEST — settled in concepts_brief) - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-4-2`)
*   **Affected Scope:** Overview 17, Goals 44-48, §§6-10, Target Files 511-1053.
*   **Discrepancy Description:** Durable SQLite ledger, failover, Vast destroy, audit/trace/health/admission/downgrade and 16 new modules exceed stated Problem; reviewer proposes a minimal v1.
*   **Rationale:** Scope minimality per Zoom-Out standard.
*   **AI Suggestion:** CONTEST
*   **Justification:** `concepts_brief.md` Key Decisions (lines 201-220) explicitly retain SQLite WAL, provider-agnostic failover, Vast destruction, audit/observability closure, leases, and server-first rollout; design line 17 records the scope assumption. These are user-settled scope decisions, not unexamined overbuild. Scope cut-line is already recorded in Risks; do not reopen.
*   **Proposed Edit:** none (settled); optionally strengthen the cut-line note.

### 3. Confirmation model for `generate --autostart` is unresolved/self-contradictory; durable grant duplicates tokens - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-4-1`), `egm-design` (`design-4-4`), `egm-zoom-out` (`zoom-4-3`)
*   **Affected Scope:** §3 188, 204-208; §11 289; §12 314, 327; CUJ 1 111; items 13/29; `jobs.autostart_grant_json`.
*   **Discrepancy Description:** `shell.generate` is declared ungated (`local_store_write`) and only `confirmation_class=confirm` actions issue tokens, yet the text says a handler binds a server-resolved `{profile, request, options, autostart_grant, idempotency_key, credential_fingerprint}` for `shell.generate` and a later `--confirm-token` sends that payload to it. No gated action carries that token; durable `autostart_grant_json` re-creates a standing spend authority separately from confirm tokens.
*   **Rationale:** Headline generate/autostart journey cannot be implemented; standing grant conflicts with confirm-token consent model.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Choose one model: `shell.generate` stays ungated and has no confirm effect; autostart confirm tokens are issued by the explicit gated actions (`config.start_group`/`config.replace_destroyed`/`config.rent_offer`), whose bound args include the server-resolved generate request/profile/options/idempotency/credential fingerprint; remove durable `autostart_grant_json` so any post-submit spend need requires `waiting_for_confirmation` + fresh token (consistent with Alternative G). Client-supplied `resolved` is rejected unless token-bound.
*   **Proposed Edit:** §3/§11/§12/CUJ1/items 6/28/29/46: state `shell.generate` `confirmation_class=none`, `effect_class=local_store_write`, no confirm effect; specify exact confirm-effect action names, `step_index`, token list, and redemption call sequence ending in `shell.generate`; remove `autostart_grant_json`/grant field from job schema/state/CUJ3/resolver or replace with waiting_for_confirmation fresh-token flow; tests exit-3 then redemption then enqueue.

### 4. Phase table depends on later-phase modules, duplicates item 16, and stale sub-item claims - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-2`), `egm-implementation-readiness` (`readiness-4-2`), `egm-structural` (`structural-4-1`, `structural-4-2`)
*   **Affected Scope:** Phases 496-509; items 5/10/11/12/13/16/19/20/25/28/29/30/32/34/35/36/38/40/41/55/56/59/94/108; line 498.
*   **Discrepancy Description:** Phase 1 item 19 binds modules created in Phases 4-5; item 20 wires state_db/adapters/leases/outbox; Phase 2 items 28/29/30/32/34/35/36 depend on state_db/token migration/comfy_import; item 38 uses Phase 5 formatting; Phase 4 depends on Phase 5 adapters; item 55 names Phase 6 CLI modules; verification lists `test_layers.py`/`test_docs_match.py` before their items; item 16 appears in Phase 1 and Phase 5; items 20/25 lack stated per-phase sub-items.
*   **Rationale:** Phase gates cannot pass; "each item once"/"later depends only on earlier" false.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Re-sequence or split every multi-phase file into explicit per-phase sub-items; place item 16 in one phase (or split named sub-scopes); align checkpoint tests.
*   **Proposed Edit:** Phase table/intro: reorder (foundations state_db/credential_scope/provider_adapters/resource_leases/audit/log before app/services/queue/pages wiring, or split 20/25/28/29/30/32/34/35/36/38/40/41/55 with named sub-items); remove duplicate item 16; move item 55/56 test updates to phases that add modules; make each phase checkpoint list creatable tests.

### 5. Authoritative constants are valueless/divergent and Open Questions claim is false - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-3`), `egm-implementation-readiness` (`readiness-4-4`), `egm-style` (`style-4-2`)
*   **Affected Scope:** §6 243/247, §7 252-253, §9 276, §13 331, item 13 578, item 46 738, Open Questions 66.
*   **Discrepancy Description:** §13 and item 46 have divergent lists; `IDLE_TICK_S` missing from §13; `SPEC_BUDGET_BYTES`, `MAINTENANCE_LOCK_CAP_MS`, `RECONCILE_PROVIDER_DEADLINE_S`, `SERVER_VERSION`, maintenance batch/tick values, startup grace formula, doctor thresholds have no values/derivations; `MAINTENANCE_LOCK_CAP_MS` behavior undefined; item 46 duplicates list.
*   **Rationale:** Zero-Decision Rule; key admission/DB/reconcile values left to implementer.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** One authoritative constants table with exact values/derivations; delete item 46 duplicate and reference table; fix Open Questions claim.
*   **Proposed Edit:** §13 table + §6/§7/§9/items 13/46/Open Questions: add `IDLE_TICK_S=15`, give values (e.g. `SPEC_BUDGET_BYTES = 0.6 * STATE_DB_MAX_BYTES`, `RECONCILE_PROVIDER_DEADLINE_S=30`, `MAINTENANCE_LOCK_CAP_MS` behavior/value or remove maintenance lock cap if no maintenance lane, `SERVER_VERSION`, batch size, startup grace formula, doctor thresholds); item 46 references §13; adjust line 66.

### 6. Named machine-readable contracts are undefined - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-4`), `egm-implementation-readiness` (`readiness-4-8`, `readiness-4-9`), `egm-design` (`design-4-6`)
*   **Affected Scope:** §1 165/573/578; Glossary 86; §6 236-237; §9 273; §11 295-301; §13 331.
*   **Discrepancy Description:** `provider_adapters.py` dataclasses/methods have no fields/signatures/returns/error codes; audit `row_json`, `recovery_reports.report_json`, `health`, `billing_risk`, doctor check ids, `resources.desired_state/observed_state/last_decision/decision` enums, `credential_fingerprint` canonicalization, `offer_fingerprint`, `pending_confirmation_json`, evidence/outcome schemas have no definitions; exit-3 confirmation data schema, NDJSON approval record, and doctor check closed set missing.
*   **Rationale:** Public/observable machine contracts left to implementer.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define exact schemas, enum sets, fingerprint inputs, and adapter method signatures (or move to cited contract doc) and test them.
*   **Proposed Edit:** §1/§6/§9/§11/items 12/13/16/29/90: add JSON schema blocks/tables for audit row, recovery report, health/billing risk, doctor check ids, adapter interfaces/error codes, resource decision states, fingerprint canonicalization (`credential_fingerprint` sorted kind map excluding sentinels or explicit rule; `offer_fingerprint` fields), pending confirmation/evidence/outcome shapes; add exit-3 data/approval record/NDJSON fields.

### 7. `operations.state` CHECK cannot represent job states; projection fields absent from schema - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-1`), `egm-implementation-readiness` (`readiness-4-6`), `egm-design` (`design-4-6`)
*   **Affected Scope:** §6 230-244; §13 331; §11 299/301; §8 263/266.
*   **Discrepancy Description:** `operations.state` allows pending/running/waiting/... while §13 says job operations follow job states (`queued`, `waiting_for_target`, `waiting_for_confirmation`); no mapping. `queue`/`status` projections require `phase`, `reason`, `wait_reason`, `wait_detail`, `blocking`, `last_progress_at`, `next_retry_at`, `origin`, `error`, which lack persisted columns/derivation; NDJSON status omits required progress fields; status/wait non-job shape undefined.
*   **Rationale:** Jobs cannot be stored under declared constraint; read-only status/wait cannot reconstruct projections.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Align state model and schema; add columns or a deterministic mapping and non-job projection.
*   **Proposed Edit:** §6/§11/§13/items 11/40/88: define operations.state/job-state mapping (e.g. add job states to CHECK or map queued/waiting->pending/waiting with separate jobs.state authoritative), add job columns/derivation for projection fields or specify pure mapping/update path, complete NDJSON status schema, define status/wait for autostart/rent/destroy/async ops.

### 8. Legacy pre-lock server detection is unproven; two-writer upgrade path remains - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-1`)
*   **Affected Scope:** §2 173; §10 278-283; Risks 456-466.
*   **Discrepancy Description:** Legacy server holds no lifetime lock/handle; new server's lock/store-file contention detection cannot see it; old and new servers can write stores simultaneously.
*   **Rationale:** Violates single-writer invariant during upgrade.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define concrete pre-upgrade detection/verification (process/port/command-line check where OS permits, pre-upgrade doctor) and residual manual stop step in Risks/runbook.
*   **Proposed Edit:** §2/§10/Risks/item 18/verification case 9: add pre-upgrade check and refusal when legacy studio process/port detected, document manual stop residual risk, add test with legacy process + new lock holder.

### 9. Read-only `mode=ro` WAL access undefined for live/unclean Windows DB - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-3`)
*   **Affected Scope:** §6 230; §8 267; §9 275; §11 316-323; items 3/11/106.
*   **Discrepancy Description:** `mode=ro` may require write on `-shm`, fail after unclean shutdown/WAL recovery on Windows; mapped to `state_unavailable` with hint start server while read-only verbs never spawn.
*   **Rationale:** Agents lose status/wait exactly when server is absent/crashed.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Validate/define supported open modes per state (immutable after clean checkpoint, query_only connection with busy timeout, server read action when running), define absent-server recovery.
*   **Proposed Edit:** §6/§8/items 3/11/106/tests: specify open mode per state and Windows validation, PRAGMA query_only option, recovery path, tests live-writer/clean/crash-WAL/missing.

### 10. `auth set` without `--restart` leaves no authenticated restart path; doctor mismatch fingerprint impossible - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-2`, `design-4-13`)
*   **Affected Scope:** §2 172/175; §9 274-275; §11 287-291; §12 324; item 7.
*   **Discrepancy Description:** New key on disk makes subsequent CLI call 403 key_mismatch; old key lost, so restart/stop cannot authenticate. Doctor cannot compare running/on-disk fingerprints under key_mismatch (403/identity authenticated).
*   **Rationale:** Rotation becomes manual kill; doctor promise unachievable.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Make rotation coordinated (old-key stop before overwrite) or refuse no-restart write while server runs; define old-key channel; add non-secret fingerprint in 403 or scope doctor.
*   **Proposed Edit:** §2/§9/§11/§12/items 2/5/7/tests: refuse `auth set` without `--restart` while server running (or define old-key stop path), coordinated sequence/failure windows; doctor either gets non-secret running fingerprint in 403 or reports only key_mismatch; tests.

### 11. `assist.help` cannot be statically confirm and conditionally ungated - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-5`)
*   **Affected Scope:** §3 194, 205; item 35 688; `web/pages/assist.py` 74-104, 120-137.
*   **Discrepancy Description:** Listed in confirm set but handler emits confirm only when DeepSeek key missing; guard says only confirm actions preflight/require ctx.confirmed.
*   **Rationale:** Static class cannot describe action; preflight gating inconsistent.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Classify `assist.help` `confirmation_class=none`/ungated; handler returns typed `confirmation_required`/confirm effect for missing-key case as handled outcome (or split action); tests both cases.
*   **Proposed Edit:** §3/items 35/6/tests: remove assist.help from static gated set, describe missing-key consent in handler/outcome, align invariant and tests.

### 12. Result/error/NDJSON/doctor/health contract gaps and error-kind omissions - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-style` (`style-4-1`, `style-4-8`, `style-4-16`), `egm-readiness` (`readiness-4-9`, `readiness-4-7`), `egm-design` (`design-4-14`), `egm-comprehension` (`comprehension-4-5`)
*   **Affected Scope:** §8 264/267; §9 273; §11 295-301; §13 335; §12 313-325; item 2.
*   **Discrepancy Description:** `not_found`, `original_expired`, storage/migration failure kinds have no exit/kind mapping; blocking generate is either/or; queue cancel flag/import knobs/`call --no-wait` semantics/help flag types undefined; audit row `channel` includes timer contradicting channel/origin glossary; reply envelope `id` already existed and `errorDetail` omits `idempotency_key`; exit-3 confirmation_required data/approval NDJSON schema, `health`/`billing_risk` keys, doctor check ids missing; `--help --json` sentence duplicated.
*   **Rationale:** Machine contract incomplete/contradictory.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Enumerate all error kinds/exits/results; choose one generate schema; define missing flags/semantics/schemas; fix channel/origin and reply fields; drop duplicate sentence.
*   **Proposed Edit:** §8/§9/§11/§12/§13/items 2: add `not_found` (exit 1 or 0 result rule) and `original_expired` (result string vs error) + storage/migration kinds; choose full status projection for blocking generate; define cancel/retry flag, import knobs names/types, call --no-wait pending result, flag types/defaults/repeatability; audit row `channel` ui|cli plus `origin`; reply retains `id` + add idempotency_key to errorDetail; define exit-3 data/approval record/health/billing/doctor ids; remove duplicate help sentence.

### 13. `synchronous=NORMAL` weakens create-intent/lease/audit durability - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-7`), `egm-inventive-catalyst` (`inventive-4-1`)
*   **Affected Scope:** §6 230; §9 273; §13 331; Risks 456-466.
*   **Discrepancy Description:** WAL NORMAL can lose recently committed create-intent/lease/pre-effect audit rows on OS crash/power loss, allowing orphaned paid resources with no audit; Risks omits power-loss case.
*   **Rationale:** Fail-closed guarantee and billing-risk require safety commits to survive.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Use `synchronous=FULL`/fsync gate for safety-critical transactions (create-intent, lease/start/rent/destroy, pre-effect audit, job acceptance/terminal), NORMAL for telemetry; define guarantee in those terms; add Risk and recovery test.
*   **Proposed Edit:** §6/§9/§13/Risks/items 11/16/tests: split safety/telemetry durability classes, full-sync safety commits (or gate), state fail-closed defined on that; add power-loss risk/test.

### 14. Config-page Vast replace/search regression while page is unchanged - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-8`)
*   **Affected Scope:** §3 190/210; item 29 658; item 44 728; §11 305; `ui/src/app/pages/config/config-page.ts` 362-369/508-526; `vast.REPLACE_DEFAULTS.enabled=False`.
*   **Discrepancy Description:** Page has no set_replace_policy control and stored policy defaults disabled; requiring stored enabled/GPU/price for replace_destroyed/autostart and stopping page criteria defaults breaks existing page replace/search.
*   **Rationale:** Functional regression in unchanged page; unaddressed integration risk.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Keep UI replace/search on per-call page criteria and apply stored policy only to server autostart, or surface policy control/migration (requires ui/src change); record choice and tests.
*   **Proposed Edit:** §3/item 29/44/§11/tests: choose and document UI-vs-autostart guard split; update page contract tests and migration/default notes.

### 15. Session-only adoption conflicts with manual-instance protection and `--idle` ownership - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-9`)
*   **Affected Scope:** Glossary 94; §7 251-256; Goals 42-43; §12 314; `salad_queue.adopt` 656-696, `idle_check` 780-836.
*   **Discrepancy Description:** Existing adopt records `started_by_app=false` session rows that idle_check stops; design says manually started never stopped; `--idle` applies to "starts or adopts" allowing one caller to alter another's resource timeout.
*   **Rationale:** Contradictory cleanup/ownership; unsafe override scope.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define session-adopt eligibility explicitly (prefer manual instances never auto-stopped; session rows not cleaned unless app-started), restrict `--idle` to leases the call starts/owns.
*   **Proposed Edit:** Glossary/§7/§12/legacy mapping/tests: state `started_by_app=0` rows never auto-stopped (or explicit exception if preserved), restrict override, align tests.

### 16. `abandoned`/`outcome_unknown` deadlock self-exit/doctor; no resolution action - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-10`)
*   **Affected Scope:** §2 175; §7 254; §9 272/275; §11 301; Open Questions 68.
*   **Discrepancy Description:** Abandoned resource remains "owned", blocking CLI self-exit and keeping doctor unhealthy forever; no acknowledgement/resolution verb.
*   **Rationale:** Permanent operational deadlock after irreversible delete failure.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define active-work states for self-exit/doctor, add explicit resolution/acknowledgment/retry action with audit, specify steady-state after permanent failure.
*   **Proposed Edit:** §2/§7/§9/§11/§12/tests: distinguish abandoned from active work for exit/health, add resolve/ack action (or `config.destroy_instance` retry/ack contract) with audit and tests.

### 17. Explicit no-key sentinel lost after server restart - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-11`)
*   **Affected Scope:** §5 223-225; §13 333.
*   **Discrepancy Description:** Sentinel source `none` has no post-restart rule; if treated like non-override/absent, retry may fall through to stored/default keys.
*   **Rationale:** Violates explicit no-key contract and secret fallback safety.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Persist sentinel source explicitly and define post-restart resolution as no-key/no-fallthrough or typed failure; test restart/retry.
*   **Proposed Edit:** §5/§13/items 14/40/tests: record/recognize `none` binding, never fall through; add test.

### 18. Alternatives omit server-generated manifest option and rely on author-decision references; custodian gate undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-12`), `egm-zoom-out` (`zoom-4-5`), `egm-inventive-catalyst` (`inventive-4-2`)
*   **Affected Scope:** Alternatives 343-441; §3 181/303; `concepts_brief.md` 71; Risks/NFR custodian gate.
*   **Discrepancy Description:** Hand-maintained SPECS vs brief's recommended server-generated versioned manifest not evaluated; Alternatives E/O cite author decisions rather than trade-offs. Custodian release gate is named but undefined (no doctor check/release checklist or one-shot guard).
*   **Rationale:** Alternatives Rule; undefined release condition.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Add server-manifest alternative and concrete E/O trade-offs; define custodian gate (doctor exit-9/checklist) or one-shot lease guard, or remove gate claim. Also resolve SPECS duplication (see issue 20).
*   **Proposed Edit:** Alternatives add entry; rewrite E/O reasons technically; define custodian release gate in §9/§10/Risks/verification or add one-shot guard plan.

### 19. Vast contract fixture/record and test targets missing; spike missing stop/suspend verification - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-4-3`), `egm-codebase-details` (`codebase-4-6`), `egm-inventive-catalyst` (`inventive-4-3`)
*   **Affected Scope:** Open Questions 66-68; §7 254-256; items 12/17/44/62/90/109; phase gate; `tests/fixtures/`.
*   **Discrepancy Description:** `tests/fixtures/vast_delete_contract.json` required but no target item/collection; docs record item 17 created Phase 6 after Phase 5 gate; fallback decision table absent; stop/suspend contract unverified while "stop+alert" fallback assumes stop. `validate_request_text` tests name no file.
*   **Rationale:** Missing gate artifacts/allowlist and undefined fallback path.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Add target item for fixture with schema/acceptance, move/split doc item 17 before Phase 5, add outcome-keyed fallback table, extend spike to stop/suspend or state alert-only, add test file target for request_json validation.
*   **Proposed Edit:** Target Files add items for fixture and validation test; item 17 split; §7/Open Questions/items 44/62/90 add fallback table and stop/suspend spike result.

### 20. `ActionSpec.async` keyword, ownership, strict_specs seam, and complete 101-row mapping missing - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-5`), `egm-implementation-readiness` (`readiness-4-5`, `readiness-4-13`), `egm-zoom-out` (`zoom-4-5`)
*   **Affected Scope:** §3 181-205; items 6/23/24/70/97; item 24 line 633; `web/registry.py` 82.
*   **Discrepancy Description:** `async` is a Python keyword; item 6 vs item 23 ownership of ActionSpec contradictory; `strict_specs` passed by app.build but Controllers constructs Registry without seam; no complete 101-row mapping table; `result_projection` mixes verbs/actions and lacks shape; `mutates_shared_state` undecided; `optional` fields for new actions not enumerated; hand-maintained SPECS duplicates registry.
*   **Rationale:** Registration cannot be implemented as written; catalogue contract incomplete.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Rename field (`is_async`), define single owner/constructor strictness (`Registry(strict_specs=...)` in production Controllers), add complete mapping table and optional field types/defaults, decide mutates_shared_state/result_projection, and evaluate deriving catalogue from Registry vs generated manifest (see issue 18).
*   **Proposed Edit:** §3/items 6/23/24/70/97: rename field; declare ActionSpec owner in actions.py/actions registry while action_catalog.py holds serialized data or generated; specify Registry constructor flag and app wiring; add 101-row table/field shapes; remove alternatives.

### 21. `editor_rev_stale` incompatible with unchanged page and `set_prompt` lacks rev; downgrade verb/doctor conflict - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-10`, `codebase-4-7`), `egm-style` (`style-4-4`), `egm-design` (`design-4-14`)
*   **Affected Scope:** §8 264; §10 282/450; §11 295; §12 323; item 2; item 37; `editor-page.ts` 118-132; `web/pages/editor.py` 47/128-149/190-196.
*   **Discrepancy Description:** `set_prompt` has no rev and page sends no rev; making stale set_json `ok:false` changes unchanged page dialog behavior. `sacli downgrade check` is absent from verb surface/§12/item2 and `doctor` is said to refuse but has no non-terminal-work check/exit semantics.
*   **Rationale:** Page compatibility and verb contract break.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Limit revision stale typed outcome to CLI path/add optional rev field only if page-compatible; keep page stale response compatible (`ok:true` warning/status) or add UI change; define downgrade check as a real verb/row/exit or fold into `doctor` with explicit non-terminal check and exit rule.
*   **Proposed Edit:** §2/§8/§10/§11/§12/items 2/7/37: specify revision mechanism/page-compatible response; add `downgrade check` verb or remove and extend doctor contract with exit code/check id.

### 22. Target resolver vs existing `plan_route`/controllers; `config.start_group` active profile source; predicate undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-11`, `codebase-4-13`), `egm-implementation-readiness` (`readiness-4-14`)
*   **Affected Scope:** §3 202; §4 217; §6 245; §7 256; §13 339; Glossary 78; item 28 653; item 29 658; `web/controllers.py` 300-339/207-241; `profiles.payload_unets`.
*   **Discrepancy Description:** Existing shell.generate still calls `_dispatch_refusal`/plan_route; items don't remove/change it. `config.start_group` says active profile without saying persisted `profiles.active` vs in-memory `shell.profile` (CLI uses persist=false). "graph capability" not defined (profile carries checkpoints/family, no node classes).
*   **Rationale:** New resolver bypassed in practice; could start wrong group; ambiguous capability predicate.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Specify controller changes, active profile source (shell.profile bound), and exact predicate (required unets subset of profile.checkpoints; Vast mapping).
*   **Proposed Edit:** §3/§6/§13/items 28/29/40: remove/redirect `_dispatch_refusal`/plan_route for generate; define start_group target source; define capability comparison and Vast capability.

### 23. Page-channel `shell.generate` pending/id/action_done semantics unspecified - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-12`)
*   **Affected Scope:** §13 337; §11 305; `web/engine.py` 77-85; `studio-store.ts` 112-116/174-192.
*   **Discrepancy Description:** Page expects pending:true, id, and action_done clearing busy key; if new enqueue reply pending:false page clears flight early; if true observer must reproduce action_done shape and _generated per-press history row.
*   **Rationale:** Unchanged page breaks busy-state/duplicate-generate behavior.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Preserve page-channel pending/id/action_done contract explicitly; page completion observer must emit matching event shape and history row; test page behavior.
*   **Proposed Edit:** §11/§13/items 28/100/tests: specify page-channel enqueue reply and action_done event/reply shape, busy flag lifecycle, completion observer/history row; add regression test.

### 24. Same facts in two stores/transactions; dual destruction authority - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-4-6`)
*   **Affected Scope:** §1 166; §10 281; §6 236/240; §7 254; items 29/43/44.
*   **Discrepancy Description:** SQLite settings + JSON profile delete claimed same confirmed transaction though SQLite cannot roll back JSON; resources.destroy_state vs studio-vast.json destroyed row are two authorities.
*   **Rationale:** Split-brain on crash/destroy failure.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Choose one authority per fact: keep CLI options with profile or SQLite; derive studio-vast destroyed from resources or drop; define compensation/order; reuse vast.reconcile complete-listing rule.
*   **Proposed Edit:** §6/§10/items 29/43/44: declare authority and delete/transaction/compensation order; reconcile destruction state one-way; tests.

### 25. `not_found` / `original_expired` / storage-migration kinds unmapped (see issue 12) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-4-8`), `egm-readiness` (`readiness-4-7`)
*   **Affected Scope:** §8 264/267; §11 295; §13 335; §12 316-317.
*   **Discrepancy Description:** repeated in issue 12; `not_found` HTTP/CLI kind conflict; whether status unknown exits 0 or non-zero and whether original_expired is result or error undefined.
*   **Rationale:** Machine error contract incomplete.
*   **AI Suggestion:** PROPOSE FIX (covered by issue 12)
*   **Justification:** see issue 12.
*   **Proposed Edit:** see issue 12.

### 26. Blocking `generate` schema either/or and CLI flag/shape gaps - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-style` (`style-4-5`), `egm-codebase-details` (`codebase-4-9`)
*   **Affected Scope:** §11 301; CUJ1 111; §12 314-319; item 2.
*   **Discrepancy Description:** blocking generate either adds `{terminal_state,result_path,error}` or returns full status; CUJ1 says `state`; `queue cancel` positional vs flag/`--select`; import knobs flags unnamed; `call --no-wait` semantics undefined; help flag types/defaults missing.
*   **Rationale:** Ambiguous machine contract.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Choose full terminal status projection; define flags/types/defaults semantics.
*   **Proposed Edit:** §11/§12/CUJ1/item2: pick full status projection and align CUJ1; define cancel/retry syntax, import knobs, call --no-wait, flag schema.

### 27. CUJ 3 says "returned an error" fails terminal, conflicting with busy retry - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-style` (`style-4-6`)
*   **Affected Scope:** CUJ3 123; Glossary 84; §6 246.
*   **Discrepancy Description:** CUJ3 overbroad; busy 502/503/520-523 are retried.
*   **Rationale:** Contradicts retry loop.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Say "payload or graph error fails terminal"; leave busy retry rule.
*   **Proposed Edit:** CUJ3 line 123.

### 28. "Peak bound unconditional" contradicted by manual rent/overrides/unknown - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-style` (`style-4-7`)
*   **Affected Scope:** Risks 461; NFR 448; §3 210.
*   **Discrepancy Description:** risk row says overrides/outcome_unknown/abandoned add exposure and manual rent lacks stored policy; "unconditional" unsupported.
*   **Rationale:** Cost claim overbroad.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** State exact condition (default-policy autostart under stored max_price/4 owned/2h ceiling) and manual/override exposure outside; align manual rent price basis.
*   **Proposed Edit:** Risks/NFR/§3: restate conditional bound and per-call manual ceiling basis.

### 29. Glossary/behavior definitions and CLI semantics gaps - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-4-1`, `comprehension-4-2`, `comprehension-4-3`, `comprehension-4-7`, `comprehension-4-8`, `comprehension-4-9`, `comprehension-4-10`), `egm-style` (`style-4-3`, `style-4-12`, `style-4-13`)
*   **Affected Scope:** Glossary 75/78/97/103; §3 190/202-209; §11 289/297; §5 223; §8 263; item 4/86.
*   **Discrepancy Description:** Policy terms (Salad group policy vs Vast replace block, widening diff) undefined; `confirmed` isn't in wire request (only confirm token); `--confirm yes/all` multi-step and interaction with `--confirm-token` undefined; parsed-invocation rule for argv errors/--json missing; glossary symbols lack behavior definitions; keys-file+env coexist/precedence/no-key interaction unclear; auth no-restart exit 6 should be conditional on running server; prompt says no structured callback though existing confirm effect is structured text; "every operation" overstates GET routes; "not just thin shim"/future depend wording; revision archaeology/EGM terms/duplicate help sentence/item 98 stale/Decision revisions misstates brief.
*   **Rationale:** Comprehension/self-containment and precise CLI behavior.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define policy objects/widening; state confirmed is server-derived; define confirm yes vs all vs token precedence; define parsed invocation/early argv JSON; add symbol behavior notes; keys/env precedence; fix wording/terms.
*   **Proposed Edit:** Glossary/§3/§5/§8/§11/§12/Problem/Overview/items: add definitions and rules; conditional auth exit6; rewrite imprecise clauses; remove archaeology/duplicate/item98 redundancy; correct Decision revisions note.

### 30. Windows path resolution and `%LOCALAPPDATA%` relocation undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-4-6`), `egm-zoom-out` (`zoom-4-11`), `egm-design` (`design-4-17`)
*   **Affected Scope:** Overview 11; §1 166; §2 173; item 5 538; §10 281.
*   **Discrepancy Description:** `~/.config/salad` expansion on Windows and local-disk check path undefined; refusal names `%LOCALAPPDATA%` with no override/relocation mechanism.
*   **Rationale:** Windows agents cannot implement/use roamed-profile alternative.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define config-root resolution and env/config override or standard local root (`SALAD_STUDIO_HOME`/`%LOCALAPPDATA%`), used consistently; document migration.
*   **Proposed Edit:** §1/§2/items 5/11/42/tests: define `~` expansion, root override/env, local-disk test path/relocation.

### 31. Long compound bullets and duplicated normative statements reduce implementation clarity - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-style` (`style-4-9`, `style-4-10`)
*   **Affected Scope:** §2 172/173/175; §10 281; §11 301; representative repeated rules throughout.
*   **Discrepancy Description:** 1500-2500 char bullets bundle unrelated decisions; normative rules restated in multiple sections with wording drift.
*   **Rationale:** Scanability/drift; same rule should appear once canonically.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** State each normative rule in canonical section and reference elsewhere; split compound bullets into sub-bullets/tables; fix dangling phrase at 175.
*   **Proposed Edit:** §2/§10/§11 and repeated sections: split bullets, consolidate canonical statements/references.

### 32. Confirmation/preflight read-only provider lookups vs zero provider side effects wording - Severity: Nit
*   **Reviewer Lenses / IDs:** `egm-design` (`design-4-19`)
*   **Affected Scope:** §3 206-207; §7 256; CUJ1 111.
*   **Discrepancy Description:** `--confirm no` promises zero provider side effects, but offer/price preview resolution requires read-only provider listing/search.
*   **Rationale:** Ambiguous guarantee over read-only calls.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define preflight may perform read-only provider lookups with bounds, no mutations/spend; align wording/tests.
*   **Proposed Edit:** §3/§7/CUJ1: distinguish read-only provider lookups from side effects, timeouts/failure behavior; tests.

### 33. Provider adapter/cross-provider failover scope (CONTEST — user-settled v1 scope) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-4-4`)
*   **Affected Scope:** §1 165; §6 245/339; §7 253-256; CUJ3; items 12/40/50/90.
*   **Discrepancy Description:** Reviewer proposes removing cross-provider failover and separate lifecycle protocol until a second provider exists.
*   **Rationale:** Simplicity/reuse.
*   **AI Suggestion:** CONTEST
*   **Justification:** `concepts_brief.md` Key Decisions (lines 203-220) explicitly keep provider-agnostic failover and Vast in v1 (user decision); `provider_adapters.py` was scoped to share `ADAPTERS` keys, and Alternative O records the trade-off. Re-open only if user changes v1 scope. (If wording "no second protocol" is disputed, adjust claim to "one lifecycle boundary over shared adapter keys" in issue 20.)
*   **Proposed Edit:** none (settled); optional wording clarification.

### 34. Audit outbox pipeline overbuilt (CONTEST — settled round 3) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-4-7`)
*   **Affected Scope:** §9 269-276; item 16; item 48.
*   **Discrepancy Description:** Transactional outbox/exporter/rotation pipeline for local writer; reviewer proposes single synchronous JSONL append.
*   **Rationale:** Simplicity.
*   **AI Suggestion:** CONTEST
*   **Justification:** Round 3 issue 52 settled this: outbox gives fail-closed pre-effect audit in the same SQLite transaction; retained per user scope and brief audit decision. Re-open only if user drops fail-closed guarantee.
*   **Proposed Edit:** none (settled).

### 35. Admission limits/rate identity/budgets/health telemetry premature (CONTEST — accepted scope) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-4-8`)
*   **Affected Scope:** §9 276; NFR 448; §13 331; items 10/99/105; Risks 461.
*   **Discrepancy Description:** Multiple limits/health thresholds for one-user server; reviewer recommends at most one pending cap.
*   **Rationale:** Simplicity.
*   **AI Suggestion:** CONTEST
*   **Justification:** Admission limits/health/observability closure are recorded user scope decisions (concepts_brief lines 166/214-216) and round 3 already narrowed health to required counters/control-plane worker; remaining limits bound agent loops in the stated problem. Keep; specify values via issue 5.
*   **Proposed Edit:** none (settled); values in issue 5.

### 36. Invocation lock state machine overbuilt (CONTEST — accepted concurrency decision) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-4-9`)
*   **Affected Scope:** §4 213-219; items 8/93; Risks 464.
*   **Discrepancy Description:** FIFO/fencing/TTL machinery for one core thread; reviewer proposes a single holder flag.
*   **Rationale:** Simplicity/reuse.
*   **AI Suggestion:** CONTEST
*   **Justification:** Per-invocation FIFO lock + snapshot/restore is a Key Decision in concepts_brief line 206; round 3 added bounded UI priority/overflow/fencing rules and tests needed for crash/pause safety. Keep; only clarify UI priority wording (issue 37).
*   **Proposed Edit:** none (settled); definition of priority/UI path in small cleanup.

### 37. Small factual/contract/nit cleanup - Severity: Nit
*   **Reviewer Lenses / IDs:** `egm-structural` (`structural-4-2`..`structural-4-11`), `egm-style` (`style-4-11`..`style-4-15`, `style-4-17`, `style-4-18`), `egm-readiness` (`readiness-4-10`..`readiness-4-14`), `egm-codebase-details` (`codebase-4-5` partial, `codebase-4-14`, `codebase-4-15`, `codebase-4-16`), `egm-design` (`design-4-13`..`design-4-18`), `egm-comprehension` (`comprehension-4-9`, `comprehension-4-10`), `egm-zoom-out` (`zoom-4-10`..`zoom-4-12`)
*   **Affected Scope:** scattered lines/items: 66, 165, 172, 175, 181, 183, 190, 202, 223, 225, 245, 253, 261-283, 287-305, 331, 441, 498-509, 538, 573-578, 593, 603, 613, 718, 738, 758, 793, 998, 1035-1053, 1062-1074.
*   **Discrepancy Description:** Remaining small defects: Phase 0 cites §13 for exit tables; constants listed as prose not table; heading casing/H4 asymmetry; mixed bullet markers; inconsistent horizontal rules; duplicated `--help --json` sentence; Decision revisions paragraph inside Alternatives; item 39 gap unexplained; item 98 "Add to Additional Resources" redundant; revision archaeology ("round-2", "issue rule", EGM); stale `concepts_brief` mention; `per issue rule`; `migration:tokens_imported` duplicate of marker file; UI priority "one UI step" undefined; manual rent ceiling basis; `strict_specs` injection seam; graph capability predicate; `model_catalog.py` token readers not in scope list; item 57 `--restart` not entrypoint flag; page start not taking spawn lock; page drain abort/resume undefined; doctor fingerprint mismatch; `--confirm` semantics; `tests/fixtures` missing; docs stale.
*   **Rationale:** Mechanical/contract cleanup; several are substantive nits that become decisions if left.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Fix concrete items listed; DECLINE pure formatting-only items (bullet markers/horizontal rules/heading case/revision archaeology/prose phrasing) as copy-edit; decide substantive nits (migration marker key removal, UI priority numeric rule, manual rent ceiling basis, strict_specs constructor seam, model_catalog scope, item 57, spawn lock for page launch, drain abort behavior, Decision revisions correction).
*   **Proposed Edit:**
    *   Phase 0/module map: cite §8/§11 for exit tables; render §13 constants as a real table; add item 39 placeholder note; remove item 98 "Add to Additional Resources" repeat; fix item 57 remove `--restart`; add `model_catalog.py` to scope migration or state out-of-scope.
    *   Contracts: remove `migration:tokens_imported` SQLite key or define writer; define UI priority numeric rule and UI acquire/release; define manual rent absolute/per-call ceiling basis; specify `strict_specs` on Registry constructor; define graph capability predicate; specify page launch spawn-lock/re-probe; define drain abort/resume; include running fingerprint in 403/doctor rule; update Decision revisions note to match brief already revised; move Decision revisions paragraph to its own heading; remove revision/process references; drop duplicate schematic sentence.
    *   Formatting-only (bullet markers, HRs, heading casing, long phrase copy) may be DECLINED/copy-edit.

### 38. Crash-recovery custodian release gate undefined; one-shot lease guard alternative - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-inventive-catalyst` (`inventive-4-2`)
*   **Affected Scope:** Risks row one shared server crash; Alternative P; Future Improvements custodian; NFR reliability; §2 self-exit; §8 read-only verbs never spawn.
*   **Discrepancy Description:** Release condition "unattended agents require custodian release gate" names an undefined gate; only cleanup path after crash is later mutating CLI/page start while status/doctor cannot spawn; always-on daemon rejected only, not a one-shot lease-expiry guard.
*   **Rationale:** Unbounded crash billing for unattended agents.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define the gate concretely (doctor check id/exit condition + release checklist/verification) or document a one-shot lease guard (arms on lease creation, wakes at nearest deadline, takes spawn lock, starts headless reconciliation) — choose one and record its trade-offs in Alternative P/Future.
*   **Proposed Edit:** Risks/Alternative P/NFR/§2/§9/verification: define concrete custodian gate condition or one-shot guard plan; if deferring, add doctor check/release checklist and test condition.

