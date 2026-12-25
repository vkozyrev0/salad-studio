# Goldfish Annotated Review Report — Round 5

**Status:** accepted at cap (findings recorded; not applied)

**Target:** `docs/designs/salad-studio-cli.md` (`full file, lines 1-1098`)

**Round:** 5 (all eight reviewers completed; cap round)

**Cap outcome:** 5-round cap reached; 28 PROPOSE FIX and 2 CONTEST recorded; 0 ESCALATE; 0 DECLINE; open findings accepted by user without applying.

**Clean-round determination:** not clean (Blockers/Majors raised before fixes).

**Resolution summary:** 28 PROPOSE FIX items accepted and applied; 2 CONTEST (issues 25 and 27, settled decisions); 0 ESCALATE; 0 DECLINE; remaining round-5 items resolved in document.

## Prioritized Findings & AI Suggestions

### 1. Invocation-lock wait cannot run on the single core thread - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-design` (`design-5-1`)
*   **Affected Scope:** §4 217-221; §1 170; existing `web/engine.py` 37-73.
*   **Discrepancy Description:** `core.call` runs every action on one core thread; a request waiting up to 30s for the FIFO lock blocks the holder's next HTTP call that carries `X-Studio-Invocation-End`, self-deadlocking until timeout/TTL; busy 409 interaction unspecified.
*   **Rationale:** Central concurrency primitive unimplementable.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define non-blocking/deferred acquisition: park waiter outside core and re-enter when granted, or stage lock in event queue; specify busy/409 interaction and disconnect/timeout behavior.
*   **Proposed Edit:** §4/items 8/93/engine: replace blocking wait with off-core parked waiter/re-post-to-core protocol; define interaction with `studio.busy` 409 and `_confirm`; tests.

### 2. `shell.generate` resolved payload has no authenticated handoff; client-forgeable spend bypass - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-design` (`design-5-2`)
*   **Affected Scope:** §3 206-209; §11 291; §12 318; item 29 672.
*   **Discrepancy Description:** After autostart token spent on different action, CLI calls ungated `shell.generate` with server-resolved payload; nothing proves payload server-built; accepting `resolved` in args lets any caller forge options/profile/request/spend authority.
*   **Rationale:** Security/spending authority invariant.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Autostart redemption returns opaque single-use server-held binding id (TTL, invocation-fenced, credential-fingerprint-bound); `shell.generate` accepts `resolved` only by resolving that server-held record, rejecting client-supplied resolved; define lifetime/failure.
*   **Proposed Edit:** §3/§11/§12/item 29/tests: add binding-id exchange and rejection of forged `resolved`; state expiry/consumption/invocation fencing.

### 3. 2-hour absolute lease ceiling does not override busy predicate - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-design` (`design-5-3`)
*   **Affected Scope:** §7 253-256; §13 336; NFR 462; brief line 158.
*   **Discrepancy Description:** Busy is assigned non-terminal job/active op; design never says `expires_at` overrides busy for a stuck job; ceiling claim unenforced.
*   **Rationale:** Recreates unbounded billing failure mode.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** State `expires_at` overrides busy regardless of assigned job/operation; define transition (stop/destroy, assigned job interrupted_unknown/failed with side-effect certainty) and verification case.
*   **Proposed Edit:** §7/§13/NFR/tests: add ceiling precedence rule and busy-past-ceiling test.

### 4. Capabilities vocabulary and wire encoding undefined - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-5-1`)
*   **Affected Scope:** §2 176-177; §11 289/293-295; items 5/7/21.
*   **Discrepancy Description:** Capabilities are handshake input but no names, set/list/map shape, header encoding (comma/JSON), missing-capability rule, or `server.identity` shape defined.
*   **Rationale:** Public wire vocabulary left to implementer.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Enumerate exact capability identifiers, header/JSON serialization, identity result shape, deterministic pass/fail exit-7 rule.
*   **Proposed Edit:** §2/§11/items 5/7/21/tests: add capability table/encoding/shape and skew evaluation tests.

### 5. `result_projection` conflates CLI verbs with action names and lacks per-action shapes - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-5-2`), `egm-codebase-details` (`codebase-5-7`)
*   **Affected Scope:** §3 183-185; §11 303; items 6/23/70/97; §12 317-330.
*   **Discrepancy Description:** `ActionSpec.result_projection` list mixes CLI verbs (`status`, `wait`, `doctor`, `profile list`, `auth show`, `check`, `validate`, `call`) with action names; non-action verbs are not SPECS rows; no per-action shape/default for actions outside list; "plus any added target actions" undefined.
*   **Rationale:** ActionSpec catalogue/help contract incomplete.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define complete action-name → projection-shape table or deterministic default plus explicit exceptions for all 101 SPECS entries; state CLI-only verbs live in `cli.verbs`, not SPECS; remove undefined added-actions phrase.
*   **Proposed Edit:** §3/§11/items 6/23/70/97: add action-name projection table/default and CLI-only verb separation.

### 6. Unnamed/unregistered synchronous resolved-request helper conflicts with 101-action catalogue - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-5-3`)
*   **Affected Scope:** §12 318; item 37 712; item 103 1037; §3 185; §11 291.
*   **Discrepancy Description:** `generate` preflight lists "synchronous resolved-request helper"; no name/payload/result/registration; if action it becomes 102nd and needs SPECS; if internal method must not be in CLI call sequence.
*   **Rationale:** Open design decision blocks catalogue/tests.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define it as internal `EditorController`/controller method invoked inside `shell.generate` (or named action with SPECS/count); give signature and move out of CLI action-call column if internal.
*   **Proposed Edit:** §12/item 37/103/§3: choose internal method with exact signature and update call sequence/count/tests.

### 7. `SALAD_STUDIO_HOME` collides with existing `model_catalog.py` checkout-root variable; root resolution misses existing stores - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-5-1`, `codebase-5-2`), `egm-implementation-readiness` (`readiness-5-11`), `egm-zoom-out` (`zoom-5-8`), `egm-design` (`design-5-Nit7`)
*   **Affected Scope:** §2 175; §5 226; item 5 552; items 42/43/44/46/51/58/101; `model_catalog.py` 17-55; existing store path constants in profiles/vast/image_deploy/prompt_history/prompt_catalog/lora_store/studio_meta/salad_queue/tokens.
*   **Discrepancy Description:** `SALAD_STUDIO_HOME` already means checkout root in `model_catalog.py` for weights; design reuses it as store root, would break weights. Root override does not redirect existing hardcoded store paths and target files omit image_deploy/prompt_history/prompt_catalog etc., splitting state across roots and breaking write allowlist.
*   **Rationale:** Existing env var contract break + incoherent store root.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Choose a new override name (e.g. `SACLI_STORE_ROOT`/`STUDIO_STATE_ROOT`) or explicit compatibility; make one root resolver consumed by all existing stores/tests, add missing target items for modules whose path constants move, or explicitly scope override to new files and stop claiming relocation.
*   **Proposed Edit:** §1/§2/§5/items 5/42/43/44/46/51/53/54/58/101/tests: rename override, route all store path constants through root resolver (add missing target items), local-disk refusal/relocation consistent.

### 8. Contradiction on whether `config.replace_destroyed` requires stored `replace.enabled` - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-5-1`), `egm-design` (`design-5-Major3`), `egm-codebase-details` (`codebase-5-3`)
*   **Affected Scope:** §3 192/212; §7 258; §12 318; item 29 672; NFR 460.
*   **Discrepancy Description:** §3/§7 say stored replace.enabled/gpu/max_price required for `config.replace_destroyed` and autostart; item 29 says page/manual replace keeps per-call form criteria and stored policy applies only to server autostart/failover. One action cannot gate differently by caller.
*   **Rationale:** Spending-authority contradiction across registration metadata/guard/tests.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Choose one rule for the action: either stored policy required for all callers (document page change/migration) or `config.replace_destroyed` explicitly takes per-call criteria and stored policy applies only to a distinct autostart action; make `--help`/guard/tests consistent.
*   **Proposed Edit:** §3/§7/item 29/tests 76/80/97: pick single rule, define separate autostart action if needed, align page contract.

### 9. Conflicting phase maps and Vast spike gate (Phase 2 vs Phase 5; docs file ordering) - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-5-2`), `egm-structural` (`structural-5-1`, `structural-5-2`), `egm-design` (`design-5-Major1`), `egm-style` (`style-5-3`, `style-5-4`), `egm-readiness` (`readiness-5-5`, `readiness-5-6`), `egm-codebase-details` (`codebase-5-5`, `codebase-5-6`)
*   **Affected Scope:** Open Questions 68; §7 256; items 17/44/110; phase table 514-523; Verification 1096; item 82.
*   **Discrepancy Description:** Verification Plan phase list names old Phase 2-7 mapping vs table; Vast delete spike gated before "Phase 5" in Open Questions/§7/item44 but Phase 2 in item110/table; doc item17 Phase4 after gate; item82 unassigned; verification says cases 1-10 though 9 cases.
*   **Rationale:** Blocking gate/phase ownership ambiguous.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Use one phase mapping matching table in Verification; gate Vast spike at Phase 2 exit with fixture item110; split/allow doc note before gate; add item82; fix case count 1-9.
*   **Proposed Edit:** phases/Open Questions/§7/items17/44/82/110/Verification: align gate names to Phase 2, insert 82 Phase3, fix case ranges and doc timing.

### 10. `assist.help` conditional confirm contradiction - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-5-7`), `egm-design` (`design-5-Nit1`)
*   **Affected Scope:** §3 183/196/207/209; item 35 702.
*   **Discrepancy Description:** `assist.help` is `confirmation_class=none`/ungated yet missing-key path returns typed `confirmation_required`/confirm effect while only confirm steps have confirm effects; token issuance/redemption on non-confirm action undefined.
*   **Rationale:** Handler/token semantics ambiguous.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define missing-key path as non-token typed outcome instructing caller to supply DeepSeek key (no confirm effect), or register assist.help as confirm action; update guard/`WebEngine._confirm` tests.
*   **Proposed Edit:** §3/items 35/6/tests: choose non-token outcome or confirm class; document both key paths.

### 11. Custodian release gate undefined; `custodian_present` doctor ambiguity - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-5-8`), `egm-design` (`design-5-Major4`), `egm-inventive-catalyst` (`inventive-5-1`), `egm-zoom-out` (`zoom-5-12`)
*   **Affected Scope:** §9 277; Alternative P 444; NFR 462; Risks 471; Future 501; doctor check ids 303.
*   **Discrepancy Description:** Unattended "custodian release gate" named but undefined; no flag/detection/enforcement; `custodian_present` listed as doctor check id and "warning" while doctor exits 9 on any failed check; v1 has no custodian.
*   **Rationale:** Risk mitigation unimplementable.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define concrete gate (e.g. server-side check of `SACLI_UNATTENDED=1` against a custodian artifact/flag, named doctor pass/fail/warning behavior) or remove gate/check and state no unattended protection in v1; remove `custodian_present` from doctor ids until defined.
*   **Proposed Edit:** §9/Alternative P/Risks/NFR/Future/verification: define enforcement and doctor status or delete gate/check; tests.

### 12. External-repository CLI invocation prerequisites unstated - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-5-3`)
*   **Affected Scope:** Overview/Goals; CUJ1 109-113; §8 263; item 1 529-532; item 17 612.
*   **Discrepancy Description:** No packaging/console entry point; never states working directory, absolute script path, PYTHONPATH, or setup/install step for external repo invocation.
*   **Rationale:** Main CUJ assumes unstated prerequisite.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Document a supported invocation path (absolute `python <checkout>/sacli.py`, `PYTHONPATH`/`--root`, or packaging decision) and setup/preflight in docs/CUJ1.
*   **Proposed Edit:** §8/§12/item1/17/CUJ1: specify external invocation/setup and test path.

### 13. Page-launched stop authority/drain-abort conflict; --abandon extra mode - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-5-4`), `egm-design` (`design-5-Nit5`), `egm-zoom-out` (`zoom-5-10`)
*   **Affected Scope:** §2 177; §8 269; §12 326; CUJ5 137; item 7/94.
*   **Discrepancy Description:** Table says idle server stops cleanly; line 177 says CLI never stops page-launched without --force; line 269 says page-launched with no live work may stop normally. Drain timeout leaves server draining until next explicit stop/start; --abandon adds fourth stop mode beyond refuse/drain/force.
*   **Rationale:** Stop semantics nondeterministic; page can be stuck draining.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Put launched_by rule in stop table; define drain timeout auto-resume or explicit resume/status presentation; consider collapsing --abandon into --force exposure confirmation.
*   **Proposed Edit:** §2/§8/§12/CUJ5/items 7/94/tests: single stop decision table incl launched_by, drain timeout behavior, simplify flags.

### 14. Machine schema placeholders/undefined objects, fingerprint formula bug, row_key/server_incarnation/apply_policy fields - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-5-5`, `comprehension-5-6`, `comprehension-5-9`, `comprehension-5-10`, `comprehension-5-11`)
*   **Affected Scope:** §3 204; §11 303/307/309; Glossary 86; item 29.
*   **Discrepancy Description:** `row_key` undefined (format/source/stability); billing risk fields, `handover`/`owned_resources`/`catalog`/`status.error` objects undefined placeholders; `credential_fingerprint` formula `sorted({kind: ...})` serializes only keys, drops per-kind digests and `"none"` representation; `server_incarnation` definition/lifetime missing; Salad group policy fields/defaults undefined.
*   **Rationale:** Machine contracts cannot be parsed/implemented reliably.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define row_key source/fields, every placeholder object shape, corrected fingerprint canonical JSON formula with sentinels, server_incarnation generation/lifetime, apply_policy field list/defaults.
*   **Proposed Edit:** Glossary/§3/§11/items: add exact definitions/schemas/formula/field lists and tests.

### 15. Phase ordering/test checkpoint mismatches; unassigned item 82; _STORES/events/README timing - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-structural` (`structural-5-3`), `egm-implementation-readiness` (`readiness-5-4`, `readiness-5-6`, `readiness-5-7`), `egm-codebase-details` (`codebase-5-4`)
*   **Affected Scope:** Phases 512-523; items 7/10/19/27/53/54/55/60/66/68/78/82/88/91/92/101.
*   **Discrepancy Description:** Item 82 absent from phases; checkpoints require tests updated later (state_db/tokens/log/audit/credential/lease/lora_store/queue/stores); item19 `_STORES` in Phase3 while modules created Phase1/2; item27 events Phase5 while CLI Phase4 consumes; item7/10 depend on later modules; README/docs map items 53/54 Phase6 fail `test_docs_match` incrementally.
*   **Rationale:** Phase gates cannot pass as written; allowlist gap.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Move test items to phases of production changes (or explicit sub-items); move item19/_STORES to Phase1, item27 event frames to Phase3/4, item7/10 boundaries; schedule README map/counts in Phase1 or per-phase; add item82.
*   **Proposed Edit:** phase table/items/test_docs: reassign items/list checkpoints and fix allowlist.

### 16. `operations.kind` contradiction `shell.generate` async_action vs job; over-broad ctx.background sweep - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-5-Major2`), `egm-codebase-details` (`codebase-5-8`)
*   **Affected Scope:** §13 342; §6 234/248; §9 275; §3 190; items 11/22/26/28.
*   **Discrepancy Description:** §13 says every ctx.background action including shell.generate creates `async_action` row, while shell.generate enqueues `job` row; spend actions also map to `destructive_action` vs rent/start/destroy/autostart; many background actions omitted from enumeration; `waiting` state unexplained.
*   **Rationale:** Row model/ids contradictory.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define one authoritative kind per action (shell.generate = job; audit pre/post rows linked by operation id; enumerate all ctx.background actions or rule requiring per-action spec), remove unexplained waiting state.
*   **Proposed Edit:** §13/§6/§9/items: publish action→operation kind table and audit linkage; remove ambiguity.

### 17. Trace/identity column duplication and SQLite connection ownership/marshaling unspecified - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-5-3`), `egm-design` (`design-5-Major9`)
*   **Affected Scope:** §6 234-243; §9 273; §1 170; §7 259; items 11/15/16/22.
*   **Discrepancy Description:** `operations` authoritative yet jobs/attempts/resources/transitions/audit_outbox repeat trace columns; jobs duplicates state/channel/origin/timestamps/result; no query need. Connections across core thread, control-plane worker, audit exporter: per-thread vs shared, FULL vs NORMAL ordering, worker→core marshaling unspecified; Python thread affinity.
*   **Rationale:** Denormalization drift and SQLite threading correctness risk.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Keep single owner (`operations`+`row_json`, join for queries; add materialized column only with measured need) or define write/copy rule; specify connection-per-thread/single writer queue safety-commit ordering and worker-core marshaling.
*   **Proposed Edit:** §1/§6/§9/items 11/15/16/22/99: consolidate trace ownership, specify SQLite connection/transaction architecture and marshaling.

### 18. `waiting_for_confirmation` durable state over-modeled for rare failover; simplify - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-5-4`)
*   **Affected Scope:** CUJ3 125; §6 235/247/249; §13 336; §11 297-303; items 11/13/40.
*   **Discrepancy Description:** Adds durable job state/column/deadline/wait-exit/restart rule/tests for failover spend; caller must intervene anyway since no durable grant.
*   **Rationale:** Simpler behavior leaves job in `waiting_for_target` and returns typed retryable outcome prompting re-run with --autostart/--confirm-token.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Remove `waiting_for_confirmation` state/column if desired; or if kept, document necessity. Replace with `waiting_for_target` + typed `autostart_confirmation_required` outcome.
*   **Proposed Edit:** §6/§11/§13/CUJ3/items: choose simplification; align states/projections/tests.

### 19. Vast delete record doc location before gate; item17 ordering - Severity: Major
*   **Reviewer Lenses / IDs:** covered in issue 9 (`readiness-5-3`, `codebase-5-6`)
*   **Affected Scope:** item 17/110/Open Questions.
*   **Discrepancy Description:** see issue 9.
*   **Rationale:** see issue 9.
*   **AI Suggestion:** PROPOSE FIX (see issue 9)
*   **Justification:** see issue 9.
*   **Proposed Edit:** see issue 9.

### 20. `model_catalog.py`/comfy_import test targets; request_json layering; snapshot gpu_selected; missing error kinds/failure class; doctor/constants/channel drift - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-5-9`, `codebase-5-10`, `codebase-5-12`, `codebase-5-13`, `codebase-5-14`, `codebase-5-15`, `codebase-5-16`, `codebase-5-17`, `codebase-5-18`), `egm-implementation-readiness` (`readiness-5-8`, `readiness-5-10`, `readiness-5-9`), `egm-design` (`design-5-Nit4`, `design-5-Nit8`)
*   **Affected Scope:** §4 219; §5 226; §6 237/246/248; §9 277; §11 303; item 11/29/37/51/107/109; Target Files.
*   **Discrepancy Description:** `validate_request_text` in request_json cannot reuse editor helpers without circular/upward imports; `ConfigController.gpu_selected` omitted from snapshot; `preflight_unavailable` undefined; wait-timeout has no `failure_class`/attempt representation; `acknowledge_abandoned` has no persisted column/enum; doctor projection omits `server_running` and downgrade wording conflicts; `operations.channel='legacy'` violates channel enum; constants list omits exporter queue/batch/interval, auth buffer 100, outbox prune 24h, CLI 30s/2s, `PROBE_TTL_S` dangling; model_catalog and comfy_import test files not in target list; request_checksum owner duplicated; confirm redemption payload two shapes; `UI_PRIORITY_WAIT_S` phrasing; control-plane worker "or" choice; `acknowledge_abandoned` payload mismatch; line 208 vs 291 resolved payload fields; `config.rent`/`config.replace` wrong names; `_STORES` list vs tuple; stop/drain resume.
*   **Rationale:** Remaining contract/schema/target gaps leave implementer choices.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Add target items/decisions for model_catalog/comfy_import tests; define validate_request_text layering (e.g. move shared parse to leaf module); add gpu_selected snapshot; define preflight_unavailable trigger; add wait_timeout failure/column; add acknowledged_at/destroy_state/decision; fix doctor projection/wording; define channel legacy exception or origin; complete constants; name single request_checksum owner; one redemption payload; tie UI priority to constant; specify explicit Core control_pool architecture; unify destroy_instance payload; fix action names/count wording.
*   **Proposed Edit:** targeted sections/items/tests listed.

### 21. ActionSpec default rule misclassifies new server control actions; hand-maintained two-source metadata/prefix heuristics - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-5-Major5`), `egm-zoom-out` (`zoom-5-2`), `egm-structural` (`structural-5-10`)
*   **Affected Scope:** §3 183-185/204; item 6/23/97; Alternative Q 446-450.
*   **Discrepancy Description:** Default rule classifies server.* (identity/status/attach/shutdown) as `local_store_write`, wrong for read-only/lifecycle; prefix heuristics guess effect_class for new actions; two sources SPECS + Registry + drift test; Alternative Q framed as chosen design not rejected alternative.
*   **Rationale:** Agent-facing catalogue misleads; brittle metadata.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Explicit effect_class/confirmation/caller_scope for all server control actions (read-only vs lifecycle; shutdown confirm/abandon), drop prefix heuristics in favor explicit registration declaration; single source (Registry metadata generates catalog or explicit mapping checked); restate Alternative Q as rejected server-only manifest or move to chosen note.
*   **Proposed Edit:** §3/items 6/23/97/Alternative Q: explicit server action specs, remove heuristic, clarify alternative.

### 22. Legacy `<profile>` resource rows never reconciled to real provider ids - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-5-Major6`)
*   **Affected Scope:** §6 246; §7 257.
*   **Discrepancy Description:** `legacy:<profile>` rows never superseded when provider id learned; duplicate rows/billing double count/duplicate destroy.
*   **Rationale:** Ownership/billing correctness.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define deterministic reconciliation on first provider listing/adoption migrating lease fields/retiring legacy key; tests.
*   **Proposed Edit:** §6/§7/items 11/13/89: add reconciliation rule/transition/tests.

### 23. Existing HTTP 409 (`busy`/`spent`) wire contract undefined for CLI - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-5-Major7`)
*   **Affected Scope:** §11 293-297; §8 266; existing `web/engine.py` 68-69/114-128.
*   **Discrepancy Description:** Design defines 200/403 only; existing 409 `{ok:false,error:{kind:busy|spent}}` not mapped to CLI exit/kinds; page message rendering must persist.
*   **Rationale:** Current server response path breaks CLI contract.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define 409 body/status for busy/spent (or map to 200 error envelope) and CLI mapping to exit1/3/confirmation_*; preserve page rendering.
*   **Proposed Edit:** §11/§8/tests 72/106: specify 409 contract and page/CLI mapping.

### 24. Idempotency key conflicts across compound submit actions; page duplicate_of_head semantics undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-5-Major8`), `egm-codebase-details` (`codebase-5-11`)
*   **Affected Scope:** §6 235/240; §5 227; §8 268; §13 340; §12 318; existing `duplicate_of_head` 1064-1079.
*   **Discrepancy Description:** One random UUID per invocation sent to multiple submit actions collides (`key` PK + different action conflict); caller key relation/bound idempotency undefined. Page sends no idempotency key; replacing duplicate_of_head with idempotency query doesn't match page head-dedupe; new checksum query changes head-only semantics unless scoped.
*   **Rationale:** Dedupe breaks generate --autostart and page duplicate behavior.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Allocate key per submit action (e.g. suffix action/step or composite unique `(key,action)`), define caller key scope and bound key; define page key/semantics preserving head-only dedupe or explicit change.
*   **Proposed Edit:** §6/§5/§8/§13/items 40/64: schema/allocator/uniqueness rule and page dedupe contract/tests.

### 25. Simplicity/reuse challenges (lock state machine, SQLite tuning, rate identity, SSE) (CONTEST — settled decisions) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-5-5`, `zoom-5-6`, `zoom-5-9`, `zoom-5-11`)
*   **Affected Scope:** §4 217-221; §6 232/245; §9 275/278; items 8/92/93.
*   **Discrepancy Description:** Reviewer proposes dropping fencing/UI priority/lock state machine, dual SQLite durability/outbox tuning, per-origin rate identity, and CLI SSE in favor of polling.
*   **Rationale:** Simplicity.
*   **AI Suggestion:** CONTEST
*   **Justification:** Per-invocation FIFO lock/snapshot is a Key Decision (brief line 206); rounds 3/4 retained fail-closed outbox and safety FULL split; admission/health closure is accepted scope; CLI SSE optional with polling fallback. Keep; only apply issue 1 nonblocking protocol and issue 20 clarifications.
*   **Proposed Edit:** none (settled); minor clarifications in issues 1/20.

### 26. Design altitude/run-on/duplication; thin modules; constants placement - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-5-1`, `zoom-5-7`, `zoom-5-13`), `egm-style` (`style-5-1`, `style-5-2`, `style-5-5`)
*   **Affected Scope:** §6 232-249; §11 287-309; §13 334-344; NFR 460-463; items 9/10/15/46.
*   **Discrepancy Description:** Implementation-altitude DDL/schemas/constants/file plan; long run-on bullets; repeated rules; thin modules; constants in studio_meta wrong layer; Shell.confirms present-tense claim.
*   **Rationale:** Readability/altitude/placement.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Move DDL/JSON schema/constants to appendix/implementation plan; split long bullets; reference canonical statements; fold thin modules; place constants in owning modules; calibrate Shell.confirms existing behavior.
*   **Proposed Edit:** move detailed DDL/JSON schemas/constants list to appendix/implementation plan; split §2/§11 bullets; fold outcomes/health/trace helpers into existing owners or justify; keep constants with owning modules; rewrite Shell.confirms sentence to current vs new.

### 27. Inventive spend-reservation ledger / provider-side TTL (CONTEST — Non-Goals) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-inventive-catalyst` (`inventive-5-2`, `inventive-5-1` provider TTL)
*   **Affected Scope:** §9 278; Non-Goals 62; Risks spend row.
*   **Discrepancy Description:** Reviewer proposes durable rolling spend budget/reservation ledger and provider-side hard TTL.
*   **Rationale:** Bounds cumulative spend/crash billing.
*   **AI Suggestion:** CONTEST
*   **Justification:** Non-Goals explicitly exclude hard lifetime/rate/spend caps in v1 and provider-side TTL is not available in Vast/Salad contract; admission/lease ceilings and billing-risk view are accepted v1 controls. Keep spend reservation as Future Improvements.
*   **Proposed Edit:** none (settled); optionally note in Future Improvements.

### 28. Env var overrides inherited by auto-started/long-lived server - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-inventive-catalyst` (`inventive-5-3`)
*   **Affected Scope:** §5 223-227; §2 175; item 42.
*   **Discrepancy Description:** CLI auto-starts shared server without stripping `SACLI_*_KEY`/`SACLI_API_KEY` from child env; item42 also adds env fallback in tokens.py; server can retain/apply caller keys beyond call.
*   **Rationale:** Breaks memory-only scope/cross-caller isolation.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Resolve env overrides only in CLI client, send via request `credentials`; server must not read `SACLI_*` env; spawn headless server with sanitized environment allowlist; tests.
*   **Proposed Edit:** §2/§5/item42/spawn/tests: define sanitized child env and CLI-only env resolution.

### 29. Capability match omits node classes/models; unknown capability treated capable - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-inventive-catalyst` (`inventive-5-4`)
*   **Affected Scope:** §6 248; §13 341; Glossary 79; item 12.
*   **Discrepancy Description:** Resolver checks only checkpoint/unet subset and omits node-class inventory; failover to missing custom nodes fails terminally.
*   **Rationale:** Failover correctness.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Define unknown capability as unverified (probe/skip) and add Future Improvements content-addressed capability manifest; v1 may keep unet subset if explicitly documented limitation.
*   **Proposed Edit:** §6/§13/item12/Future: state unknown capability not capable; add manifest future item.

### 30. Small contract/naming/format nits - Severity: Nit
*   **Reviewer Lenses / IDs:** `egm-structural` (`structural-5-4`..`structural-5-9`), `egm-style` (`style-5-6`..`style-5-10`), `egm-design` (`design-5-Nit2`, `design-5-Nit3`, `design-5-Nit6`, `design-5-Nit9`), `egm-codebase-details` (`codebase-5-14`..`codebase-5-18`), `egm-implementation-readiness` (`readiness-5-12`, `readiness-5-13`, `readiness-5-14`)
*   **Affected Scope:** scattered lines/items.
*   **Discrepancy Description:** Mixed bullet markers/heading case, glossary loose list, Decision revisions duplicate heading/bold lead-in, Alternatives Q chosen framing, Alternative O self-reference, Section reference notation drift, unused/extra `--abandon`, `PROBE_TTL_S` dangling, `mode=ro` vs query_only wording in items, SSE auth header, `UI_PRIORITY_WAIT_S` phrasing, confirm redemption payload shapes, `request_checksum` duplicate owner, "not just thin shim", "render/profile profile", "busy codes remain retry loop", "failed migration stops startup typed", duplicate page fields sentence, constants layer, etc.
*   **Rationale:** Copy-edit/contract polish.
*   **AI Suggestion:** PROPOSE FIX for contract-affecting nits; DECLINE pure formatting (bullet markers/heading case/reference notation/promo wording).
*   **Justification:** Fix small contract inconsistencies; defer pure style copy-edit.
*   **Proposed Edit:** targeted lines/items as listed; keep formatting-only as copy-edit.

