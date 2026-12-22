# unified-app Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新刊 becomes one more ☰ view of 漫画女神 at `/shop/`, with the app's
sign-in, language, install and offline write queue; the kept adds and
unlinked 出版社 names move into it; `/triage/` becomes a page that leads to the
app.

**Architecture:** One migration adds `candidate_decision` (op ids),
`copy_release` (the worker's releases) and `decide_candidate`, an idempotent
INVOKER function, and re-creates `release_pending_copies` to record releases.
`sync.js` gains the outbox kind `triage`, applied to the snapshot at once and
re-applied on each refresh. `app/triage/triage.js` becomes the module
`app/shop/triage.js`, which reads the candidates live and queues every decision.
`deploy:sync` refuses while a migration is unapplied.

**Tech Stack:** PostgreSQL 17 (supabase/postgres 17.12.0.006), pgTAP, vanilla JS
PWA, Python 3.14 with psycopg 3 and pytest, WebKit through Playwright for the
stack tests.

**Spec:** `openspec/changes/unified-app/proposal.md`, the spec deltas
`specs/client/shopping-pwa/spec.md` and `specs/client/triage-page/spec.md`, and
`design.md` (D1 to D20, approved at Gate 2 on 2026-12-21, on dbe7ff14). The
deltas are the authority.

## Global Constraints

- **Version control.** jj only: `jj commit -m …` per task, in the change's
  implementation workspace (`docs/workflow.md` § Version control). Never a git
  write command.
- **No NDL request,** from tests or by hand. Nothing here needs one: 新刊
  reads `discovery_candidates` from the database. The hook
  `.claude/hooks/ndl-ask.sh` gates any real request.
- **The migration** is
  `supabase/migrations/20261223000100_candidate_decisions.sql`, after main's
  latest (`20261222000300`). If main has moved past it, renumber it after main's
  latest. No deployed migration is edited.
- **`manga.sql`** only from `mise run db:dump`. **`sw.js`'s `VERSION`** only
  from `mise run shop:version`.
- **Kept as they are** (D1, Constraints): the scope `/shop/`, `storageKey`
  `manga-megami-shop`, the IndexedDB database `shop` at version 1 (no new
  store), `serve.json` and the compose mounts.
- **One write path** (Anti-goals): nothing in `app/shop/triage.js` writes except
  through `enqueue`. No `db.from("個別資料").update(…)` and no
  `dismiss_discovered` call from the client.
- **SQL** (`.claude/rules/schema.md`): sqlfluff (`mise run check:sql`); every FK
  `ON DELETE RESTRICT`; `created_at`, `modified_at` and the
  `update_modified_at()` trigger on each new table; `COMMENT ON TABLE` with its
  `FD:` line; functions `SET search_path = public, pg_temp`, with a
  `COMMENT ON FUNCTION` naming the spec requirement and `(unified-app D10)` /
  `(unified-app D18)`.
- **Error codes** of `decide_candidate`: `55000` HINT `handled_elsewhere`
  (DETAIL the current status), `P0002` HINT `handled_elsewhere`, `55000` HINT
  `has_records` (from `dismiss_discovered`), `55000` with no hint (a loaded
  copy), `22023` (an unknown decision, or an op id reused for another decision).
- **Controls** keep the shop's `button` rule: `white-space: nowrap`, at least 44
  × 44 CSS px (D4, D12).
- **Commands for the owner** in `deploy/README.md` are one line each, with no
  `\` continuation and no `sudo`; secrets reach scripts through environment
  variables set from `op` (`MIGRATE_DSN`), never as arguments.
- **Tests carry their weight.** Triage tests are moved, not copied: each task
  deletes from `tests/deploy/test_stack.py` the tests it retargets. New stack
  tests cover several scenarios each.
- **Markdown** passes `mise run format`; Python passes ruff (`mise run check`).

## Review Focus

1. **The first `showPanel("list")` overwrites the remembered view.** `app.js`
   calls `showPanel("list")` at module load, before `boot()` reads `prefs.view`;
   a pref write there lands first, and the app never reopens on
   新刊. Expected: `showPanel` writes `prefs.view` only after `boot()` has read
   it (Task 5, `test_triage_reopen_rule`, its first part).
2. **Two decisions queued offline, then a refresh.** Each re-apply removes its
   copy from `shop_pending_copy` and adds or changes a `shop_copy` row. Two
   get-then-put pairs in one overlay let the last put undo the first. Expected:
   both copies are gone from `shop_pending_copy`, and a cart toggle queued after
   a 買いたい leaves the copy `in cart` (Task 2,
   `test_triage_kind_in_the_queue`).
3. **plpgsql name clashes.** `release_pending_copies`' OUT columns `個別資料_id`
   and `status`, and `decide_candidate`'s arguments `op_id`, `copy_id` and
   `decision`, share names with the new tables' columns, so an unqualified
   reference raises "column reference is ambiguous" only when the statement
   runs. Expected: the upsert uses `ON CONFLICT ON CONSTRAINT copy_release_pkey`
   and `EXCLUDED.…`, and the RPC qualifies its arguments as
   `decide_candidate.op_id` (Task 1,
   `release: one copy_release row per moved copy` and
   `want: sets the status and records the op`).
4. **A reload while a decision waits.** A pass that ends `ok` with the decision
   still queued (40001 past its retries) reloads the list, and the server still
   lists the copy as pending. Expected: the candidate stays off the list until
   its decision is sent (Task 4, `test_triage_offline_decision_queued`).
5. **A stale release row, then a dismissal.** A copy released, reset to
   `pending` by hand and dismissed: its old `copy_release` row would make
   `dismiss_discovered`'s DELETE hit the foreign key, which reads as
   `has_records`. Expected: the dismissal applies (Task 1,
   `stale release row: the dismissal applies`).

---

### Task 1: The migration: decisions, releases and `decide_candidate`

**Files:**

- Create: `supabase/migrations/20261223000100_candidate_decisions.sql`
- Create: `supabase/tests/400_candidate_decisions.test.sql`
- Modify: `manga.sql` (by `mise run db:dump` only)
- Modify: `tests/deploy/test_stack.py` (`test_triage_aal1_cannot_dismiss`)

**Interfaces:**

- Produces:
  - **Table**
    `candidate_decision (op_id uuid PRIMARY KEY, copy_id integer NOT NULL, decision text NOT NULL CHECK (decision IN ('want', 'queued', 'research', 'dismiss')), created_at, modified_at)`;
    no FK on `copy_id` (D10's comment says why).
  - **Table**
    `copy_release (個別資料_id integer PRIMARY KEY REFERENCES 個別資料 (id) ON DELETE RESTRICT, status item_status NOT NULL CHECK (status IN ('want', 'queued')), released_at timestamptz NOT NULL, created_at, modified_at)`.
  - **Function**
    `decide_candidate(op_id uuid, copy_id integer, decision text) RETURNS jsonb`,
    `{"decision": …, "replayed": true|false}`; INVOKER; EXECUTE for
    `authenticated` only.
  - **Function** `release_pending_copies()`, same signature and grants, now
    upserting one `copy_release` row per copy it moves.
  - **Grants:** `candidate_decision` SELECT, INSERT to `authenticated`;
    `copy_release` SELECT, DELETE to `authenticated`; nothing on either for
    `anon`, `service_role` or `discovery_worker`.

- [ ] **Step 1: Write the failing pgTAP file**
      `400_candidate_decisions.test.sql`, one transaction, fixtures in the 40000
      block. Copy 370's `as_role` helper, and add
      `pg_temp.err_hint(statement text) RETURNS text`, which returns `'ok'` or
      `RETURNED_SQLSTATE || '|' || coalesce(PG_EXCEPTION_HINT, '') || '|' || coalesce(PG_EXCEPTION_DETAIL, '')`,
      and `pg_temp.decide(op uuid, copy integer, decision text) RETURNS jsonb`,
      which calls the function as `authenticated` with claims
      `{"role":"authenticated","aal":"aal2"}`. Fixtures: one 出版社, 著作,
      表現形 and edition run; pending copies with an ISBN in `seen_identifier`;
      one loaded copy (its 体現形 in `ingest.load_source`); for the release
      cases, copies with `item_origin` `discovery` and a `release_date` of
      yesterday in Japan, the 巻 before them owned. Cases, each one
      `ok`/`is`/`results_eq`:
  - `grants: decide_candidate` — `has_function_privilege` false for `anon`,
    `service_role`, `discovery_worker`; true for `authenticated`.
  - `grants: candidate_decision` — `authenticated` has SELECT and INSERT, not
    UPDATE or DELETE.
  - `grants: copy_release` — `authenticated` has SELECT and DELETE, not INSERT
    or UPDATE; `discovery_worker` has none.
  - `want: sets the status and records the op` — returns
    `{"decision": "want", "replayed": false}`; status `want`; one
    `candidate_decision` row with that op.
  - `replay: the same op after the copy moved` — set the copy to `in cart` as
    postgres; the same call returns `replayed: true`; status still `in cart`;
    still one row.
  - `conflict: another op` — a new op `queued` on that copy gives
    `55000|handled_elsewhere|in cart`; no row for the new op.
  - `dismiss: deletes the copy, keeps the ISBN seen` — returns
    `replayed: false`; no 個別資料 row; the ISBN still in `seen_identifier`.
  - `dismiss: replay` — the same op returns `replayed: true`.
  - `dismiss: gone` — a new op dismissing the deleted copy gives
    `P0002|handled_elsewhere|`.
  - `has_records: refused, nothing recorded` — a copy with a
    `physical_item_details` row gives `55000|has_records|`; no
    `candidate_decision` row; the copy is still `pending`.
  - `already there: want on a wanted copy` — a copy set to `want` as postgres,
    decided `want`, returns `replayed: false` and records the op.
  - `loaded: not a candidate` — the loaded pending copy gives `55000||`.
  - `bad input: unknown decision` — `'shelved'` gives `22023`.
  - `bad input: op reused` — the `want` op with decision `queued` gives `22023`.
  - `release: one copy_release row per moved copy` — call
    `release_pending_copies()` as `discovery_worker` (as 360 does); each moved
    copy has one `copy_release` row whose `status` is the copy's and whose
    `released_at` equals the copy's `modified_at`.
  - `release then decide: the owner's choice applies` — a copy released to
    `want`, decided `queued`: status `queued`, its `copy_release` row gone.
  - `release then dismiss: the owner's choice applies` — a released copy decided
    `dismiss`: the copy is deleted.
  - `release then another device: refused` — a released copy updated as postgres
    (`notes`) after moving its `copy_release.released_at` back one second, then
    decided: `55000|handled_elsewhere|<its status>`. A comment says why (D18's
    pgTAP trap: `now()` never moves in one transaction).
  - `release then replay: replayed` — the op of "release then decide" sent again
    returns `replayed: true`.
  - `stale release row: the dismissal applies` — a released copy reset to
    `pending` as postgres (released_at moved back first), decided `dismiss`:
    deleted, no `has_records`.
- [ ] **Step 2: Extend `test_triage_aal1_cannot_dismiss`** in
      `tests/deploy/test_stack.py`: after the `dismiss_discovered` POST, POST
      `/rest/v1/rpc/decide_candidate` with the aal1 token and
      `{"op_id": <uuid4>, "copy_id": copy_id, "decision": "want"}`; assert 403
      and the copy still `pending`.
- [ ] **Step 3: Run them and see them fail.** Run `mise run db:test`. Expected:
      400 fails on the missing relations and functions; 000 to 390 pass. Run
      `uv run --locked pytest -m stack tests/deploy/test_stack.py -k aal1_cannot_dismiss -q`.
      Expected: FAIL, 404 (PGRST202) where 403 is asserted.
- [ ] **Step 4: Write the migration** as D10 and D18 give it: the two tables
      with their triggers, comments and grants; `decide_candidate` with D10's
      nine steps in order, arguments qualified as `decide_candidate.op_id`, the
      "current" release test
      `r.status = c.status AND r.released_at = c.modified_at`; a copy whose
      `体現形_id` is null raises `55000` with no hint, like a loaded one; and
      `release_pending_copies` re-created by `CREATE OR REPLACE`, its body
      copied verbatim from `20261220000200_release_pending_copies.sql` plus,
      after its UPDATE,
      `INSERT INTO copy_release (個別資料_id, status, released_at) VALUES (v_copy.copy_id, <the new status>, now()) ON CONFLICT ON CONSTRAINT copy_release_pkey DO UPDATE SET status = EXCLUDED.status, released_at = EXCLUDED.released_at`.
      Its comment gains "Records each release in copy_release (unified-app
      D18)". Re-state its REVOKE and GRANT.
- [ ] **Step 5: Regenerate the snapshot.** Run `mise run db:dump`, then
      `mise run db:test`. Expected: every file passes, 360 included, and the
      snapshot check passes. Run `mise run check:sql`. Expected: clean.
- [ ] **Step 6: Run the stack test.** Run
      `uv run --locked pytest -m stack tests/deploy/test_stack.py -k aal1_cannot_dismiss -q`.
      Expected: PASS.
- [ ] **Step 7: Save the body diff** for the PR:
      `diff <(sed -n '/^AS \$\$/,/^\$\$;/p' supabase/migrations/20261220000200_release_pending_copies.sql) <(sed -n '/FUNCTION release_pending_copies/,/^\$\$;/p' supabase/migrations/20261223000100_candidate_decisions.sql | sed -n '/^AS \$\$/,/^\$\$;/p')`
      must show only the upsert lines.
- [ ] **Step 8: Commit.**
      `jj commit -m "feat(schema): decide_candidate and copy_release (#356)"`

### Task 2: The `triage` outbox kind in `sync.js`, and its 要確認 text

**Files:**

- Modify: `app/shop/sync.js`, `app/shop/app.js` (`attentionText`),
  `app/shop/i18n.js`
- Test: `tests/deploy/test_shop_stack.py`, `tests/deploy/conftest.py`

**Interfaces:**

- Consumes: `decide_candidate` (Task 1).
- Produces (all in `sync.js`):
  - **Entry:** kind `"triage"`, payload
    `{copy_id: number, decision: "want"|"queued"|"research"|"dismiss"}`, meta
    `{label: string, row: <a discovery_candidates row>}`. The meta is never
    sent.
  - `export function applyDecision(t, payload, entry)`: D11's table, inside a
    transaction over `"snapshot"`. Used as `enqueue`'s `applyLocal` and as
    `REAPPLY.triage`.
  - `export function copyRowFromCandidate(candidate, status)`: D11a's
    `shop_copy` row (the candidate's seven columns, `status`, `term_ids: []`,
    `series_ids: []`, every other `shop_copy` column `null`).
  - `setLocalStatus(t, id, status, { insert = null } = {})`: with `insert`, a
    `shop_copy` source lacking the id gains `{...insert, status}` (an absent
    source entry is created as `{rows: [], fetched_at: null}`); the change joins
    the same per-transaction batch as every other change to that source (D11's
    hazard).
  - `dropLocalPending(t, id)`: removes the copy from `shop_pending_copy`, joined
    per transaction the same way.
  - `REAPPLY[kind](t, entry.payload, entry)`: the overlay passes the entry.
  - `classifyError`: `23505` naming `candidate_decision_pkey` → `"replayed"`.
  - `failure()`'s reason gains `hint: error?.hint ?? null`.
  - `SETTLED.triage({copy_id, decision}, rows)`: false for `dismiss`; else true
    when a `COPY_SOURCES` row has that id at that status.
  - **Labels** (`i18n.js`, both languages, final wording is #335's):
    `triage.handledNow` 「他で処理済み（現在 {status}）」 / "already handled
    elsewhere (now {status})"; `triage.handledDismissed` 「他で処理済み
    （見送り済み）」 / "already handled elsewhere (dismissed)";
    `triage.hasRecords` 「購入記録があるため見送りできません」 / "Has purchase
    records; can't dismiss".

- [ ] **Step 1: Move the candidate helpers** `_add_candidate`,
      `_clear_candidates` and `TRIAGE_TITLE` from `test_stack.py` to
      `tests/deploy/conftest.py` as
      `add_candidate(stack, volume, isbn, age="0 seconds", released=False) -> int`
      and `clear_candidates(stack) -> None`, and import them in `test_stack.py`.
      `released=True` also inserts the copy's `item_origin` (`discovery`) and
      sets the 体現形's `release_date` to yesterday in Japan. `clear_candidates`
      deletes the copies' `copy_release` rows before the copies.
- [ ] **Step 2: Write the failing tests.**
  - `test_error_classes` gains
    `classifyError(unique("candidate_decision_pkey"), 409)` → `"replayed"`.
  - `test_triage_kind_in_the_queue(stack, world, shop_signed_in)`, driven
    through `import("sync.js")` in `page.evaluate`, as `test_error_classes` is.
    After the page is up, add candidates A, B and C (so none is in the
    snapshot), and read their `discovery_candidates` rows with psycopg for
    `meta.row`.
    1. Offline: enqueue `want` for A and `dismiss` for B, each with
       `(t, e) => applyDecision(t, e.payload, e)`; choose the want preset; A's
       card shows 買いたい; tap its cart button.
    2. Route `**/rest/v1/rpc/decide_candidate` to answer 400
       `{"code": "40001", "message": "could not serialize access"}` every time;
       go online; tap 同期. Then `#pending .count` is `3`; A's cart button is
       `aria-pressed="true"`; the device's `shop_pending_copy` (read from
       IndexedDB) holds neither A nor B.
    3. Unroute; tap 同期. `#pending .count` is `0`; A is `in cart` in the
       database, B is gone; `#attention li` count 0.
    4. Delete C as postgres (`dismiss_discovered`), enqueue `dismiss` for C,
       tap 同期: one `#attention li` reading
       「<TRIAGE_TITLE> <巻次>: 他で処理済み（見送り済み）」.
    5. Add D, set it to `research` as postgres, enqueue `want` for D, tap
       同期: a second `#attention li`. Set D to `want` as postgres, tap 同期:
       D's item is gone (`SETTLED.triage`); C's stays (never auto-cleared).
- [ ] **Step 3: Run them and see them fail.** Run
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "error_classes or triage_kind" -q`.
      Expected: FAIL (`applyDecision` is not exported; `stop` where `replayed`
      is expected).
- [ ] **Step 4: Implement** the Interfaces above in `sync.js`:
      `replayTriage({op_id, payload: {copy_id, decision}})` calls
      `db.rpc("decide_candidate", {op_id, copy_id, decision})` inside
      `withRetry(timedRequest(…))`, and `REPLAY.triage = replayTriage`. In
      `app.js`'s `attentionText`, a `triage` item is named by `item.meta.label`,
      and its text follows D13's table:
      `reason.code === "55000" && reason.hint === "handled_elsewhere"` →
      `triage.handledNow` with `{status}` = `statusLabel(reason.details)`;
      `P0002` with that hint → `triage.handledDismissed`; hint `has_records` →
      `triage.hasRecords`; anything else the generic text.
- [ ] **Step 5: Run them and see them pass.** The same command. Expected: PASS.
      Then run `uv run --locked pytest tests/app -q`. Expected: PASS.
- [ ] **Step 6: Commit.**
      `jj commit -m "feat(app): the triage outbox kind (#356)"`

### Task 3: The 新刊 view and its menu entry

**Files:**

- Create: `app/shop/triage.js` (ported from `app/triage/triage.js`)
- Modify: `app/shop/index.html`, `app/shop/app.js`, `app/shop/i18n.js`,
  `app/shop/shop.css`, `app/shop/sw.js` (`PRECACHE`; `VERSION` by
  `mise run shop:version`)
- Test: `tests/deploy/test_shop_stack.py`, `tests/deploy/test_stack.py`

**Interfaces:**

- Consumes: `db`, `timed`, `REQUEST_TIMEOUT_MS`, `leftAfterAuthError`
  (`auth.js`); `withRetry`, `classifyError` (`sync.js`); `t`, `applyLabels`,
  `currentLang` (`i18n.js`); `amazonImg`, `amazonMark` (`cover.js`).
- Produces (`triage.js`):
  - `export async function loadCandidates(): Promise<"ok"|"offline"|"auth"|"error">`
    reads `discovery_candidates` (`select("*")`, `created_at` descending)
    through `withRetry` and `timed`; a stale load (a newer one started) returns
    without drawing. `"stop"` from `classifyError` shows `triage.offline` in
    `#triage-status`; `leftAfterAuthError(status)` true returns `"auth"`;
    another error shows its message there.
  - `export function showCandidatesLoading()`, `showCandidatesOffline()`,
    `clearCandidates()` (empties `#triage-list`, hides `#triage-empty`, clears
    `#triage-count`), `relabelCandidates()` (re-applies labels and the edition
    names under `#view-triage`).
  - `EDITIONS` (edition_type → English) stays in `triage.js`, as it is data.
- Produces (markup, `index.html`):
  - the menu entry
    `<button type="button" data-menu="triage" data-i18n="menuTriage" hidden>新刊</button>`,
    after 購入履歴 and before the rule (D4's order);
  - `<section id="view-triage" data-view-panel="triage" hidden>` inside `#app`,
    after `#view-purchases`, holding
    `<h2><span data-i18n="menuTriage">新刊</span> <span id="triage-count"></span></h2>`,
    `<p id="triage-status" role="status" hidden>`, `<div id="triage-list">` and
    `<p id="triage-empty" data-i18n="triage.empty" hidden>`;
  - `<template id="candidate-card">`: the old card's `article.candidate`,
    `.cover-box`, `dl` with `data-field` and `data-i18n="triage.<field>"`, and
    `.actions` with `button[data-action=want|queued|research|dismiss]` labelled
    `triage.want` and so on; no `.error` line.
- Produces (labels): `menuTriage` 新刊 / "Newly published"; `triage.title`
  書名 / Title; `triage.edition` 版 / Edition; `triage.volume` 巻次 / Volume;
  `triage.release` 発売日 / Release date; `triage.publisher` 出版社 / Publisher;
  `triage.isbn` ISBN; `triage.want` 買いたい / Want; `triage.queued` 後で /
  Later; `triage.research` 調べる / Research; `triage.dismiss` 見送り / Dismiss;
  `triage.empty` 候補はもうありません / No more candidates; `triage.offline`
  「オフラインです。接続すると読み込みます」 / "You're offline. The list loads
  when you reconnect."
- Produces (test helpers, `test_shop_stack.py`): `_open_triage(page)` (☰ →
  新刊, then waits for `#triage-count` to read `(n)`), and
  `_listed_candidate(stack, page, volume, isbn) -> tuple[int, Locator]` (adds a
  candidate, opens 新刊 again, returns its id and card).

- [ ] **Step 1: Write the failing tests** in `test_shop_stack.py`. Each clears
      the candidates before and after (`clear_candidates`).
  - `test_triage_lists_candidates_at_aal2` (from the triage test): signed in
    on 買い物リスト, choose 新刊: two candidates, the newer first, each with
    title, 巻次 and ISBN; `#signin` and `#otp` hidden; `#credit` visible with
    `smoke.CREDIT`; the old colour checks, against
    `#view-triage article.candidate`.
  - `test_triage_empty_list_says_so`: `discovery_candidates` routed to `[]`;
    `#triage-empty` reads 候補はもうありません.
  - `test_triage_menu_entry` (D16 new test 1): on 会計, choose 新刊: the list
    shows, its menu entry has `aria-current="page"`, `#menu` hidden, `#scan-fab`
    hidden, no sign-in form. Choose 買い物リスト: marked current, `#scan-fab`
    visible. Add a candidate, choose 新刊 again: listed.
  - `test_triage_amazon_cover`: as the old test, the mark's path now
    `/shop/amazon-mark.png` (`expect_amazon_mark`).
  - `test_triage_english_from_menu` (from `message_follows_language_toggle`):
    with a candidate listed, choose English in ☰: its buttons read Want, Later,
    Research, Dismiss; its field labels Title, Edition, Volume; its edition
    `単行本` reads "Tankōbon".
  - `test_triage_action_buttons_fit_a_narrow_phone`: at 390 and 320 px wide, in
    Japanese and then English from ☰, no `#view-triage .actions button` has
    `scrollWidth > clientWidth`, and each is at least 44 px high. The old "two
    rows" check goes (D12).
  - `test_triage_offline_says_so_and_reloads_on_reconnect`: list shown; go
    offline; choose 新刊: `#triage-status` reads
    「オフラインです。接続すると読み込みます」, not "TypeError", and no card is
    listed. Go online: the candidate is listed, the status line hidden, with no
    tap.
  - `test_language_toggle`: its menu lists become
    `["買い物リスト", "検索", "会計", "購入履歴", "新刊"]` and
    `["Shopping list", "Search", "Checkout", "Purchases", "Newly published"]`.
- [ ] **Step 2: Delete the old tests** these replace from `test_stack.py`:
      `lists_candidates_at_aal2`, `empty_list_says_so`, `amazon_cover`,
      `credit_line`, `message_follows_language_toggle`,
      `action_buttons_fit_a_narrow_phone` and
      `offline_says_so_and_reloads_on_reconnect` (all `test_triage_…`).
- [ ] **Step 3: Run them and see them fail.** Run
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "triage or language_toggle" -q`.
      Expected: FAIL, no `[data-menu="triage"]`.
- [ ] **Step 4: Implement** the view (D2, D3's list part, D4, D5, D12):
  - Port `triage.js` into `app/shop/triage.js`, dropping what D2 lists (its
    client, `LABELS`, `withRetry`, forms, sign-out, EN toggle, ⟳, `#notice`,
    `inFlight`, its `visibilitychange` and `online` listeners). The card buttons
    are drawn; Task 4 wires them.
  - `app.js`: `showScanButton()` hides `#scan-fab` when `panelShown` is `"scan"`
    or `"triage"`; `showPanel("triage")` calls `loadCandidates()` when `appView`
    is true, else `showCandidatesLoading()`; `showView` off the app view calls
    `clearCandidates()`; `route()`'s `"offline"` branch calls
    `showCandidatesOffline()` when 新刊 is shown; `syncPass`, after a pass
    ending `ok`, calls `loadCandidates()` when 新刊 is shown, and after one
    ending `offline` calls `showCandidatesOffline()` if the last load failed
    offline; `chooseLang` calls `relabelCandidates()`.
  - `shop.css`: append triage.css's candidate rules under
    `/* 新刊 (unified-app D12) */`, scoped to `#view-triage` (and the renamed
    ids), with `#view-triage .actions` as
    `display: flex; flex-wrap: wrap; gap: 0.5rem` and no 420 px query. Drop the
    rules D12 lists.
  - `sw.js`: add `"triage.js"` to `PRECACHE` in name order; run
    `mise run shop:version`.
- [ ] **Step 5: Run them and see them pass.** The same command, then
      `uv run --locked pytest tests/app -q`. Expected: PASS.
- [ ] **Step 6: Commit.**
      `jj commit -m "feat(app): 新刊 as a view of the shop app (#356)"`

### Task 4: Decisions from the cards

**Files:**

- Modify: `app/shop/triage.js`, `app/shop/app.js`, `app/shop/i18n.js`
- Test: `tests/deploy/test_shop_stack.py`, `tests/deploy/test_stack.py`

**Interfaces:**

- Consumes: `enqueue`, `applyDecision` (Task 2); `labelOf` (`cart.js`); `all`
  (`idb.js`).
- Produces:
  `export function initTriage({ send }: { send: () => Promise<void> })`, called
  once by `app.js` with its `sync`. A tap on a card's action runs, for
  `dismiss`,
  `window.confirm(t("triage.confirmDismiss").replace("{label}", labelOf(row)))`
  first; then
  `enqueue("triage", {copy_id, decision}, (t, e) => applyDecision(t, e.payload, e), {label: labelOf(row), row})`;
  removes the card; updates the count; calls `send()`. `loadCandidates()` skips
  every copy id with a `triage` entry in the outbox (one `all("outbox")` per
  load). Label `triage.confirmDismiss`:
  「{label}」を見送りますか？ / Dismiss “{label}”?
- Produces (test helper): `_aal1_session(page)`, the old class moved here, using
  the shop's key `manga-megami-shop`.

- [ ] **Step 1: Write the failing tests** in `test_shop_stack.py`:
  - `test_triage_decisions_set_status`: three candidates; 買いたい on the
    first, 後で on the second, 見送り on the third with the dialog accepted.
    Each card leaves at once. After the sync: `want`, `queued`; the third copy
    gone, its ISBN still in `seen_identifier`; `#pending .count` `0`.
  - `test_triage_stale_cards` (Handled elsewhere; the worker's release): a copy
    of 巻 「20」 set to `shelved`, then two candidates listed: 巻 「22」,
    and 巻 「21」 made with `released=True`. As postgres, set 「22」 to `want`;
    as postgres, call `release_pending_copies()` (which postgres
    owns): 「21」 is now `want`, since 「20」 is owned (assert it, as the test's
    precondition). Choose 後で
    on both stale cards. Then 「22」 stays `want`, and `#attention` lists
    「<TRIAGE_TITLE> 22: 他で処理済み（現在 買いたい）」; ☰ → 買い物リスト
    shows 「22」's card as 買いたい. 「21」 is `queued`, and `#attention` has no
    item for it.
  - `test_triage_refused_dismissal_reaches_attention` (A failed write keeps the
    candidate): a `physical_item_details` row for the copy; 見送り, confirmed.
    `#attention` reads
    「<TRIAGE_TITLE> <巻次>: 購入記録があるため見送りできません」, then, with
    English from ☰, "…: Has purchase records; can't dismiss"; the candidate is
    listed again; the copy is `pending`. Delete the row in a `finally`.
  - `test_triage_offline_decision_queued` (D16 new test 3): with two candidates
    listed, go offline; choose 後で on one and 買いたい on the other: both cards
    leave, `#pending .count` is `2`; ☰ → 買い物リスト: the second copy's card
    shows 買いたい. Route `decide_candidate` to the 40001 answer, go online,
    choose 新刊 and tap 同期: neither card is listed (Review Focus 4). Unroute
    and tap 同期: `queued` and `want` in the database, `#pending .count` `0`.
  - `test_triage_replay_is_not_a_conflict` (D16 new test 4): route
    `decide_candidate` so its first request is sent with `route.fetch()` and its
    answer dropped with `route.abort()`, the rest continued; choose
    買いたい: the database reaches `want` while `#pending .count` stays `1`;
    tap 同期: `#pending .count` `0`, `#attention li` count 0, still `want`.
  - `test_triage_list_cleared_when_session_drops` (merges
    `list_is_cleared_when_session_drops` and
    `action_auth_error_returns_to_code_prompt`): route `decide_candidate` to 403
    `{"code": "42501"}`; inside `_aal1_session`, choose 買いたい: `#otp` shows,
    `#triage-list` is empty, no `article.candidate` exists, the copy is
    `pending`, and `#pending .count` would read `1` once back (check the outbox
    from IndexedDB).
- [ ] **Step 2: Delete the old tests** from `test_stack.py`: `want_sets_status`,
      `queued_sets_status`, `dismiss_removes_candidate`,
      `failed_write_keeps_candidate`, `stale_copy_is_not_overwritten`,
      `reload_keeps_in_flight_card_disabled`,
      `action_auth_error_returns_to_code_prompt`,
      `list_is_cleared_when_session_drops` and
      `dismiss_with_records_keeps_card_and_says_why` (all `test_triage_…`), with
      `_aal1_session` and `aal1_swap` there.
- [ ] **Step 3: Run them and see them fail.** Run
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k triage -q`.
      Expected: the six new tests FAIL (a tap changes nothing); the Task 3 tests
      still pass.
- [ ] **Step 4: Implement** the Interfaces above (D3's decision part).
- [ ] **Step 5: Run them and see them pass.** The same command. Expected: PASS.
- [ ] **Step 6: Commit.**
      `jj commit -m "feat(app): 新刊 decisions go through the outbox (#356)"`

### Task 5: Reopening on 新刊, and `/shop/#triage`

**Files:**

- Modify: `app/shop/app.js`
- Test: `tests/deploy/test_shop_stack.py` (`RESET_DEVICE`, one new test)

**Interfaces:**

- Produces: the `prefs` key `view`, `"triage"` or `"list"` (D14). `showPanel`
  writes it, unawaited with failures ignored, only once `boot()` has read it (a
  module flag `viewRestored`). `boot()` reads `location.hash`, clears `#triage`
  with `history.replaceState(null, "", location.pathname + location.search)`,
  and picks the first panel: `"triage"` for the hash or
  `prefs.view === "triage"`, else `"list"`, for both the cached first paint and
  `route()`. A cached first paint on 新刊 goes through `showPanel("triage")`
  before `appView` is set, so it shows `showCandidatesLoading()` (and, after
  Task 6, the adds); `route()`'s sync then loads the candidates. A `hashchange`
  listener shows
  新刊 for `#triage` while the app runs, and clears the hash the same way.

- [ ] **Step 1: Write the failing test.** Add
      `t.objectStore("prefs").delete("view");` to `RESET_DEVICE`. Add
      `test_triage_reopen_rule` (D16 new test 2):
  - choose 新刊, reload: `#view-triage` is visible and its menu entry is
    current;
  - choose 買い物リスト, `page.goto(f"{SHOP}#triage")`: 新刊 shows, and
    `page.url` is `SHOP` (the hash cleared);
  - choose 会計, `page.goto(SHOP)`: `#view-list` shows.
- [ ] **Step 2: Run it and see it fail.** Run
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k reopen_rule -q`.
      Expected: FAIL, 買い物リスト after the reload.
- [ ] **Step 3: Implement** the Interfaces above.
- [ ] **Step 4: Run it and see it pass.** The same command, then the Task 3 and
      4 tests (`-k triage`). Expected: PASS.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(app): reopen on 新刊, and /shop/#triage (#356)"`

### Task 6: The adds and 出版社 names move into 新刊

**Files:**

- Modify: `app/shop/index.html`, `app/shop/app.js`, `app/shop/shop.css` (only if
  a rule is scoped under `#view-search`)
- Test: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Produces (`app.js`): `async function renderOwnerLists()`, which draws
  `#variants` and `#adds` from `knownAdds()` and `knownVariants()` (the lines
  `renderSearch` drew, removed from it). Called by `showPanel("triage")`, by
  `renderQueue` while 新刊 is shown, and by `chooseLang`. `renderQueue` still
  redraws 検索 while it is shown (its results list adds by title). The
  `#kept-adds-count` handler shows 新刊, awaits `renderOwnerLists()`, and
  scrolls to `#variants` when shown, else `#adds`.
- Produces (markup): `#variants` and `#adds` moved, ids and contents unchanged,
  from `#view-search` to `#view-triage`, between its `h2` and `#triage-status`,
  in that order.
- Produces (test helper): `_open_owner_lists(page)`, ☰ → 新刊, waiting for
  `#view-triage` to be visible, replacing `_open_search` in the tests below.

- [ ] **Step 1: Retarget the tests** that read `#adds` or `#variants` (D16;
      `test_language_toggle` and `test_isbn_not_truncated_320px` read neither):
  - `test_kept_adds_ask_for_owner`: reaches the adds by tapping
    `#kept-adds-count`, and asserts `#view-triage` is shown with `#adds` in the
    viewport. Read `#362`'s box only after a retried condition, as that issue
    says.
  - `test_kept_add_actions_offline` (The count opens 新刊): at 390 px, offline,
    from 買い物リスト, tap `#kept-adds-count`: `#view-triage` is shown, the
    not-found add offers 再照会 and 取り下げる, and `#view-search #adds` has
    count 0; the rest as before. Also assert `#triage-status` says offline while
    the kept adds are listed (Shown offline).
  - `test_publisher_variants_listed`, `test_add_outcome_shown`,
    `test_add_answer_without_sync`: `_open_owner_lists` in place of
    `_open_search`.
  - `test_title_search_offers_add`: the search part stays in 検索; the assertion
    on `#adds li` opens 新刊 first.
- [ ] **Step 2: Run them and see them fail.** Run
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "kept_add or publisher_variants or add_outcome or add_answer or offers_add" -q`.
      Expected: FAIL, `#adds` not inside `#view-triage`.
- [ ] **Step 3: Implement** the Interfaces above (D19).
- [ ] **Step 4: Run them and see them pass.** The same command, then
      `-k "triage or search"`. Expected: PASS.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(app): kept adds and 出版社 names in 新刊 (#356, fixes #379)"`

### Task 7: The triage page's sign-in and loader tests, retargeted onto the shop

**Files:**

- Test: `tests/deploy/test_shop_stack.py`, `tests/deploy/test_stack.py`

**Interfaces:**

- Consumes: the shop's own sign-in (`auth.js`, `app.js`), unchanged.

These tests pin shop code that was ported from the triage page and already
behaves this way (D16, Gate 2 check), so they are expected to pass at once. A
failure is a real shop bug: stop and report it rather than change the test.

- [ ] **Step 1: Write the tests** (each pair merged, D16's table):
  - `test_password_alone_shows_nothing` (existing, extended): after the
    password, reload: `#otp` still shows, and no `article.candidate` exists.
  - `test_loader_failure_and_slow_config`: a context whose `/shop/config.js`
    answers 404: `#message` contains
    「読み込めませんでした / Failed to load (config.js?)」; a second context
    whose `config.js` arrives after 6 s: `#signin` shows within 30 s, and a
    `MutationObserver` init script saw no failure text.
  - `test_otp_full_width_and_format`: 「１２３　４５６」 reaches `/verify` as
    `123456`; 「12」 shows 6桁の数字を入力してください, which reads "Enter the
    6-digit code" after English from ☰.
  - `test_submit_buttons_disabled_while_running`: a double click on each submit
    sends one `/auth/v1/token` and one `/challenge` request, and each button is
    enabled again after.
  - `test_error_handlers_after_render`: after the app view shows, a
    `ResizeObserver loop…` error event and an error event with no error object
    leave `#message` hidden; an `ErrorEvent` with
    `error: new Error("real failure")` shows it; a rejected `Error("boom")`
    shows "boom".
- [ ] **Step 2: Delete the old tests** from `test_stack.py`:
      `password_alone_shows_nothing`, `aal1_session_asks_for_code`,
      `missing_config_says_failed_to_load`, `slow_config_still_loads`,
      `full_width_code_reaches_verify`, `code_format_error_follows_language`,
      `signin_submit_disabled_while_running`,
      `code_submit_disabled_while_running`,
      `benign_errors_do_not_cover_a_working_page` and
      `script_error_after_render_is_shown` (all `test_triage_…`), then the
      triage harness left unused (`_triage_context`, `triage_page`,
      `aal2_context`, `signed_in`, `_password`, `_loaded`, `_cards`,
      `_no_cards_once_settled`, `_listed`, the `APP`, `TRIAGE`, `MIME` and
      `SHOP_SHARED` constants). `test_triage_aal1_cannot_dismiss` stays.
- [ ] **Step 3: Run them.** Run
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "password_alone or loader or otp or submit_buttons or error_handlers" -q`
      and `uv run --locked ruff check tests/deploy`. Expected: PASS and clean.
- [ ] **Step 4: Commit.**
      `jj commit -m "test(stack): the triage sign-in and loader tests run on the shop (#356)"`

### Task 8: The moved page, staging and the smoke check

**Files:**

- Replace: `app/triage/index.html` (the moved page)
- Delete: `app/triage/triage.js`, `triage.css`, `manifest.json`, the four
  `icon-*.png`, `vendor/supabase.js`, `vendor/README.md`;
  `app/icon-sources/triage.png` and its `sources.json` entry;
  `tests/app/test_triage_vendor.py`
- Modify: `scripts/app/icons.py` (`APPS = ("shop",)`, docstring),
  `scripts/deploy/stage_apps.py`, `scripts/deploy/smoke.py`, `mise.toml`
  (descriptions of `icons`, `deploy:stage-apps`, `deploy:sync`)
- Test: `tests/deploy/test_shop_stack.py`, `tests/deploy/test_smoke.py`,
  `tests/app/test_app_theme.py`, `tests/app/test_shop_files.py`

**Interfaces:**

- Produces (`app/triage/index.html`): no external script, stylesheet, manifest
  or icon. Its inline script:
  1. removes `localStorage` keys `triage.lang` and
     `` `sb-${location.hostname.split(".")[0]}-auth-token` `` (D6);
  2. if neither `navigator.standalone === true` nor
     `matchMedia("(display-mode: standalone)").matches`, calls
     `location.replace("/shop/#triage")`;
  3. otherwise leaves the message shown. The message, in the body (`lang="ja"`,
     with an English paragraph `lang="en"`): 「新刊は
     漫画女神に移りました。ホーム画面の漫画女神を開いてください。このアイコンは削除できます。」
     / "Newly published has moved into 漫画女神. Open 漫画女神 from your Home
     Screen. You can delete this icon." No `<a>` element.
- Produces (`stage_apps.py`): `STAGED = ("shop", "triage")` are copied; icons
  are made for `icons.APPS` only. A `triage.png` in the owner's folder is
  neither checked nor used.
- Produces (`smoke.py`, check `triage page served`, rewritten as D17 item 3):
  `/triage` 302 to `/triage/`; `/triage/` 200, containing `/shop/#triage` and
  not `config.js`; `/shop/triage.js` 200 with a JavaScript type;
  `/shop/manifest.json` 200, JSON, `name` 漫画女神; the first icon it names 200
  as `image/png`.

- [ ] **Step 1: Write the failing tests.**
  - `test_moved_page` in `test_shop_stack.py` (D16 new test 6): a context that
    also serves `app/triage/` at `/triage/**`. In a tab: record `framenavigated`
    URLs, `goto(f"{API}/triage/")`: `f"{API}/shop/#triage"` is among them, and
    `#view-triage` shows. With an init script setting `navigator.standalone` to
    true and `localStorage` `triage.lang` and the `sb-…-auth-token` key: the URL
    stays `/triage/`; the body contains
    「漫画女神に移りました」 and 「削除できます」; `a` count 0; no request to
    `/rest` or `/auth`; both keys are gone.
  - `test_smoke.py`: the fake API serves the new files; the `/triage/` page,
    `triage.js` and `config.js` cases are rewritten: `/triage/` without
    `/shop/#triage` fails; `/triage/` naming `config.js` fails;
    `/shop/triage.js` as `text/plain` fails; `/shop/manifest.json` with another
    name fails; its icon answering 404 fails; the bare `/triage` cases stay.
  - `test_app_theme.py`: `FILES` loses `triage.css` and `test_palette` its
    shop-equals-triage line; `APPS` is `{"shop": "漫画女神"}`;
    `test_triage_manifest` goes; `test_sources_not_shipped` bans `shop.png`
    only; `test_stage_placeholders` checks the staged `triage/` holds only
    `index.html`; `test_stage_owners_icons` puts a `triage.png` in the owner's
    folder and asserts `CALLS` names the shop only and the staged `triage/`
    holds only `index.html`.
  - `test_shop_files.py`: `test_shop_page_has_credit_line`, moved from
    `test_triage_vendor.py`, against `app/shop/index.html`.
- [ ] **Step 2: Run them and see them fail.** Run
      `uv run --locked pytest tests/app tests/deploy/test_smoke.py -q` and
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k moved_page -q`.
      Expected: FAIL.
- [ ] **Step 3: Implement** the Interfaces above (D6, D7, D17), and delete the
      files listed.
- [ ] **Step 4: Run them and see them pass.** The same commands. Expected: PASS.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(deploy): /triage/ leads to the app; stage and smoke follow (#356, fixes #318)"`

### Task 9: Migrations first, enforced, and the deploy step

**Files:**

- Modify: `scripts/deploy/migrate.py`, `mise.toml`, `deploy/README.md`
- Test: `tests/deploy/test_migrate.py`, `tests/deploy/test_deploy_tasks.py`

**Interfaces:**

- Produces: `migrate.py --check`: connects, never calls `ensure_history`, and
  runs in a read-only transaction (`SET TRANSACTION READ ONLY`). It prints
  `unapplied <file>` for each file `pending()` returns, every file when
  `supabase_migrations.schema_migrations` doesn't exist, and exits 1 if any,
  else prints `all migrations applied` and exits 0. `--check` with `--dry-run`
  or `--storage` is a usage error.
- Produces: task `deploy:migrated`, description "Fail if any migration is
  unapplied on the target (read-only; DSN from MIGRATE_DSN, as deploy:migrate)",
  run `uv run --locked python scripts/deploy/migrate.py --check`. `deploy:sync`
  depends on
  `["deploy:migrated", "deploy:worker-context", "deploy:stage-apps"]`: mise runs
  its rsync only once all three succeed.

- [ ] **Step 1: Write the failing tests.**
  - `test_migrate.py::test_check_reports_unapplied`: against `pg_dsn`, with no
    history table: `--check` exits 1, prints `unapplied` for both files of a
    two-file directory, and the schema `supabase_migrations` still doesn't
    exist. Apply the first file with a one-file directory; `--check` on the
    two-file directory exits 1 naming only the second, and `recorded()` is
    unchanged by it. Apply both: `--check` exits 0.
  - `test_deploy_tasks.py::test_sync_checks_migrations_first`: `deploy:sync`'s
    `depends` contains `deploy:migrated`; `deploy:migrated`'s run invokes
    `migrate.py --check` and holds no `postgresql://`.
- [ ] **Step 2: Run them and see them fail.** Run
      `uv run --locked pytest tests/deploy/test_migrate.py tests/deploy/test_deploy_tasks.py -q`.
      Expected: FAIL.
- [ ] **Step 3: Implement** the Interfaces above (D20).
- [ ] **Step 4: Run them and see them pass.** The same command. Expected: PASS.
- [ ] **Step 5: Write the deploy docs** in `deploy/README.md`:
  - Step 13, "The triage page", rewritten: `/triage/` serves the moved page,
    which leads to `/shop/#triage`; nothing to write in `triage/config.js`,
    which stays on euterpe unused until `/triage/` is retired; the smoke check
    `triage page served` checks the moved page and the 新刊 files.
  - Under "Deploying to euterpe", one paragraph: `deploy:sync` runs
    `deploy:migrated` first, so it needs the tunnel (step 5) and `MIGRATE_DSN`,
    and stops, naming the files, while any migration is unapplied.
  - Step 29, "The unified app", one line per command:
    1. Mac: `mise run deploy:tunnel` in one terminal.
    2. Mac: the dry run, then the migration, as step 25 gives them
       (`env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate -- --dry-run`,
       expecting `would apply 20261223000100_candidate_decisions.sql`; then
       without `--dry-run`, expecting `applied …`).
    3. Mac:
       `env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:sync`.
       No root step, no worker rebuild (D17).
    4. Mac: `mise run deploy:smoke` passes `triage page served` and
       `shop app served`.
    5. The devices, as D17's "Moving the installs over".
  - Step 15 checked for triage mentions; none is left that the moved page
    contradicts.
- [ ] **Step 6: Format.** Run `mise run format` and `mise run check`. Expected:
      clean.
- [ ] **Step 7: Commit.**
      `jj commit -m "feat(deploy): deploy:sync refuses while a migration is unapplied (#356)"`

### Task 10: Verification, the scenario map and Gate 4

**Files:**

- Modify: `openspec/changes/unified-app/tasks.md` (tick each item whose task is
  done and tested)

- [ ] **Step 1: Run every check.**
  - `mise run db:test`: every pgTAP file passes, snapshot current.
  - `uv run --locked pytest -q`: PASS.
  - `mise run check:stack`: PASS (the CI `stack` workflow runs it on the PR).
  - `mise exec -- openspec validate unified-app --strict`: valid.
  - `mise run check`: clean.
  - `rg -n 'from\("個別資料"\)|dismiss_discovered' app/shop/triage.js`: no match
    (one write path).
- [ ] **Step 2: Check the scenario map below**: each test named exists and
      passed in the stack run. Copy the map into the PR body.
- [ ] **Step 3: Write the PR body**: `Fixes #318`, `Fixes #379`, and "Part of
      #356" (the change issue stays open until archive); the
      `release_pending_copies` body diff from Task 1; the scenario map; the Gate
      4 steps below. `#362` is left open (see its issue).
- [ ] **Step 4: Gate 4, on the devices** (owner, after Task 9's step 29 has run;
      names as the screen shows them):
  - **iPhone, 漫画女神:** open it online; it reloads into the new version with
    nothing to sign in. Tap ☰: it lists 買い物リスト, 検索, 会計,
    購入履歴, 新刊, then 日本語, English and サインアウト. Tap
    新刊: the round barcode button at the bottom right is gone, and the
    sections 未登録の出版社名 and 追加した資料, when they have anything, sit
    above the candidate cards. Tap ☰ → 買い物リスト: the barcode button is
    back.
  - **iPhone, offline:** turn on Airplane Mode and open 漫画女神. Tap the number
    beside 要確認の追加 (if shown): 新刊 opens at 追加した資料, each
    with 再照会 and 取り下げる. 新刊 says
    「オフラインです。接続すると読み込みます」. Turn Airplane Mode off: the
    candidate cards appear without a tap.
  - **iPad, 漫画女神:** open it online, tap ☰ → 新刊: candidate cards
    (title, 版, 巻次, 発売日, 出版社, ISBN, Amazon's cover where it has one)
    with the buttons 買いたい, 後で, 調べる and 見送り, and no sign-in. On a
    volume you do want, tap 買いたい: the card leaves; tap ☰ →
    買い物リスト: that title and 巻次 is listed as 買いたい. Close 漫画女神
    from the app switcher and open it again: it opens on 新刊.
  - **iPad, the old 新刊 icon:** open it. It shows 「新刊は
    漫画女神に移りました…」 and the English line, with nothing to tap. If it
    opens 漫画女神's sign-in instead, stop and tell the builder
    (`navigator.standalone` was not true there). Then delete the 新刊
    icon.
- [ ] **Step 5: Commit.**
      `jj commit -m "docs(openspec): unified-app verified; scenario map (#356)"`

## Sizes (real work, no padding)

About 12.5 h in all, as the design's Size gives it; review fixes are inside each
task.

| Task | What                                               | Size   |
| ---- | -------------------------------------------------- | ------ |
| 1    | migration, pgTAP (20 cases), `db:dump`, aal1 check | 2.5 h  |
| 2    | `triage` outbox kind, overlay join, 要確認 text    | 1.75 h |
| 3    | the view, menu entry, CSS, i18n, precache; 7 tests | 2 h    |
| 4    | decisions from the cards; 6 tests                  | 1.5 h  |
| 5    | reopen rule and `#triage`; 1 test                  | 0.75 h |
| 6    | adds and 出版社 names moved; 6 tests retargeted    | 1 h    |
| 7    | sign-in and loader tests on the shop (5)           | 0.75 h |
| 8    | moved page, staging, icons, smoke, unit tests      | 1 h    |
| 9    | `migrate.py --check`, `deploy:migrated`, README    | 0.75 h |
| 10   | checks, scenario map, PR, Gate 4 steps             | 0.5 h  |

## Scenario → test map

Verified in Task 10 (2026-12-21): all 48 `#### Scenario:` titles in both spec
deltas are rows below, and every test named below exists in the tree and passed
(`-m stack` run: 98 passed; `tests/app`: 219 passed; pgTAP via `db:test`). No
scenario lacks a test.

Stack tests are in `tests/deploy/test_shop_stack.py` unless named otherwise;
pgTAP cases are in `supabase/tests/400_candidate_decisions.test.sql`. "existing"
marks a test already on main that keeps covering an unchanged scenario.

### client/shopping-pwa

| Scenario                                        | Test                                                                                           |
| ----------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| The iPad reopens on 新刊                        | `test_triage_reopen_rule` (first part)                                                         |
| The address names 新刊                          | `test_triage_reopen_rule` (second part)                                                        |
| Otherwise the app opens on the shopping list    | `test_triage_reopen_rule` (third part)                                                         |
| Opening the list                                | existing `test_language_toggle`                                                                |
| Views from the menu                             | `test_language_toggle` (five views, Task 3)                                                    |
| 新刊 from the menu                              | `test_triage_menu_entry`                                                                       |
| Back to shopping from the menu                  | `test_triage_menu_entry`                                                                       |
| Kept adds counted and listed first              | `test_kept_adds_ask_for_owner` (retargeted)                                                    |
| Next retry shown                                | `test_kept_adds_ask_for_owner`                                                                 |
| Retry from the app                              | `test_add_outcome_shown` (retargeted)                                                          |
| 出版社 chosen from the app                      | `test_kept_adds_ask_for_owner`                                                                 |
| Withdrawn offline                               | `test_kept_adds_ask_for_owner`                                                                 |
| The record decides the 出版社                   | `test_kept_adds_ask_for_owner`                                                                 |
| Printed name linked offline                     | `test_kept_add_actions_offline`                                                                |
| A 出版社 created for the printed name           | `test_publisher_variants_listed`                                                               |
| An existing edition run offered                 | `test_kept_add_actions_offline`; existing bun `test_edition_offer_existing_and_new`            |
| A new edition run offered                       | existing bun `test_edition_offer_existing_and_new`                                             |
| A separate work from the app                    | `test_kept_add_actions_offline`                                                                |
| No making from the book for a non-Japanese ISBN | `test_kept_add_actions_offline`; existing bun `test_owner_nodes_from_offers`                   |
| A warning shown on the settled add              | existing bun `test_warning_lines`                                                              |
| Awaiting NDL shown                              | `test_kept_add_actions_offline`                                                                |
| The count opens 新刊                            | `test_kept_add_actions_offline` (count tap at 390 px, offline); `test_kept_adds_ask_for_owner` |
| Queue survives a relaunch                       | existing `test_queue_survives_relaunch`                                                        |
| Partial failure keeps the rest                  | existing `test_partial_replay`                                                                 |
| Serialization failure retried                   | existing `test_40001_retried`                                                                  |
| Refused write kept for attention                | existing `test_refused_write_attention`                                                        |
| A 新刊 decision made offline is queued          | `test_triage_offline_decision_queued`                                                          |
| Scan from the floating button                   | existing `test_language_toggle`; existing `test_camera_off_away_from_scan`                     |
| Clear of the content's end                      | existing `test_isbn_not_truncated_320px`                                                       |
| Hidden on 新刊                                  | `test_triage_menu_entry`                                                                       |

### client/triage-page

| Scenario                                      | Test                                                                                       |
| --------------------------------------------- | ------------------------------------------------------------------------------------------ |
| Password alone shows nothing                  | `test_password_alone_shows_nothing` (extended)                                             |
| Candidates listed at aal2                     | `test_triage_lists_candidates_at_aal2`                                                     |
| One sign-in for the whole app                 | `test_triage_lists_candidates_at_aal2`; `test_triage_menu_entry`                           |
| A new candidate appears on return             | `test_triage_menu_entry`                                                                   |
| Marking a candidate wanted                    | `test_triage_decisions_set_status`                                                         |
| Queuing a later volume                        | `test_triage_decisions_set_status`                                                         |
| Dismissing a candidate                        | `test_triage_decisions_set_status`; pgTAP `dismiss: deletes the copy, keeps the ISBN seen` |
| Handled elsewhere reaches 要確認              | `test_triage_stale_cards`; pgTAP `conflict: another op`                                    |
| The owner's choice beats the worker's release | `test_triage_stale_cards`; pgTAP `release then decide`, `release then another device`      |
| A replay is not a conflict                    | `test_triage_replay_is_not_a_conflict`; pgTAP `replay: the same op after the copy moved`   |
| A failed write keeps the candidate            | `test_triage_refused_dismissal_reaches_attention`; pgTAP `has_records`                     |
| Credit line present                           | `test_triage_lists_candidates_at_aal2`; `test_shop_page_has_credit_line`                   |
| English from the app's menu                   | `test_triage_english_from_menu`                                                            |
| Shown offline                                 | `test_triage_offline_says_so_and_reloads_on_reconnect`; `test_kept_add_actions_offline`    |
| Reloads when the network returns              | `test_triage_offline_says_so_and_reloads_on_reconnect`                                     |
| Wanted in 新刊, listed in the shop            | `test_triage_offline_decision_queued`; `test_triage_kind_in_the_queue`                     |
| In a browser tab                              | `test_moved_page`                                                                          |
| From the old Home Screen icon                 | `test_moved_page`                                                                          |
