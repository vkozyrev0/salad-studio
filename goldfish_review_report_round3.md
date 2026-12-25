# Goldfish Annotated Review Report — Round 3

**Status:** resolved

**Target:** `docs/designs/salad-studio-cli.md` (`full file, lines 1-1038`)

**Round:** 3 (all eight reviewers completed; `egm-codebase-details` completed via retry after its first session stalled)

**Resolution summary:** 50 PROPOSE FIX items accepted and applied (issues 1-50); 0 ESCALATE; 1 CONTEST (issue 52, audit outbox settled in round 2); 1 DECLINE (issue 51, formatting nit); 0 unaddressed.

**Clean-round determination:** not clean (multiple Blocker and Major findings; decided before fixes).

## Prioritized Findings & AI Suggestions

### 1. Static API key escalates to `tokens.reveal` via `server.attach` page token - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-1`), `egm-inventive-catalyst` (`inventive-3-1`)
*   **Affected Scope:** §2 lines 159-160; §3 lines 174, 189; §11 lines 278, 292; NFR line 426; Risks line 438; CUJ 5.
*   **Discrepancy Description:** Design claims `tokens.reveal` is page-only and rejects static keys (`page_only`), but `server.attach` takes the static key and returns the page URL with the per-run page token; a static-key holder can attach, present the page token, and reveal raw stored provider keys.
*   **Rationale:** The claimed boundary is unenforceable.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Same-user processes can already read the token store directly; state truthfully that the static key is a master credential, remove the false "not raw token reveal" claim, keep `page_only` as a named-verb/UX guard only, audit reveal, and test/demonstrate the path.
*   ***Proposed Edit:*** §2/§3/§11/NFR/Risks/CUJ5/items 21,28,82,86,94,106 and verification cases 1/3/4: document static key as master credential; remove claim; add reveal audit + test; if strict separation needed it requires a non-API browser capability (out of scope).

### 2. Reply envelope breaks the unchanged Angular page - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-3-2`), `egm-codebase-details` (`codebase-3-12`)
*   **Affected Scope:** §11 lines 280, 282, 292; Verification 1033; `ui/src/app/core/models.ts`, `studio-store.ts`, `api.ts`, `web/engine.py`.
*   **Discrepancy Description:** New envelope makes `error` an object and omits `page`, `action`, `pending`, `shell`, `errorDetail`; unchanged page reads `error` as dialog string, reads those fields, and checks `body.error.kind==="unauthorized"`.
*   **Rationale:** Page cannot work with new shape; no UI targets.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Keep existing page 200 fields/types; extend `errorDetail`; CLI reads `errorDetail`; keep 403 shape.
*   ***Proposed Edit:*** §11/items 21,22,72,75,106: retain `page`/`action`/`pending`/`shell`/`busy`/`effects`/`state` and string `error`; extend structured `errorDetail` with new fields; HTTP 403 stays `{"error":{"kind":"unauthorized"}}`; add page compatibility test.

### 3. Phase plan omits item 22 (`web/engine.py`), counts wrong, Phase 1/2 test inverted - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-6`), `egm-structural` (`structural-3-1`), `egm-implementation-readiness` (`readiness-3-1`), `egm-codebase-details` (`codebase-3-1`), `egm-comprehension` (`comprehension-3-12`)
*   **Affected Scope:** Phases 475-488; item 22 lines 599-602; item 94 lines 954-957; risk 442.
*   **Discrepancy Description:** Claim every item 1-106 except 39 appears once, but item 22 appears in no phase; table totals 104; Phase 1 checkpoint runs `test_web_server_actions.py` created in Phase 2 (item 94).
*   **Rationale:** Phase 2 engine gate cannot pass; coverage claim false.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add item 22 (or split per phase), fix counts, align item 94.
*   ***Proposed Edit:*** Phase table/intro/risk: add item 22 to Phase 2 or split engine sub-items; move item 94 to Phase 1 or drop its Phase 1 reference; correct totals after target additions; add mechanical coverage check.

### 4. Phase ordering depends on later-phase modules; per-phase buildability fails - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-structural` (`structural-3-2`), `egm-implementation-readiness` (`readiness-3-3`), `egm-codebase-details` (`codebase-3-8`)
*   **Affected Scope:** Phases 475-488; items 20,25,15,29,38,55,94,11-16,26,40-41,43,48,50,53-56.
*   **Discrepancy Description:** Phase 1 items 20/25 wire modules from Phases 3-5; Phase 2 items 15/29/38 depend on later state_db/adapters/leases/audit/log rotation; item 55 names CLI modules from Phase 6; `test_docs_match` fails until items 53/54/56 in Phase 7; Phase 4 depends on Phase 5.
*   **Rationale:** Stated dependency order and buildable phases are false.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Reorder foundations before consumers or assign explicit per-phase sub-items; move docs/layer-map/test-count updates earlier.
*   ***Proposed Edit:*** Phases/item texts: reorder state_db/credential_scope/provider_adapters/resource_leases/audit/trace before app/services/queue/pages wiring, or split multi-phase files per phase; update layer-map/test-count items 54/56 incrementally per phase; ensure each phase gate's tests exist.

### 5. Static `confirmation_class` cannot express conditional gating (`set_replace_policy`, `shell.generate`, `assist.help`) - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-2`), `egm-style` (`style-3-2`), `egm-implementation-readiness` (`readiness-3-4`), `egm-inventive-catalyst` (`inventive-3-2`), `egm-codebase-details` (`codebase-3-r6`)
*   **Affected Scope:** §3 lines 168,175,177,189,192-194; §7 243; §12 301,314; item 29; verification 1026; `assist.py` 80-104,120-137; `web/actions.py` 63-101.
*   **Discrepancy Description:** Static field/guard cannot express `set_replace_policy` "when enabling" (widening spend ungated), `shell.generate` conditional autostart gating, or `assist.help` (gated only when DeepSeek key missing in current code).
*   **Rationale:** Gating is central spending control; implementer cannot decide static vs conditional/preflight treatment.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Make static specs truthful: set_replace_policy always confirm/cloud_config (bind policy snapshot/widening diff), shell.generate always local_store_write/ungated with spend via separate confirmed actions, and make assist.help either always confirm-gated or ungated with handler-returned confirmation_required.
*   ***Proposed Edit:*** §3/§7/§12/items 6,23,29,46,97,102 and tests: set `config.set_replace_policy` confirm/cloud_config binding `{current_policy, requested_policy, widening_diff}`; `shell.generate` none/local_store_write with server-internal resolved binding only; define `assist.help` consistently; align gated list/guard phrasing and `--help --json`.

### 6. Item 55 `tests/test_layers.py` describes non-existent structure - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-5`), `egm-implementation-readiness` (`readiness-3-10` Nit)
*   **Affected Scope:** item 55 lines 759-762; `tests/test_layers.py` 20-140,164-187.
*   **Discrepancy Description:** Prescribes `salad_studio.web.<name>` tuple, separate top-level loop, UI import scan; actual file has subprocess PROBE, flet/tkinter text scan, and one hard-coded tuple in `test_the_server_package_imports_without_a_ui_toolkit`.
*   **Rationale:** Stale structure misleads implementer and misses probe coverage.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Rewrite item to match real structures.
*   ***Proposed Edit:*** item 55: extend actual name tuple with new web modules (`runtime`, `action_catalog`, `server_actions`, `invocations`, `outcomes`, `health`); add top-level modules (`cli`, `cli_client`, `cli_format`, `state_db`, `provider_adapters`, `resource_leases`, `credential_scope`, `audit`) to subprocess PROBE import list (note cli imports run_salad_studio); keep flet/tkinter scan; align phase.

### 7. Config-page actions mislabeled as server actions/registration sites conflict - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-style` (`style-3-1`)
*   **Affected Scope:** §3 line 189; table 177,187; item 29 line 637.
*   **Discrepancy Description:** Line 189 says new config actions and server actions register from `web/server_actions.py` without fake page, conflicting with table (only `server.*` page-less) and item 29 (`pages/config.py`).
*   **Rationale:** Registration module ambiguous.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Split sentence into config-page vs server-control groups.
*   ***Proposed Edit:*** §3 line 189: "New config-page actions (`config.start_group`, `config.destroy_instance`, `config.set_replace_policy`) are registered in `salad_studio/web/pages/config.py`. New server control actions (`server.identity`, `server.status`, `server.attach`, `server.shutdown`) are registered directly from `web/server_actions.py` without a page controller or `PAGE_IDS` entry."

### 8. Glossary falsely says unanswered transport is retried by busy loop; current POST maps to terminal 524 - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-20`, `codebase-3-r15`)
*   **Affected Scope:** Glossary 80; §6 232-233; §7 241; §13 318; items 40,41,64; `generator.py`, `salad_queue.classify`.
*   **Discrepancy Description:** Glossary says existing classification retries a never-answered transport; production POST paths convert unanswered POST to status 524 terminal FAILED; only synthetic status 0 is BUSY.
*   **Rationale:** False current behavior risks wrong retry taxonomy.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Correct glossary; 502/503/520-523 remain busy; 504/524/reset-after-send becomes `sent_unanswered` -> `interrupted_unknown` explicit retry.
*   ***Proposed Edit:*** Glossary line 80; §6 line 233; §13; items 41,64,88: rewrite with actual current vs new classification and tests.

### 9. `/history` prompt-id reconciliation description wrong for wrapper and Vast paths - Severity: Blocker
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-r1`)
*   **Affected Scope:** Glossary 78-79; §6 233; `generator.py` `poll_history_image` 214-269, `generate_from_payload.render_once` 594-609, `generate_from_vast.render_once` 755-778.
*   **Discrepancy Description:** Design says wrapper 3000 has no prompt id and `/history` only on plain-8188 path for sent-but-unanswered requests. Code returns `prompt_id` on accepted 200 without `images[]` for both Salad/wrapper and Vast paths, and shared `poll_history_image` polls `/history/{id}` regardless of mapped port; sent-but-unanswered requests have no prompt id from that request.
*   **Rationale:** Implementer would skip `/history` on wrapper/Vast paths and assume prompt id exists where code cannot have one.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Match code: accepted 200 without `images[]` gives prompt_id and `/history` polling on both paths; a 504/524/reset with no prompt_id is `interrupted_unknown` without history lookup.
*   ***Proposed Edit:*** Glossary 78-79, §6 233, items 40,41,64: correct path/port statement, accepted-200 prompt-id rule, `/history` polling both paths, sent-but-unanswered no-id rule; tests for both paths.

### 10. 403 auth body conflicts with page; CLI key classification mechanism undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-3-5`), `egm-comprehension` (`comprehension-3-4`)
*   **Affected Scope:** §2 159; §8 251; §11 278,282,292; item 21; `web/server.py` `_unauthorized`; `ui/src/app/core/api.ts`.
*   **Discrepancy Description:** Kinds `key_mismatch`/`invalid_token` vs 403 `unauthorized`; page locks only on `kind==="unauthorized"`; how server distinguishes new on-disk key from wrong key undefined.
*   **Rationale:** Page and CLI both depend on response.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Keep `kind:"unauthorized"`, add `code` (`key_mismatch`|`invalid_token`); missing/malformed header -> invalid_token; well-formed key != startup key -> key_mismatch; CLI maps error.code.
*   ***Proposed Edit:*** §2/§8/§11/items 5,7,21/tests 1,8: specify 403 body `{"error":{"kind":"unauthorized","code":"...","message":"..."}}` and classification rule.

### 11. Server/auth lifecycle decision tables undefined; `auth set --restart` cannot authenticate restart - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-8`), `egm-zoom-out` (`zoom-3-13`), `egm-comprehension` (`comprehension-3-9`)
*   **Affected Scope:** §2 162; §8 254; §12 309,311; items 2,5,7; verification 1,2.
*   **Discrepancy Description:** Restart overwrites key before CLI stop/attach call -> old server rejects; stop/drain/force/abandon table ambiguous/contradictory; refusal state and `--force` alone undefined; `--drain` vs `--abandon`/`--force` phrasing contradicts.
*   **Rationale:** Rotation/stop can strand paid resources or fail mid-way.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Stop with old key, write new key, start; define failure windows; publish explicit stop table; simplify flag requirements.
*   ***Proposed Edit:*** §2/§8/§12/items 2,5,7: rotation sequence and failure handling; stop table (clean stop, refuse exit 1 server stays running, drain timeout exit 8, drain remaining exit 1 require `--abandon`, `--force --abandon` prints `$/hr`/records/leaves leases); require `--abandon` with force when paid; remove ambiguous "unless force rules"; tests per cell.

### 12. `queue list` is both direct SQLite read and `queue.view` action - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-3`), `egm-style` (`style-3-4`), `egm-codebase-details` (`codebase-3-11`), `egm-comprehension` (`comprehension-3-3`)
*   **Affected Scope:** §1 150; §2 162; §8 254; §12 302-303; item 3; NFR 427.
*   **Discrepancy Description:** §8 says SQLite `mode=ro`, never action/spawn; §12 says calls `queue.view`; item 3 says SQLite when no server; `profile list` mixes JSON+settings.
*   **Rationale:** One data path/zero-spawn guarantee required.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Make `queue list` SQLite-only read; remove `queue.view` from CLI.
*   ***Proposed Edit:*** §12 row 302/§8/item 3/§1: `queue list` SQLite `mode=ro` regardless of server, never action; use queue projection; `profile list` JSON + read-only settings (absent DB -> empty/null); never spawns.

### 13. `validate` execution models conflict; `validate_request_text` missing target file - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-4`), `egm-style` (`style-3-3`), `egm-codebase-details` (`codebase-3-3`, `codebase-3-r2`), `egm-comprehension` (`comprehension-3-2`)
*   **Affected Scope:** §2 162; §3 168; §4 202-204; §8 248,254; §12 305,314; item 37 674-677; item 2/3; `request_json.py`; `concepts_brief.md` 163.
*   **Discrepancy Description:** Pure-local no-server/no-snapshot vs compound locked verb with snapshot; item 37 leaves `or` alternative; §3 adds `editor.validate` text arg; helper exported from unlisted `request_json.py`.
*   **Rationale:** Zero-Decision Rule; lock contract/test plan non-deterministic.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Choose pure-local validation; shared pure helper; editor.validate takes optional text; add target file.
*   ***Proposed Edit:*** §2/§3/§4/§8/§12/item 37/item 2,3: pure `validate_request_text` in new target item 109 `salad_studio/request_json.py`; `validate` never spawns/locks/snapshots; `editor.validate` optional `text`; remove validate from compound/snapshot lists; update brief note/tests/layer map.

### 14. SQLite foreign keys conflict with retention/pruning - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-5`), `egm-implementation-readiness` (`readiness-3-7`)
*   **Affected Scope:** §6 217-230; §13 322; items 11,88.
*   **Discrepancy Description:** `foreign_keys=ON`; `idempotency.operation_id` references `operations` with no ON DELETE while operations prune 4h/idempotency 28h; attempts/jobs/checksum FKs and prune order incomplete.
*   **Rationale:** Pruning violates FK or cannot run.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add ON DELETE SET NULL/nullable refs and exact prune order; retained stubs produce original_expired.
*   ***Proposed Edit:*** §6/§13/items 11,88: `idempotency.operation_id ... ON DELETE SET NULL`; `jobs.checksum ... ON DELETE SET NULL` or keep specs; order attempts -> jobs -> null idempotency -> operations -> unreferenced job_specs; test prune with live stub.

### 15. Operation states, async result persistence, non-job status/wait undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-3-9`)
*   **Affected Scope:** §6 219,230; §13 316-326; §11 288; §12 303-304; items 11,40,87,88.
*   **Discrepancy Description:** Section 13 defines only job states; `operations.state` bare TEXT; no per-kind transitions/recovery; async result storage/`result_path` convention undefined; status/wait for non-job ids unspecified.
*   **Rationale:** Pending results must survive restart; agents need operation status/wait.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Define operation state enum/per-kind transitions, result storage, status/wait semantics.
*   ***Proposed Edit:*** §6/§13/§11/§12/items 11,40,88: add `operations.state` CHECK enum + per-kind transition/recovery table; add `result_json` or define `result_path` directory; define status/wait for any operation id; tests.

### 16. Credential scope drop-on-redeem contradicts binding transfer - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-7`), `egm-comprehension` (`comprehension-3-1`)
*   **Affected Scope:** §3 195; §5 211; §13 320; item 14.
*   **Discrepancy Description:** §3 says scope drops when token redeemed/expired/evicted; §5/§13 says redeemed enqueue transfers binding to job and scope drops only when all bound jobs terminal and tokens gone.
*   **Rationale:** Confirmed generate would lose ephemeral key at enqueue.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Single lifecycle rule in §5; fix §3 reference.
*   ***Proposed Edit:*** §3 195: replace final sentence with reference to §5 transfer rule.

### 17. Restart reconciliation and `server restart` omit waiting states/live-work rules - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-18`, `design-3-17`)
*   **Affected Scope:** §2 162; §6 232,234; §12 309; item 7; §13 318.
*   **Discrepancy Description:** `waiting_for_confirmation`/`waiting_for_target` absent from restart rules; in-memory confirm tokens lost so jobs advertise unredeemable tokens; CLI-launched `server restart` has no live-work/abandon rule.
*   **Rationale:** Agents can hold stuck jobs or restart through paid work.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add startup rules for both waiting states; apply stop/restart matrix regardless launched_by.
*   ***Proposed Edit:*** §6/§13/§2/§12/item 7/tests: waiting_for_confirmation fails typed confirmation_expired (or retryable with fresh record); waiting_for_target uses absolute deadline; restart uses full refuse/drain/force/abandon matrix and crash-row reconciliation.

### 18. `meta_version:2` migration mechanics undefined/dropped by `normalise()` - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-3-6`), `egm-codebase-details` (`codebase-3-21`, `codebase-3-r7`)
*   **Affected Scope:** §10 268; items 46,47,67; verification 9; `studio_meta.py` 250-273,293-319,331-352; `studio-metadata.json` `"version":1`.
*   **Discrepancy Description:** `normalise()` drops `meta_version`; load/default never write; rewrite path/lock/failure unspecified; `version` vs `meta_version` unstated; shipped doc has version 1.
*   **Rationale:** Migration cannot persist/test as written.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Raw read -> migration check -> atomic rewrite -> normalize; preserve/emit meta_version; define version relationship; tests.
*   ***Proposed Edit:*** §10/items 46,47,67: `version` format version, `meta_version` migration marker; `normalise()` carries both; rewrite user doc 3600 -> 900+meta_version=2 atomically when writable with defined failure behavior; shipped doc meta_version=2; tests.

### 19. Token migration tombstone encoding, marker, "verified OS user" undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-3-8`)
*   **Affected Scope:** §6 227; §10 268; items 42,60,66; verification 9; `tokens.py` 113-157; `run_salad_studio._STORES`; `test_layers.py`.
*   **Discrepancy Description:** Flat token JSON with coercing `_save_local`/fillable `seed_from_defaults`/fallthrough `read_token`; no tombstone encoding/function changes; marker contradictory (SQLite settings vs unnamed file); leaf module import cycle; "verified OS user" undefined.
*   **Rationale:** Security boundary on shared checkout; format cannot be invented.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Define per-user marker file/tombstones, functions changed, repo lock location/order, verified-user rule; avoid state_db import.
*   ***Proposed Edit:*** §10/§6/items 42,60,66: per-user `studio-tokens.migrated` marker + cleared-kinds handling; modify `_load_local`/`_save_local`/`seed_from_defaults`/`read_token`; define owner/verified user; repo lock `studio-tokens.migration.lock`; ordered copy/write/remove/marker and failure; tests.

### 20. Action catalogue counts, derivation, metadata coverage, registry strictness inconsistent - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-style` (`style-3-6`), `egm-comprehension` (`comprehension-3-8`), `egm-implementation-readiness` (`readiness-3-11`), `egm-codebase-details` (`codebase-3-7`, `codebase-3-6`, `codebase-3-23`, `codebase-3-r9`), `egm-design` (`design-3-14`), `egm-zoom-out` (`zoom-3-6`)
*   **Affected Scope:** §3 168-192; Alternatives M 407-408; §11 290; items 6,23,70,72,97; verification 972; tests `test_web_actions.py` 25-35, `test_web_http.py` 77-92.
*   **Discrepancy Description:** 94 existing + 7 new = 101 vs "exactly 94"/"~94"; pure-data module cannot derive docstrings/need; effect/confirm/caller_scope/async/mutates_shared_state/page mappings undefined for 94 actions; new action need/spec missing; `Registry.action` requiring SPECS breaks bare test probe registries; unused fields.
*   **Rationale:** Guard and agent catalogue depend on closed counts/metadata; tests must still register probes.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Exact totals; hand-maintained SPECS verified by AST/docstring test; define field rules/mappings and new-action specs; strict enforcement opt-in for production or test specs; trim unused fields.
*   ***Proposed Edit:*** §3/Alternatives M/§11/items 6,23,70,72,97: exact counts; SPECS hand-maintained + check test; define all fields/mappings; new action need/required/optional; `strict_specs=True` in production app.build while test Registry permissive (or migrate probes); assertion `len(SPECS)==len(registry.names())`.

### 21. Per-profile SQLite settings orphaned on delete/recreate - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-9`)
*   **Affected Scope:** §6 227; §3 config row 177; §10 268; items 29,43.
*   **Discrepancy Description:** `profile:<name>:*` settings keyed by name; `delete_profile` deletes JSON only; recreated profile inherits stale autostart/idle/lease settings.
*   **Rationale:** Stale settings authorize unrequested spend/autostart.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Delete settings in same confirmed transaction/audit; define non-terminal job behavior.
*   ***Proposed Edit:*** §3/§6/§10/items 29,43: delete all profile settings in confirmed transaction; recreation defaults; jobs keep specs/finish per resolution; doctor reports orphans; test.

### 22. Default-policy spend bound not cumulative; conditions contradict ceiling invariant - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-10`)
*   **Affected Scope:** §9 263; NFR 427,430; Risks 440; §7 240; §13 318.
*   **Discrepancy Description:** "4 owned x max_price x 2h ceiling when lower-only ceiling in force and destroy confirms" bounds peak only; sequential replacements unbounded; caveat contradicts lower-only/0-invalid; outcome_unknown/abandoned break destroy confirmation.
*   **Rationale:** Cost claim inaccurate/conditional.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Restate peak burn + per-lease lifetime; acknowledge cumulative sequential replacement uncapped v1; remove impossible caveat.
*   ***Proposed Edit:*** §9/NFR/Risks/§7: peak <=4 x max_price USD/hr, lease <=2h, cumulative uncapped v1, outcome_unknown/abandoned visible $/hr; normalize ×.

### 23. Admission limits, job_specs size, STATE_DB_MAX_BYTES inconsistent/no cap behavior - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-11`)
*   **Affected Scope:** §6 221,230; §8 249; §9 263; item 46 717; NFR.
*   **Discrepancy Description:** 64/256 jobs with 8MB specs ~2GB vs 256MB cap; admission counts jobs not bytes; cap behavior undefined.
*   **Rationale:** Large graphs can exhaust DB and break actions.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add aggregate spec byte budget and cap/headroom/eviction behavior.
*   ***Proposed Edit:*** §6/§9/item 46/tests 5,88: `SPEC_BUDGET_BYTES` enforced pre-persist with `admission_limit`; reserved headroom; prune finished/idempotency stubs at cap; test.

### 24. Invocation-lock risk row missing; starvation/waiter overflow undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-12`), `egm-structural` (`structural-3-3`), `egm-style` (`style-3-9`), `egm-codebase-details` (`codebase-3-22`), `egm-zoom-out` (`zoom-3-10`)
*   **Affected Scope:** §4 202-206; Risks 433-445; §9; items 8,93.
*   **Discrepancy Description:** Line 206 says lock risk recorded in Risks but no row; behavior at `MAX_LOCK_WAITERS=16` and UI priority starvation undefined.
*   **Rationale:** Parallel agent mutations need predictable lock behavior.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add risk row and fairness/overflow rules.
*   ***Proposed Edit:*** §4/Risks/§9/items 8,93: add lock risk row; overflow returns `lock_busy` retryable with wait hint; define fairness (bounded UI priority or FIFO) and metrics/tests.

### 25. Alternatives omit always-on daemon/in-v1 custodian; duplicate crash risk row - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-13`), `egm-inventive-catalyst` (`inventive-3-3`), `egm-style` (`style-3-14`)
*   **Affected Scope:** Alternatives 330-420 (K 392-396); Risks 437,443; Future 466.
*   **Discrepancy Description:** Duplicate crash risk rows; no Alternative evaluates always-on daemon/in-v1 custodian; residual crash billing accepted by deferral.
*   **Rationale:** Accepted cost risk needs explicit alternative decision.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Merge rows; add Alternative P; either promote custodian to v1 or narrow claim and mark unattended gate.
*   ***Proposed Edit:*** Alternatives/Risks/Future/§10: merge 437/443; Alternative P pros/cons/decision; truthful residual risk/agent release gate or custodian plan.

### 26. Per-verb result projections and structured error contract gaps - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-structural` (`structural-3-4`), `egm-comprehension` (`comprehension-3-10`, `comprehension-3-11`, `comprehension-3-13`, `comprehension-3-14`, `comprehension-3-20`), `egm-design` (`design-3-15`), `egm-style` (`style-3-15`)
*   **Affected Scope:** §3 168; §8 251-253; §11 280-290; §12 298-314; CUJ1 98; item 97.
*   **Discrepancy Description:** Missing projections for call/wait/import convert/server/doctor/auth show/cli.verbs; blocking generate lacks terminal result/path; check.word and reason vs wait_reason undefined; error envelope code undefined/idempotency_key missing; editor_rev_stale/server_not_ready/not_ready undefined; queue key/id duplicated; confirm redemption envelope unclear.
*   **Rationale:** Core machine contract incomplete.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add exact projections/field definitions; align CUJ1; define error kinds/code/idempotency; canonical queue id; clarify redemption payload.
*   ***Proposed Edit:*** §11/§12/§8/CUJ1/items 2,97/tests 8: add all projections and cli.verbs shape; blocking generate terminal result; check fields; error code slug + idempotency_key; kind definitions; queue id alias/remove; redemption request fields.

### 27. Trace-column contract conflicts with SQLite schema; lifecycle state duplicated - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-13`, `codebase-3-r8`), `egm-implementation-readiness` (`readiness-3-14`), `egm-zoom-out` (`zoom-3-8`)
*   **Affected Scope:** §6 219-229; §9 258-259; items 11,13,15.
*   **Discrepancy Description:** §9 says trace columns in resource_transitions and audit_outbox, but schema lacks them (and jobs/attempts lack channel); item 11 doesn't add them. Trace ids duplicated with no authoritative copy; resources/resource_transitions duplicate decision/reason/next_retry.
*   **Rationale:** Trace queries and audit evidence need schema consistency; two writers diverge.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add columns or narrow §9; declare operations authoritative and copy rule; clarify current vs history state.
*   ***Proposed Edit:*** §6/§9/items 11,13,15,88: add trace columns (incl. channel where needed) or state JSON storage; operations authoritative with same-tx copies; resources current state + transitions append-only single-writer; consistency tests.

### 28. Duplicate protocol/dataclass ownership provider_adapters.py vs hostings.py - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-2`), `egm-zoom-out` (`zoom-3-9`)
*   **Affected Scope:** §1 152; items 12 549-552, 50 734-737.
*   **Discrepancy Description:** Item 12 defines lifecycle dataclasses/methods in provider_adapters; item 50 extends Hosting/ADAPTERS with same; ownership/import undefined; widens render protocol.
*   **Rationale:** Duplicate/circular definitions; wrong boundary.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Keep hostings render contract; provider_adapters owns lifecycle over same ADAPTERS keys.
*   ***Proposed Edit:*** §1/items 12,50: declare ownership; provider_adapters defines dataclasses/protocol reusing ADAPTERS keys; hostings only optional capability metadata; remove duplicates; layer tests.

### 29. Credential scope cannot reach Civitai via comfy_import.py; missing target file - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-14`, `codebase-3-r3`)
*   **Affected Scope:** §5 211; items 36 669-672, 51 739-742, 32; `lora_store.py` 947-963,1142-1172,1717-1746; `comfy_import.py` 2312-2315.
*   **Discrepancy Description:** Civitai key read in lora_store via `read_token` reached through comfy_import fetch and verify functions with no scope parameter; comfy_import not in Target Files; item 51 only replaces direct read.
*   **Rationale:** Ephemeral Civitai overrides cannot reach all provider paths.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add comfy_import target item and thread scope through Civitai call chains.
*   ***Proposed Edit:*** Target Files add item 107 `salad_studio/comfy_import.py`; items 36,51,32/§5/phases/tests: add scope/resolver params through fetch/search/verify; tests ephemeral Civitai reaches fetch/convert/verify and redacts/drops.

### 30. `build_page()` cannot build another checkout's UI - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-15`)
*   **Affected Scope:** §2 160; items 18,20; `web/app.py` build_page/_ng_build.
*   **Discrepancy Description:** `_ng_build` hardcodes current checkout ROOT/DIST/SOURCE; no owning-checkout build mechanism.
*   **Rationale:** Cross-checkout attach fails or builds wrong UI.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Build only when launching checkout matches code_root; different checkout refuses.
*   ***Proposed Edit:*** §2 160/items 18,20/test 2: same-checkout build via existing build_page; different checkout refuses; tests.

### 31. Target resolver conflicts with `profiles.plan_route` ambiguity/form-gateway semantics - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-16`)
*   **Affected Scope:** Glossary 90; §1 152; §6 232; §13 326; `profiles.plan_route` 271-323.
*   **Discrepancy Description:** plan_route refuses ambiguous multi-profile checkpoints, applies form-gateway "here" rule; design doesn't replace/wrap.
*   **Rationale:** Valid failover candidates refused.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** New candidate resolver over profiles.load_all + adapter capability; ignore form gateway/ambiguity.
*   ***Proposed Edit:*** Glossary/§6/§13/items 13,29: define resolver algorithm; plan_route not used for job selection or wrapped overrides; tests.

### 32. Downgrade guard has no implementable mechanism or target file - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-17`)
*   **Affected Scope:** §10 269; Goals 49; NFR 429; items 11,20; verification 9.
*   **Discrepancy Description:** Old code cannot enforce a guard after replacement; no target item.
*   **Rationale:** Unimplementable as stated.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Make pre-downgrade check in new version/runbook; state old-code limitation.
*   ***Proposed Edit:*** §10/Goals/NFR/items 2,7,11,20/tests: rename pre-downgrade check (`doctor`/explicit command), non-zero with handover; runbook uses before checkout; document limitation; or add wrapper target.

### 33. `request_checksum` canonicalization differs from current function/no target step - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-19`), `egm-zoom-out` (`zoom-3-7`)
*   **Affected Scope:** §5 212; §8 253; §13 322; §6 221; items 40,41; `salad_queue.request_checksum` 286-296.
*   **Discrepancy Description:** Design claims normalized/volatile-excluded full check and uses as PK; current returns 16-hex compact JSON; no target step.
*   **Rationale:** Implementer must invent or keep old contract.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Define canonicalization, volatile list, digest length in item 40; route both consumers.
*   ***Proposed Edit:*** §5/§8/§13/§6/items 40,41,64: define sorted-JSON normalized secret-free checksum with explicit volatile exclusions and 64-hex (or 32) digest; update schema/PK; tests.

### 34. Read-only verbs undefined on clean install with absent SQLite - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-18`)
*   **Affected Scope:** §8 254; §9 262; §12 303-310; item 11.
*   **Discrepancy Description:** Missing DB cannot open `mode=ro`, maps `state_unavailable`; profile list mixes JSON/settings; doctor absent behavior unclear.
*   **Rationale:** Zero-spawn local contract must work first use.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Absent DB = empty ledger; state_unavailable only read errors.
*   ***Proposed Edit:*** §8/§9/§12/items 3,11,26/tests 2: absent DB empty/null results, unknown job typed not_found, doctor db_present false healthy, never creates file; state_unavailable only errors; clean-install tests.

### 35. Manual `config.rent_offer` silently subjected to stored `replace.enabled` - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-9`)
*   **Affected Scope:** §3 197; §7 243; item 29 637; `web/pages/config.py` rent_offer; `vast.REPLACE_DEFAULTS.enabled=False`.
*   **Discrepancy Description:** Manual rent_offer never reads replace.enabled; defaults disabled; page manual rent would refuse until policy enabled.
*   **Rationale:** Page behavior break or false guard claim.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Apply replace.enabled only to replace_destroyed/autostart; manual rent_offer keeps confirm/binding/ceiling/stored-key rules.
*   ***Proposed Edit:*** §3/§7/item 29/tests/README: split guard description; regression test manual rent works with policy disabled.

### 36. `generate` preflight calls async `editor.rebuild_from_config`; race - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-10`)
*   **Affected Scope:** §12 301; §4 204; `web/pages/editor.py` 151-178; `web/controllers.py` shell.generate 207-241.
*   **Discrepancy Description:** rebuild_from_config backgrounds unless confirmed; generate preflight can read old JSON; in-flight rebuild races snapshot restore.
*   **Rationale:** Primary journey renders stale graph.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Preflight builds request synchronously; resolved payload carries request.
*   ***Proposed Edit:*** §12/§4/items 29,37/tests: use synchronous resolved-request helper/rebuild_from_json; keep page async; shell.generate bound resolution carries request/profile/options; race test.

### 37. Provider-terms re-check and "already carry preview" conflict with brief/problem statement - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-style` (`style-3-5`)
*   **Affected Scope:** §3 191-193; §7 243; Alternative I 380-384; NFR 426; `concepts_brief.md` 191,208.
*   **Discrepancy Description:** Brief says no extra re-validation/plan endpoint; Problem says no structured preview; design adds terms re-check; Alternative I claims existing confirm flow/ActionSpec already carry preview (new fields); "bound fingerprint" ambiguous.
*   **Rationale:** Unrecorded decision change/false claim.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Record revised decision; separate `offer_fingerprint`/`credential_fingerprint`; correct Alternative I and brief note.
*   ***Proposed Edit:*** §3/§7/Alternative I/NFR/brief: add decision revision note; rename fingerprints; split existing vs added preview fields.

### 38. Unrecorded deviations from concepts_brief (ceiling, doctor, exit 9, key generation) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-design` (`design-3-16`), `egm-codebase-details` (`codebase-3-21`, `codebase-3-r11`)
*   **Affected Scope:** `concepts_brief.md` 158,162,163,166,212,216 vs design §2 162, §7 240, §8 248,251, §12 310, item 46 717, line 87/item 14.
*   **Discrepancy Description:** Lower-only ceiling/0 invalid vs brief 0 disables; key generation removed without note; doctor top-level + attach vs brief server sub-verb; exit 9 broadened.
*   **Rationale:** Traceability/test ambiguity.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Record decision revisions in design and update brief with rationale.
*   ***Proposed Edit:*** design §7/§13/§2/§8/§12/NFR/tests; brief lines: add decision revision note covering all four; align tests.

### 39. Shared test helper `tests/_stores.py` missing from Target Files - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-4`)
*   **Affected Scope:** Target Files 490-492; items 58,59,85,100,101; `tests/_stores.py`.
*   **Discrepancy Description:** `keep_queue_ledger_off_the_user_store()` redirects LEDGER_PATH; SQLite move breaks/isolates insufficiently; file omitted.
*   **Rationale:** Test isolation of real user state DB mandatory.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Add helper target item; redirect SQLite/config root to temp.
*   ***Proposed Edit:*** Target Files add item 108 `tests/_stores.py`; items 58,59,85,100,101; phases/counts: redirect state_db path/config root per test, restore, assert no real writes.

### 40. Small target/plan omissions: `server attach`/flags, `persist=false` owner, Vast spike record - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-implementation-readiness` (`readiness-3-12`, `readiness-3-13`), `egm-comprehension` (`comprehension-3-17`), `egm-codebase-details` (`codebase-3-r4`, `codebase-3-r12`)
*   **Affected Scope:** items 2,3 499-507; §2 162; §4 204; §12 309; items 29,34,44,90; Open Questions 68; `web/pages/settings.py` 120-133.
*   **Discrepancy Description:** `server attach` and `--restart` missing from item 2/3; parser flags omit `--headless`/`--paste-file`/`--paste`/`--fetch`/`--request-file`/`--state`/`--all`/`--salad`/`--tokens`; settings.select_checkpoint persist=false assigned under config.py item 29 though handler in settings.py item 34; Vast spike artifact/step unnamed.
*   **Rationale:** File specs omit contract; persist=false wrong file; gate unowned.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Update item 2/3 flags/verbs; assign settings change to item 34; name spike artifact/step.
*   ***Proposed Edit:*** item 2/3/29/34/44/90/Open Questions/Phase 5 gate: add server attach + all per-verb flags; move settings persist=false to item 34; name spike record (e.g. tests/fixtures/vast_delete_contract.json + docs section) and gate step.

### 41. New `PROBE_TTL_S=10` cache duplicates existing 15s single-flight snapshot - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-3-2`)
*   **Affected Scope:** §9 263; NFR 427; items 10 542, 26 622.
*   **Discrepancy Description:** `services.snaps`/15s poll/check_salad single-flight already shared; new 10s second cache can disagree/duplicate guard.
*   **Rationale:** Duplicate state without measured need.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Reuse existing snapshot/timestamp/single-flight; remove new cache/constant.
*   ***Proposed Edit:*** §9/NFR/items 10,26/§13: remove second cache; read snaps+updated_at and trigger existing check_salad; if shorter TTL needed change existing constant once; update tests.

### 42. Execution options have two channels and `options` has no owning code path - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-3-3`), `egm-codebase-details` (`codebase-3-r5`)
*   **Affected Scope:** §3 168; §11 276; §4 204; items 21,22,24,23,28,29,34,40,43; `web/registry.py` ActionContext 26-40.
*   **Discrepancy Description:** Options in top-level `options` AND shell.generate payload; no target parses options in server.py (item 21), attaches in engine.py (item 22), adds ActionContext.options (item 24), or reads in handlers; persist only two reads.
*   **Rationale:** Precedence bugs and unimplemented wire field.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** One client channel (top-level options); server-resolved payload internal only; move persist into two action payloads; define plumbing.
*   ***Proposed Edit:*** §3/§11/§4/§12/items 21,22,24,23,28,29,34,40,43: add parsing/validation item 21, engine/context attach item 22/24, handler reads; token-bound wins on redemption; move persist to action args; precedence test.

### 43. Premature maintenance/worker lanes, health instrumentation, thin modules - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-3-4`, `zoom-3-11`, `zoom-3-14`)
*   **Affected Scope:** §1 155; §6 230; §7 244; §9 263; items 5-16,10,11,26,27,46,96,99,105.
*   **Discrepancy Description:** Dedicated maintenance lane and three capped worker lanes without measured contention; health histograms/thresholds beyond need; thin modules duplicate/fold ownership.
*   **Rationale:** Overbuilt plumbing/tuning adds cost.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Minimal control-plane reservation beside render pool; WAL auto-checkpoint + startup/idle VACUUM; defer histograms/provider caps; fold thin modules.
*   ***Proposed Edit:*** §1/§6/§7/§9/§13/items/Future: replace lanes with reserved control-plane worker; SQLite auto-checkpoint/startup-idle VACUUM; keep minimal health counters; fold outcomes→actions.py, trace→state_db.py, health→services.py; update phase/layers.

### 44. Repeated contracts/constants/DDL drift; SERVER_IDLE_GRACE_S missing; ×/x; long paragraphs - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-3-5`), `egm-style` (`style-3-7`, `style-3-8`)
*   **Affected Scope:** §6-§13, NFR, Risks, plan; examples 263,427,440,717,1030; 240,318,557,717; 195,284,318,717; 230,253,322,717; 251,282; 260,427,572,717; 159,160,162,168,194,211,232,240-242,260,263,268,318,301-312/items 11,13,25.
*   **Discrepancy Description:** Constants/exit maps/limits/formula/backoff/retention/rotation/cache repeated and diverge (`SERVER_IDLE_GRACE_S` missing §13; × vs x); dense paragraphs.
*   **Rationale:** Drift and verification difficulty.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Single canonical constants/exit table; add missing constant; move DDL/tuning to item/appendix; split paragraphs.
*   ***Proposed Edit:*** §6/§7/§9/§11/§13/NFR/Risks/items: one table referenced; add SERVER_IDLE_GRACE_S; remove repeated numbers; move DDL/tuning; normalize ×; split long paragraphs/cells.

### 45. Redaction-set ownership split between WebServices and credential scope - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-3-12`)
*   **Affected Scope:** §5 212; items 14 562, 26 622, 42 697, 48 727.
*   **Discrepancy Description:** Existing mtime token list in WebServices.log_secrets and new live registry in credential_scope are two owners; paths reading one miss other.
*   **Rationale:** Single redaction owner prevents leaks.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Single redaction_set merging stored+live; all paths call it.
*   ***Proposed Edit:*** §5/items 14,26,42,48/tests 4: one owner in studio_log/tokens or extended log_secrets; remove parallel registry; test stored+live across log/audit/usage errors.

### 46. Glossary, terminology, and undefined field/flag semantics - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-comprehension` (`comprehension-3-5`, `comprehension-3-6`, `comprehension-3-7`, `comprehension-3-18`, `comprehension-3-19`, `comprehension-3-16`), `egm-style` (`style-3-17`, `style-3-18`)
*   **Affected Scope:** Glossary 70-90; Overview 11,13; §2 159; §3 197,203; §5 211; §7 238-243; §9 259; §11; item 27.
*   **Discrepancy Description:** Missing provider basics/comment central terms/existing-code symbols; caller_scope collision; origin/channel/launched_by overlap; jargon; duration syntax; check fields; terminology variants.
*   **Rationale:** Fresh implementer cannot evaluate reuse/seams; comprehension gaps are design gaps.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Expand glossary/symbol table; rename admission identity; define duration grammar/fields/terms.
*   ***Proposed Edit:*** Glossary + sections/items 6,28,29,41: add provider/central/symbol entries; rename admission caller_scope→rate_identity; define `<n><s|m|h>` normalized seconds; define check.word/reason and /history; standardize terms/×; replace jargon.

### 47. Snapshot field lists omit controller state mutated by import/editor actions - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-r10`)
*   **Affected Scope:** §4 204; items 8 529-532, 25 614-617; `import_page.py` 59-71,114-148,166-288,299-341; `editor.py` 29-33,128-149,230-259.
*   **Discrepancy Description:** Listed snapshot fields omit most mutated ImportController/EditorController fields, violating no-field-changes/restore guarantee.
*   **Rationale:** Incomplete restore leaks changed state to page/later callers.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Enumerate full controller field sets or snapshot whole dataclasses; tests compare all fields.
*   **Proposed Edit:** §4/items 8,25,37/tests: list full fields (`url`, `meta`, `workflow`, `stash`, `edit_rev`, `knobs`, `scheduler`, `unet`, `issues`, `notes`, `inspected`; editor `json`, `positive`, `negative`, `model`, `rev`, `status`); restore tests.

### 48. Version/schema handshake constants, schema range rule, PRAGMAs, deadlines undefined - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-r13`)
*   **Affected Scope:** §11 278; §6 217,230,234; item 5 517; item 46 717; item 11 547.
*   **Discrepancy Description:** No SERVER_VERSION/SCHEMA_VERSION/minimum/range rule; maintenance lock cap and reconciliation provider deadline non-numeric; incremental vacuum requires `auto_vacuum=INCREMENTAL` before schema creation; `synchronous` unstated.
*   **Rationale:** Zero-Decision Rule for design/DB choices.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Add named constants/rule and PRAGMA order.
*   **Proposed Edit:** §6/§11/items 5,11,46/constants table: add server/schema/min constants and skew rule; numeric maintenance/reconcile deadlines; PRAGMAs include auto_vacuum=INCREMENTAL and synchronous; tests.

### 49. `job_specs`/`audit_outbox` are SQLite tables, not files in `STORE_PATHS` - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-codebase-details` (`codebase-3-r14`)
*   **Affected Scope:** §1 153; item 101 992; §6 221,228; item 16 572; `tests/test_stores.py` STORE_PATHS 37-46.
*   **Discrepancy Description:** Item 101 adds "job-spec/audit-outbox paths" to module file-path tuple though they are SQLite tables; line 153 lists outbox with files.
*   **Rationale:** Contradiction about durable state location/test isolation.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Treat as SQLite tables; update isolation with DB path only.
*   **Proposed Edit:** §1/item 101/16/tests: state tables inside studio-state.sqlite3; item 101 adds state_db.STATE_DB_PATH/user-config root to isolation, not spec/outbox paths.

### 50. Editorial factual cleanup: Open Questions, residue, typos, cross-refs, conditional page test - Severity: Nit
*   **Reviewer Lenses / IDs:** `egm-structural` (`structural-3-5`, `structural-3-9`, `structural-3-10`), `egm-style` (`style-3-9`, `style-3-10`, `style-3-11`, `style-3-19`), `egm-comprehension` (`comprehension-3-15`), `egm-codebase-details` (`codebase-3-r15`)
*   **Affected Scope:** Open Questions 64-68; §4 206; §10 268; §12 314; items 477,722; §3 175; item 97; Verification 1033,1036; §8 251 vs §11 282; item 21 foreign_listener; line 26 `_generated` vs line 324.
*   **Discrepancy Description:** "No questions" + open Vast entry; revision residue (`parse_request_json`, redundant item text, "or remove"); `autocstart`; mapping list/table/range/notation slips; error kind lists mismatch; `foreign_listener` context; `_generated` owner inconsistency; page test "if available" vs mandatory.
*   **Rationale:** Factual residue/pointers/gate ambiguity.
*   **AI Suggestion:** PROPOSE FIX
*   **Justification:** Mechanical cleanup.
*   **Proposed Edit:** listed lines/items: rewrite Open Questions; remove residue and fix typo/ranges/notation; align error kinds/foreign_listener/_generated; make page build/test gate explicit with named fallback.

### 51. Formatting and prose-style Nits (DECLINE) - Severity: Nit
*   **Reviewer Lenses / IDs:** `egm-structural` (`structural-3-6`, `structural-3-7`, `structural-3-8`, `structural-3-11`), `egm-style` (`style-3-12`, `style-3-13`, `style-3-16`)
*   **Affected Scope:** list markers; horizontal rules; heading casing; section ordering; line 17 promo; Alternatives reasons; fragments.
*   **Discrepancy Description:** Pure formatting/prose inconsistencies.
*   **Rationale:** Editorial polish only.
*   **AI Suggestion:** DECLINE
*   **Justification:** Not worth contract churn; copy-edit later. Substantive fragment ambiguities handled in issues 11/46.
*   **Proposed Edit:** none.

### 52. Audit outbox + exporter over-built vs one rotated log (CONTEST — settled in round 2) - Severity: Major
*   **Reviewer Lenses / IDs:** `egm-zoom-out` (`zoom-3-1`)
*   **Affected Scope:** §9 260; §6 228; items 16,26,48.
*   **Discrepancy Description:** Transactional outbox + exporter/replay/prune/watermark + rotated JSONL; reviewer suggests single rotated log.
*   **Rationale:** Simplicity suggestion.
*   **AI Suggestion:** CONTEST
*   **Justification:** Outbox provides fail-closed pre-effect audit in same SQLite transaction; retained round 2 issue 8 and brief audit decision; shared rotation helper already reuses studio_log redaction path. Re-open only if user drops fail-closed guarantee.
*   **Proposed Edit:** none (settled).
