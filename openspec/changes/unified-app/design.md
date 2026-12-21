# Design: unified-app

Change issue: #356. Gate 1 approved the proposal on 2026-12-21; this is the Gate
2 design. It replaces the Gate 1 stub, whose decisions D1–D9 are kept here, with
D3 and D4 revised for the owner's approach choice (B, below).

## Changed since Gate 1

The owner chose approach B on 2026-12-21: one write path for the whole app. That
changes what was approved at Gate 1, so the owner should review these first.

**Spec deltas** (`specs/client/…`):

1. **shopping-pwa, "Offline write queue"** (MODIFIED). Gate 1 excepted
   新刊候補's decisions from the queue. Now they go through it, like every write
   except adds, which is main's text again plus a sentence naming the decisions.
   The scenario "A 新刊候補 decision is not queued" is replaced by
   "A 新刊候補 decision made offline is queued".
2. **triage-page, "A candidate can be kept or dismissed"** (newly MODIFIED; Gate
   1 left main's text alone). Each decision is a queued write. The candidate
   leaves the list as soon as the decision is queued, and a refused decision
   goes to 要確認. Main's scenarios "Marking a candidate wanted", "Queuing a
   later volume" and "Dismissing a candidate" now say "once the queue is sent".
   Main's "A failed write keeps the candidate" keeps its name but now means: a
   refused dismissal lands in 要確認, and the candidate is listed again on the
   next reload. Two scenarios are new:
   - "Handled elsewhere reaches 要確認";
   - "A replay is not a conflict".
3. **triage-page, "新刊候補 needs the network"** (ADDED). It now covers only the
   list: the decision clauses are gone. The scenario "A candidate decided
   elsewhere" moved to item 2 as "Handled elsewhere reaches 要確認".
4. **triage-page, "A kept candidate reaches the shopping list"** (ADDED). The
   copy is on the shopping list **at once**, from the device's snapshot, online
   or offline. Gate 1 had it arrive through a sync run on leaving 新刊候補.

**Proposal** (`proposal.md`). Its passages written for online-only decisions are
revised in place, each marked "(revised at Gate 2)":

- What Changes items 4 and 6;
- the non-goal "Offline 新刊候補";
- "No schema, migration, RPC…";
- Modified Capabilities;
- Impact;
- the Q2 answer.

**What B adds to the build:** one migration (a table and an RPC, D10), and one
new outbox kind in `sync.js` (D3). Gate 1 had neither.

## Intent

In the owner's words (2026-12-21): "I want one icon on the homescreen for
漫画女神, and to unify the data flow for the apps so that they don't end up
drifting out of currency with each other."

Two goals, then:

- **One icon.** 新刊候補 becomes a view of the app at `/shop/`.
- **One data flow.** A decision on a candidate is written the way every other
  write in the app is written: queued on the device, applied to the local
  snapshot at once, and sent by the same replay. So the shopping list never
  disagrees with what was just decided in 新刊候補, whatever the signal.

## Goals

- 新刊候補 is one more ☰ entry in 漫画女神, with the app's sign-in, language,
  service worker and install.
- A decision (買いたい, 後で, 調べる, 見送り) is an outbox write, replayed with
  `withRetry` like every other kind.
- A 買いたい, 後で or 調べる shows on the shopping views the moment it is made,
  offline included.
- A decision another device (or the discovery worker) beat lands in 要確認,
  named by title and 巻次. A replay of this device's own decision never does.
- The old `/triage/` address and the old Home Screen icon lead to the app.

## Non-goals

- **Candidates offline.** The list is read live each time (Gate 1, Q2). The
  owner declined putting it in the snapshot.
- **The look.** That belongs to Claude Design's audit (#335, and the
  `ui-audit-rules` change). This change only moves triage's styles across,
  scoped to the view (D12).
- **#270** (title filter, batch actions), **#188** (display title), and **#189**
  (書影 covers). Each is its own change, built on this view.
- **Moving the app off `/shop/`, and retiring `/triage/`** (Gate 1). Both wait
  until after the trip.
- **An undo for a queued decision.** The old page had none either. A wrong
  decision is corrected on the shopping list, as now.

## Anti-goals

Things this design must not do:

- **No second write path.** No `db.from("個別資料").update(...)` left in the
  view. Nothing in 新刊候補 writes except through `enqueue`.
- **No conflict shown for the device's own write.** A decision this device
  already applied must never read as "handled elsewhere" (D10).
- **No candidate in IndexedDB**, beyond the snapshot rows the shop already keeps
  (`shop_pending_copy`, `shop_copy`).
- **No new navigation** outside the ☰ menu (Gate 1, Q4).
- **No control that breaks the audit's rules** (`ui-audit-rules` D2, D5). New
  and moved buttons keep the shop's `white-space: nowrap` and 44 × 44.

## Constraints

- **Deadline: Thursday 2026-12-24.** The owner leaves about 12-25, and the Japan
  trip milestone is due 12-24. Gate 3, the build, Gate 4, the merge and the
  deploy all fit before then. The size (below) is about one working day.
- **Existing installs keep their data.** The scope (`/shop/`), the `storageKey`
  (`manga-megami-shop`) and the IndexedDB database (`shop`, version 1) don't
  change. An unsent outbox survives the update (D1).
- **IndexedDB schema stays at version 1.** No new store is needed. New prefs
  keys and a new outbox kind fit the existing stores.
- **Deployed migrations are never edited.** The RPC is a new migration, and
  reaches euterpe only through `deploy:migrate` over `deploy:tunnel`.
- **ADR-007:** SERIALIZABLE everywhere. The RPC can fail with 40001, and
  `withRetry` retries it.
- **ADR-003 (amended):** every authenticated request needs aal2. PostgREST's
  pre-request `require_second_factor()` covers the new function with no extra
  code.
- **The discovery worker also moves pending copies** (`release_pending_copies`,
  daily at 03:30 JST): released ones go to `want` or `queued`. "Handled
  elsewhere" includes the worker, not only another device.
- **No NDL request,** even read-only, without the owner's OK. Nothing here needs
  one: the view reads `discovery_candidates` from the database.

## Approaches

### B. One write path: decisions go through the outbox (chosen)

A decision is enqueued as outbox kind `triage`. It is applied to the snapshot in
the same IndexedDB transaction, and replayed by `sync.js`'s pass with
`withRetry`, like `status` or `purchase`. The candidate list is still read live.

- **For:** one write path, so nothing can drift; a 買いたい is on the shopping
  list instantly; a weak signal never loses a decision; conflicts arrive where
  every other conflict arrives (要確認); the replay, retry and auth handling are
  the existing, tested code.
- **Against:** needs an idempotent server call, which means a migration (D10).
  Decisions can't be undone before they're sent (no worse than today). A
  conflict is reported later, in 要確認, not on the card.

### A. Shared client, direct writes, and a sync on leaving (rejected)

新刊候補 keeps its direct conditional update (`status = 'pending'`), using the
app's `db` client, and the app runs its sync when the owner leaves the view (the
Gate 1 design).

- **For:** no migration, no new outbox kind; the conflict shows on the card at
  once, as it does today.
- **Against:** two write paths. Between the decision and the next sync, the
  shopping list disagrees with 新刊候補 (the drift window). If the signal drops
  mid-decision, the decision is lost, and only an error line on the card says
  so. That is the "drifting out of currency" the owner wants gone.

### Offline candidates in the snapshot (rejected at Gate 1)

`discovery_candidates` joins `SNAPSHOT_SOURCES`, so 新刊候補 works offline too.

- **For:** triage on a plane.
- **Against:** the owner declined it at Gate 1 (Q2). It adds a source fetched on
  every sync, for a list that is used at home. Approach B gives the part that
  matters on the road: decisions survive a weak signal.

### A header switch between shopping and 新刊候補 (rejected at Gate 1)

A two-way switch in the header, in place of a menu entry.

- **For:** one tap between the two halves.
- **Against:** the owner chose the ☰ entry at Gate 1 (Q4). The header is
  already full at 320 px, and the audit's header-and-menu change is reworking
  it.

## Decisions

D1, D2 and D5–D9 are the Gate 1 decisions, unchanged. D3 and D4 are revised for
B. D10 onwards are new. Each new choice not made by the owner is marked
**Claude's call**, with its reason.

### D1. One install: the shop's (Gate 1, unchanged)

The app stays at `/shop/`, with its scope, manifest, name (漫画女神), icon,
`storageKey` (`manga-megami-shop`) and service worker. Keeping the scope keeps
each existing install's session, snapshot and outbox.

### D2. 新刊候補 is a view of the shop app (Gate 1, unchanged)

Its markup moves into `app/shop/index.html` as
`<section id="view-triage" data-view-panel="triage" hidden>`, with its card
template. `app/triage/triage.js` becomes `app/shop/triage.js`, a module of the
app, which uses:

- `auth.js`'s `db`, `timed` and `leftAfterAuthError`;
- `sync.js`'s `enqueue` and `withRetry`;
- `i18n.js`'s `t` and `applyLabels`;
- `cover.js`.

What goes from the old module: its own `createClient`, `LABELS`, `withRetry`,
sign-in forms, OTP form, sign-out, EN toggle, ⟳ button, `#notice` toast,
`inFlight` set and `visibilitychange` and `online` listeners. The app already
has each of these. `PRECACHE` gains `triage.js`, and `VERSION` is regenerated by
`mise run shop:version`.

### D3. Decisions are queued; the list is read live (revised for B)

- **The list** is read from `discovery_candidates` with `withRetry`:
  - when the view is shown;
  - after every sync pass that ends `ok` while the view is shown (launch,
    foreground, `online`, 同期, pull-down);
  - so also when the network returns, since `online` runs a sync.

  It is never stored. Offline, the view says so (D15's label) and lists nothing.

- **A decision** is
  `enqueue("triage", {copy_id, decision}, applyLocal, {label, row})`. `decision`
  is one of `want`, `queued`, `research` and `dismiss`.
  - `meta.label` is `labelOf(candidate)` (title and 巻次, as `cart.js` names a
    copy). `meta.row` is the candidate row, for D11.
  - Neither is sent: the replay sends only `op_id`, `copy_id` and `decision`.
  - Dismiss still asks `window.confirm` first, with the old wording.
- **Then:** the card leaves the list, and the app calls `sync()` (no feedback
  strip), as a cart toggle does.
- **A candidate with a `triage` entry in the outbox is not listed,** even when a
  reload brings it back before the entry is sent.
- **A candidate whose decision was refused is listed again by the next reload**
  if it is still pending (the refused dismissal, has_records). The list reads
  the server, so this needs no client rule.
- **The replay** is its own function in `sync.js`:
  `db.rpc("decide_candidate", {op_id, copy_id, decision})`, inside
  `withRetry(timedRequest(...))`. It is not `replayRpc`, because the arguments
  aren't the payload whole.
- **`classifyError`:** a 23505 naming `candidate_decision_pkey` reads as
  `replayed`, as `purchase_op_pkey` does.
- **`failure()`** keeps the error's `hint` in `reason`, beside `code`, `message`
  and `details`, so `attentionText` can tell the cases apart (D13).

### D4. Navigation: one more entry in the ☰ menu (revised for B)

Unchanged from Gate 1:

- the 新刊候補 entry;
- the scan button hides on 新刊候補;
- reopening on 新刊候補 when it was the last view shown;
- `/shop/#triage` opens 新刊候補.

What B changes: leaving 新刊候補 **no longer triggers a sync**. Gate 1 needed
that sync to bring a kept candidate to the shopping list. Under B the snapshot
already holds it (D11), and the decision's own `sync()` sends it.

- **The menu's order** (Claude's call: the views first, then settings):
  1. 買い物リスト, 検索, 会計, 購入履歴;
  2. **新刊候補**;
  3. the rule, 日本語, English, サインアウト.

  It is a `<button data-menu="triage" data-i18n="menuTriage">`. It inherits
  `#menu button`, so it is 44 px high with a one-line label.

- **The scan button:** `showScanButton()` hides `#scan-fab` when `panelShown` is
  `"scan"` or `"triage"`.
- **The menu marks 新刊候補 current** by the existing `aria-current` loop in
  `showPanel`.

### D5. One sign-in: the shop's session (Gate 1, unchanged)

Triage's own forms, EN toggle and sign-out go. Sign-out in the menu signs out of
the whole app. `showView`, on leaving the app view, empties the candidate list
as it empties `#list`, so no titles stay behind a sign-in form.

### D6. `/triage/` becomes a moved page (Gate 1, unchanged, plus one cleanup)

`app/triage/` keeps only a new `index.html`, with an inline script and no
`config.js`, `supabase.js`, manifest or icons:

- **In a browser tab:** `location.replace("/shop/#triage")`.
- **Installed** (`navigator.standalone`, or
  `matchMedia("(display-mode: standalone)")`): it says, in Japanese and English,
  that 新刊候補 is now in
  漫画女神, and links to `/shop/#triage`.
- **The old page's leftovers** (Claude's call). The script removes the old
  page's `localStorage` keys: `triage.lang`, and supabase-js's default session
  key `sb-<first label of the host>-auth-token`. It reads neither.
  - Why: the old install's container would otherwise keep a live refresh token
    nobody uses.
  - It is two `removeItem` calls, and the spec forbids only _reading_ a session.

### D7. No route change; the 漫画女神 icon (Gate 1, unchanged)

- `serve.json` and the compose mounts stay.
- `deploy:stage-apps` stages only `index.html` into `triage/`: no icons, no
  `amazon-mark.png`, no need for the private `triage.png`.
- The owner's `triage.png` stays in the private folder, unused.

### D8. Tests move, not duplicate (Gate 1, unchanged; detail in D16)

### D9. Full process (Gate 1, unchanged)

Gate 2 approves this design, and Gate 3 approves `plan.md`.

### D10. An idempotent decision RPC, keyed by op id (Claude's call)

**Why it needs a migration.** The obvious alternative is the existing `status`
kind with `from: 'pending'`, a compare-and-set that reads "already at `to`" as
done. It can't tell this device's applied write from someone else's in two
cases:

- a dismissal: the copy is gone either way;
- this device's `queued` got through, its answer was lost, and the copy then
  moved on (the owner put it in the cart on the iPhone) before the replay.

Both would show a false "handled elsewhere", which the anti-goals forbid.
Recording the op id makes the replay exact, as `purchase_op` does for
`record_purchase`.

**Migration** `supabase/migrations/20261223000100_candidate_decisions.sql`:

- **Table `candidate_decision`:**
  - `op_id uuid PRIMARY KEY`;
  - `copy_id integer NOT NULL`;
  - `decision text NOT NULL CHECK (decision IN ('want', 'queued', 'research', 'dismiss'))`;
  - `created_at` and `modified_at`, with the `update_modified_at()` trigger.
- **Its `COMMENT ON TABLE`:**
  - carries `FD: op_id -> copy_id, decision`;
  - says why `copy_id` has no foreign key: a dismissal deletes the
    個別資料, and the record must outlive it. A RESTRICT key would make every
    dismissal fail. The column is named `copy_id`, not `個別資料_id`, so it
    doesn't read as a reference.
  - The natural key is `op_id`, the client's id, as in `purchase_op`. `copy_id`
    is not unique: a copy reset to pending by hand can be decided again.
- **Function
  `decide_candidate(op_id uuid, copy_id integer, decision text) RETURNS jsonb`:**
  - `LANGUAGE plpgsql`, `SECURITY INVOKER`, `SET search_path = public, pg_temp`.
    Arguments are qualified as `decide_candidate.op_id` inside, as
    `record_purchase` does.
  - **Why INVOKER:** the owner already has UPDATE and DELETE on 個別資料
    (`dismiss_discovered` is INVOKER for the same reason). The function only
    puts the steps in order, inside one transaction. The repository's rule is
    DEFINER only for what the caller may not do itself (as `want_magazine_issue`
    writing `item_origin`), and nothing here is such a case.
    `is_loaded_manifestation`, which reads `ingest`, is already DEFINER and is
    called as it is.
- **The function's steps:**
  1. **Replay.** If a `candidate_decision` row has this `op_id`:
     - when its `copy_id` and `decision` match, return
       `{"decision": …, "replayed": true}`, writing nothing;
     - otherwise raise `22023` (an op id reused for another decision: a client
       bug, refused to attention).
  2. **Unknown decision.** One outside the four raises `22023`.
  3. **Lock the copy** (`FOR UPDATE`). If it is missing, raise `P0002` with HINT
     `handled_elsewhere`: dismissed elsewhere. This device's own dismissal would
     have hit step 1.
  4. **Not a candidate.** A loaded copy (`is_loaded_manifestation`) raises
     `55000` with no hint: it was never a candidate.
  5. **Already at the decision.** If the status already equals a `want`,
     `queued` or `research` decision (the worker or another device chose the
     same), go to step 7 without an UPDATE. Claude's call: the owner's intent
     holds, so it isn't a conflict.
  6. **Moved on.** Otherwise, if the status is not `pending`, raise `55000` with
     HINT `handled_elsewhere` and DETAIL the current status (the enum value as
     text).
  7. **Apply.**
     - For `want`, `queued` or `research`: `UPDATE 個別資料 SET status`.
     - For `dismiss`: `PERFORM dismiss_discovered(copy_id)`. Its refusals pass
       through, including `55000` with HINT `has_records`. Its own not-pending
       check can't fire after step 6.
  8. **Record.** Insert the `candidate_decision` row, and return
     `{"decision": …, "replayed": false}`.

  Every refusal aborts the transaction, so a refused decision records no row,
  and a later fix (the owner deciding again) is a new op.

- **Grants:**
  - `REVOKE EXECUTE ON FUNCTION decide_candidate(uuid, integer, text) FROM PUBLIC, anon, service_role, discovery_worker`,
    then `GRANT EXECUTE … TO authenticated`.
  - On the table:
    `REVOKE ALL … FROM anon, authenticated, service_role, discovery_worker`,
    then `GRANT SELECT, INSERT … TO authenticated`. The log is append-only: no
    UPDATE or DELETE for anyone but `postgres`.
- **Comments:** `COMMENT ON FUNCTION` states the steps, the refusals with their
  SQLSTATEs and hints, and the spec requirement it serves (`client/triage-page`,
  "A candidate can be kept or dismissed"; this design D10).
- **pgTAP,** `supabase/tests/400_candidate_decisions.test.sql`, one transaction.
  Each line is one assertion or one small group:
  - **grants:** `anon`, `service_role` and `discovery_worker` can't execute;
    `authenticated` can. On the table, `authenticated` has SELECT and INSERT but
    not UPDATE or DELETE.
  - **want:** sets the status, records the op, and returns `replayed: false`.
  - **replay:** the same op again returns `replayed: true`, after the copy has
    moved to `in cart` meanwhile, and writes nothing.
  - **conflict:** another op on that copy raises `55000`, HINT
    `handled_elsewhere`, DETAIL `in cart`.
  - **dismiss:** deletes the copy and keeps `seen_identifier`. Its replay
    returns `replayed: true`. Another op's dismissal of the gone copy raises
    `P0002`, HINT `handled_elsewhere`.
  - **has_records:** a copy with a `purchase_item` row raises `55000`, HINT
    `has_records`, and records no op.
  - **already there:** a copy the worker already set to `want` (set by hand in
    the test), decided `want`, succeeds.
  - **loaded:** a loaded pending copy raises `55000` with no hint.
  - **bad input:** an unknown decision raises `22023`, and so does an op id
    reused with another decision.
  - **Not tested:** aal1 refusal. `require_second_factor` is PostgREST's, and is
    covered by the stack test (D16).
- **`manga.sql`:** regenerated by `mise run db:dump`. `db:test` checks the
  harness rules: the FD line, the natural key (the PK), RESTRICT (no FK here),
  and the anon grants.

The old page's direct conditional update stays possible for anyone holding a
session (the owner has UPDATE on 個別資料). Only the app stops using it.

### D11. The optimistic snapshot update, and how the server settles it (Claude's call)

**Applied at once** (`applyLocal`), in `enqueue`'s transaction, which already
spans `snapshot`:

| Decision                   | `shop_pending_copy`                | `shop_copy`                                                                                       |
| -------------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------- |
| `want`/`queued`/`research` | the copy's row removed, if present | that row added with `status` = the decision (or, if absent, a row built from the candidate: D11a) |
| `dismiss`                  | the copy's row removed, if present | nothing                                                                                           |

All three kept statuses are in `shop_copy`'s view filter (`research`, `queued`,
`want`, …), so the copy appears in the right preset at once.

**D11a. A candidate not in `shop_pending_copy`.** This happens when it was
discovered after the last snapshot, which is common, since the worker runs at
03:30 and the list is live. The row is built from the candidate's own columns:

- `個別資料_id`, `体現形_id`, `著作の優先タイトル`, `edition_type`, `巻次`,
  `出版社`, `isbn`;
- `status` = the decision;
- `term_ids: []` and `series_ids: []`;
- every other `shop_copy` column `null`.

It is kept in `meta.row`, so a re-apply can use it too. The builder checks that
`lists.js` sorts and renders a row with null readings, シリーズ and paths (a
fallback to the title for the sort key, if needed). The next refresh replaces it
with the real row.

**Re-applied** on each fresh snapshot while the entry is still queued
(`REAPPLY.triage`). It does the same as `applyLocal`, so a refresh that arrives
before the send doesn't bring the candidate back to `shop_pending_copy`, or take
the copy off the shopping list. `REAPPLY`'s signature gains the entry
(`REAPPLY[kind](t, entry.payload, entry)`), so it can reach `meta.row`.

**A hazard for the builder.** `setLocalStatus` joins concurrent changes to a
source inside one transaction (`waitingStatus`). A queued 買いたい and a later
cart toggle of the same copy are both re-applied in one overlay. If the `triage`
re-apply's put to `shop_copy` is issued on its own `get`, it can overwrite the
toggle's `in cart`, or the toggle can miss the row. The insert must join the
same per-transaction pending change for `shop_copy` (extend `waitingStatus` to
carry "insert this row" as well as "set this status"). A unit-level or stack
test pins it: decide 買いたい offline, put the copy in the cart offline, force a
refresh, and see `in cart`.

**Settled by the server's answer** (the existing pass, no new path):

- **Done or replayed:** `settle()` removes the entry. The pass's refresh, which
  always follows the sends, brings the server's rows, which now agree with the
  local change. Nothing to revert.
- **Refused** (`attention`): `toAttention()` moves the entry. The same pass's
  refresh then replaces the snapshot without re-applying it (only outbox entries
  are re-applied). That reverts the local change: a copy someone else set to
  `want` shows as `want`, and a dismissal refused for `has_records` puts the
  copy back in `shop_pending_copy`. No undo code is needed. That is how `status`
  refusals already revert.
- **Kept** (offline, auth, 40001 past retries): stays queued. The local change
  stays, and is re-applied on every refresh.

**`SETTLED.triage`.** This is the rule that clears a 要確認 item when a fresh
snapshot shows it no longer needs the owner:

- For `want`, `queued` or `research`: the item clears when the copy appears in a
  `COPY_SOURCES` source at that status. The owner made the same choice elsewhere
  afterwards.
- For `dismiss`: never auto-cleared. A copy missing from every source can't be
  told apart from one that is `purchased`, so the owner clears it with 消去.

### D12. Styles: triage.css folds into shop.css, scoped (Claude's call)

The candidate rules of `triage.css` are appended to `shop.css` under a
`/* 新刊候補 (unified-app D12) */` heading, each selector prefixed with
`#view-triage`. These are `#empty`, `#list`, `.candidate …`, `.error` and
`.actions`.

- **Dropped,** because the shop's own rules cover them:
  - `:root` and the palette (`test_app_theme.py` already pins the two as equal);
  - `[hidden]`, `body`, `header`, `h1`, `nav`, `button`, `button.primary`;
  - the forms, `#notice` and `#credit`.
- **Why one file:** one file less to precache, and the audit restyles one
  stylesheet. Scoping keeps `.candidate` and `.actions` from touching the shop's
  cards.
- **One change, so that nothing breaks the audit's rules.** Under the shop's
  `button` rule the actions inherit `white-space: nowrap` and the 44 px minimum.
  In triage's four-column grid a nowrap label would then overflow its button at
  320 px. So `#view-triage .actions` becomes
  `display: flex; flex-wrap: wrap; gap: 0.5rem`, and the 420 px media query
  goes. This is `ui-audit-rules` task 2.2's fix, made here because the move
  would otherwise break its D2. No other restyling.

### D13. 要確認 for decisions (Claude's call)

The 要確認 strip (`#attention`) shows on 新刊候補. `showPanel` hides it only
on 購入履歴, so this needs no code; the design just confirms it.

`attentionText` gains a branch for kind `triage`. The name is `meta.label`
(title and 巻次), and the reason comes from `reason.hint`:

| Server answer                   | Text (ja / en; final wording is #335's label pass)                                                                            |
| ------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| 55000, hint `handled_elsewhere` | 「{label}: 他で処理済み（現在 {status}）」 / "{label}: already handled elsewhere (now {status})", with `statusLabel(details)` |
| P0002, hint `handled_elsewhere` | 「{label}: 他で処理済み（見送り済み）」 / "{label}: already handled elsewhere (dismissed)"                                    |
| 55000, hint `has_records`       | 「{label}: 購入記録があるため見送りできません」 / the old page's English                                                      |
| anything else                   | the generic `{label}: {message} ({code})`                                                                                     |

The items have 消去 only (no 「ボードに戻す」, which is for purchases). This
gives Japanese text for this kind's refusals. #399's general fix, for the other
kinds, stays in #399.

### D14. Remembering the view, and `#triage` (Claude's call)

- **Where "last shown" is stored:** the `prefs` store in IndexedDB, key `view`,
  value `"triage"` or `"list"`.
  - The brief suggested `localStorage` beside the language, but the language is
    not in `localStorage`: it is `prefs`' `lang` key, read in `boot()`. So
    `prefs` _is_ beside the language, and `boot()` already awaits prefs before
    its first `showPanel`.
  - `showPanel` writes `"triage"` for 新刊候補, and `"list"` for any other
    panel, scan included, so a launch after the scan view opens on
    買い物リスト as the spec says. The write is not awaited, and a failed write
    is ignored.
- **`#triage`:** `boot()` reads `location.hash`. If it is `#triage`, it clears
  it with `history.replaceState(null, "", location.pathname + location.search)`,
  so a later reload follows the remembered view instead. Then:
  - the first panel is `"triage"` when the hash said so, or when `prefs.view` is
    `"triage"`;
  - otherwise it is `"list"`.

  A `hashchange` listener does the same while the app runs (a link to `#triage`
  tapped from the moved page in the same tab).

- **The first paint:** `boot()` today shows the cached list before `route()`.
  When the first panel is 新刊候補, it shows that panel with 読み込み中…
  instead. `route()` loads the candidates once the session is at aal2.
  - Offline launch (`route()`'s `"offline"` view): the panel says offline. The
    `online` sync then loads it (D3).

### D15. Pull-down and the ⟳ button (Claude's call)

- **Pull-down on 新刊候補** runs the app's normal `sync({feedback: true})`: send
  the outbox, then refresh the snapshot. After the pass, `syncPass` reloads the
  candidates when 新刊候補 is shown and the pass ended `ok`. `pullAllowed()`
  needs no change: the view is inside `#app`, and the scan view is hidden.
- **The order matters:** the list is read after the sends, so a decision just
  sent doesn't flash back as a candidate.
- **⟳ goes.**
  - 同期 in the queue strip, and pull-down, do the same, and more (they also
    send queued decisions).
  - On the iPad, pull-down is the gesture the shop already has.
  - The audit's yardstick puts reload in ☰ ("One menu"). A separate reload
    button would be a second control for one action.
- **The old offline label** pointed at ⟳ (「接続したら ⟳ で読み込み直します」).
  It becomes 「オフラインです。接続すると読み込みます」 / "You're offline. The
  list loads when you reconnect." Final wording is #335's.

### D16. Tests (Claude's call on which triage tests survive)

Triage's WebKit tests in `tests/deploy/test_stack.py` move to
`tests/deploy/test_shop_stack.py`. They then run on the shop's harness
(`_shop_context`, `shop_signed_in`, `world`), which serves `/shop/**` from the
files with service workers blocked. Each survivor is retargeted, not copied.
Tests whose subject is now shop code that already has a test are dropped, per
`tests-carry-their-weight`.

| Old triage test                                                        | Fate                                                                                                                                                                     |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `lists_candidates_at_aal2`                                             | kept; also asserts `#credit` is visible on the view ("Credit line present")                                                                                              |
| `empty_list_says_so`                                                   | kept                                                                                                                                                                     |
| `want_sets_status`, `queued_sets_status`                               | merged into one test: two candidates, `want` and `queued`; DB statuses after the sync                                                                                    |
| `dismiss_removes_candidate`                                            | kept; `seen_identifier` still holds the ISBN                                                                                                                             |
| `failed_write_keeps_candidate`                                         | retargeted to B's meaning of "A failed write keeps the candidate" (a `purchase_item` row; 要確認 says has_records)                                                       |
| `offline_says_so_and_reloads_on_reconnect`                             | kept                                                                                                                                                                     |
| `stale_copy_is_not_overwritten`                                        | becomes "Handled elsewhere reaches 要確認" (and the shopping list then shows `want`)                                                                                     |
| `amazon_cover`                                                         | kept (the mark's path is now `amazon-mark.png` under `/shop/`)                                                                                                           |
| `credit_line`                                                          | folded into the first row                                                                                                                                                |
| `message_follows_language_toggle`                                      | becomes "English from the app's menu"                                                                                                                                    |
| `list_is_cleared_when_session_drops`                                   | kept, against the view                                                                                                                                                   |
| `aal1_cannot_dismiss` (API only)                                       | stays in `test_stack.py`; also calls `decide_candidate` at aal1 and expects refusal                                                                                      |
| `password_alone_shows_nothing`, `aal1_session_asks_for_code`           | dropped: `test_password_alone_shows_nothing` (shop) covers the app's one sign-in; its assertion gains "no candidate card"                                                |
| `missing_config…`, `slow_config…`                                      | dropped: the shop's loader tests cover `app.js`'s import                                                                                                                 |
| `full_width_code…`, `signin_submit_disabled…`, `code_submit_disabled…` | dropped if the shop's stack tests already cover `auth.js`'s code normalisation and `whileBusy`; the builder confirms each, and retargets any that has no shop equivalent |
| `reload_keeps_in_flight_card_disabled`                                 | dropped: decisions are local and instant, so there is no in-flight card                                                                                                  |
| `action_auth_error_returns_to_code_prompt`                             | dropped: the outbox's auth handling is `test_error_classes`                                                                                                              |
| `benign_errors_do_not_cover_a_working_page`                            | dropped if the shop has the same test of `app.js`'s identical handler; otherwise retargeted                                                                              |

**New stack tests,** each covering several scenarios:

1. **Menu:**
   - 会計 → 新刊候補: listed, marked current, menu closed, scan button hidden,
     no sign-in form;
   - → 買い物リスト: marked, scan button back;
   - a copy discovered meanwhile, then → 新刊候補: listed.
2. **Reopen:**
   - show 新刊候補, reload: 新刊候補;
   - 買い物リスト last, open `/shop/#triage`: 新刊候補, and the hash is cleared;
   - 会計 last, open `/shop/`: 買い物リスト.
3. **Offline decision:**
   - with the list shown, go offline and choose 買いたい: the card
     goes, 送信待ち
     +1, 買い物リスト lists the copy as `want`;
   - back online: the DB has `want`, and nothing waits.
4. **Replay:** route `/rest/v1/rpc/decide_candidate` to pass the request to the
   server and then abort the response. The app retries. The DB has the
   decision, 要確認 is empty, and nothing waits.
5. **Moved page:**
   - in a tab, the address becomes `/shop/#triage`;
   - with `navigator.standalone` set true by an init script: it stays, shows the
     message and the link, and makes no `/rest` or `/auth` request.

**Unit tests:**

- `tests/app/test_triage_vendor.py` is **deleted**:
  - its vendor checksum is the shop's `test_vendor_pins`;
  - `config.js` and loader-order checks have no subject once
    `app/triage/triage.js` is gone;
  - its credit check moves into `tests/app/test_shop_files.py` as one test on
    the shop's `index.html` (the shop's credit has no unit test today).
- `tests/app/test_app_theme.py`: the triage palette pairing, the triage manifest
  test and the `triage.png` staging checks go. A check that staging writes only
  `triage/index.html` replaces them.
- `tests/deploy/test_smoke.py` and `test_deploy_tasks.py` follow D17.
- `test_shop_files.py`'s precache check picks up `triage.js` with no change.

**Scenario → test mapping** goes in the PR, as Gate 4 requires.

### D17. Deploy (Claude's call on the order)

1. **Migration first,** by the documented route (`deploy:tunnel`, then
   `deploy:migrate`, dry run first; `deploy/README.md`).
   - A client that arrives first is harmless: until the function exists,
     `decide_candidate` answers PostgREST's PGRST202 (404). `classifyError`
     reads that as `stop`, so decisions wait in the outbox.
   - Migration first just avoids that wait.
2. **Then the apps:** `deploy:stage-apps` and `deploy:sync`. No root step, no
   compose or route change, no worker rebuild.
3. **`deploy:smoke`'s `triage page served` is rewritten:**
   - `/triage` → 302 → `/triage/`;
   - `/triage/` 200, linking `/shop/#triage`, and naming no `config.js`;
   - `/shop/triage.js` 200 with a JavaScript type;
   - `/shop/manifest.json` 200 as JSON, named 漫画女神, and one icon it names
     200 as `image/png`. That last check is what #318 asked for, now for the one
     manifest left.
4. **`deploy/README.md`:**
   - step 13 is rewritten: the moved page, nothing to write in
     `triage/config.js`, which stays on euterpe unused until `/triage/` is
     retired;
   - step 15 is checked for triage mentions.

**Moving the installs over** (owner, after `deploy:sync`):

- **iPhone (漫画女神):** open it online. It finds the new `VERSION` and reloads.
  The session, snapshot and outbox are kept. ☰ now lists 新刊候補.
- **iPad (漫画女神 and 新刊候補):**
  1. Open 漫画女神 online. It reloads into the new version. Choose 新刊候補
     in ☰: the candidates are listed, with no sign-in.
  2. Open the old 新刊候補 icon. It should show the moved page (message and
     link), not redirect.
  3. Delete the old icon.

  **Gate 4 check:** step 2 also shows whether the old icon had storage of its
  own. If the moved page redirected instead of showing its message,
  `navigator.standalone` wasn't true there, and the builder looks again. Each
  installed web app having its own storage is from Apple's documentation, not
  observed (Gate 1).

- **If the iPad has no 漫画女神 icon:** open `/shop/` in Safari, Share → Add to
  Home Screen, sign in once (password and code).

## Relation to `ui-audit-rules` (#335)

`ui-audit-rules` (drafted by Claude Design, not yet in the repo) adds a
capability `client/app-design` for both apps:

- labels on one line;
- names that break only between their parts;
- 44 × 44 tap areas;
- every string in both languages.

It fixes `triage.css`, `triage.js` and `shop.css`, and adds triage stack tests.
This change moves those same triage files and tests into the shop.

**Order: unified-app first.** The guess is right, for three reasons:

- **The audit's 新刊候補 fixes then land once, in the shop's view.** Its task
  2.2 (nowrap actions in a wrapping row) is done here by D12. Its triage header
  scenario ("The header at 320 px": 「サインアウト」 and the title) loses its
  subject, since 新刊候補 has no header of its own. The shop's header is "Every
  label in the shop at 320 px".
- **Its 巻次 span** (task 3.2) is written once, in `app/shop/triage.js`, rather
  than in `app/triage/triage.js` and then moved.
- **Its strings test** (D6) reads one table, the shop's `LABELS`, which now
  holds 新刊候補's strings.

Audit first costs more:

- unified-app would move fixed CSS and new tests, and rebase a triage.css that
  the audit had changed;
- the audit would have written triage header fixes and a triage-page test
  harness that unified-app then deletes.

**What `ui-audit-rules` must rebase over** when unified-app has merged:

- `app/triage/` holds only the moved page: no `triage.css` or `triage.js`;
- 新刊候補's styles are the `#view-triage` section of `shop.css`, and its module
  is `app/shop/triage.js`;
- the triage stack tests are in `test_shop_stack.py`, on the shop's harness, so
  its "新刊候補 in WebKit" helper is the shop's;
- its scenarios "新刊候補's actions with a cover at 390 px" and "新刊候補's
  controls" still hold, against the view;
- "The header at 320 px" should be reworded to the app's header, or dropped;
- its tasks 1.1 and 2.2 shrink (the `.actions` row is already a wrapping flex
  row);
- its D6's "新刊候補's strings" means the shop's `LABELS`.

**If the audit merges first** instead, this change carries its 新刊候補 fixes
into the `#view-triage` section and moves its new tests. That is about half an
hour more here.

**No delta collision.** `ui-audit-rules` modifies shopping-pwa "Cards show every
value in full". This change doesn't touch that requirement. It modifies "A
header menu reaches the purchase list", "Offline write queue" and "Scanning
starts from a floating button", and the audit modifies none of those.

**The audit's rules, here:** not applied. Nothing built here breaks them:

- the 新刊候補 menu entry and the moved actions are shop `button`s, so nowrap
  and at least 44 × 44 (D4, D12);
- the actions row wraps between whole buttons (D12).

**The audit's yardstick** (its design, "not added by this change"):

| Rule                    | This change                                                                                                                                                                                                                            |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Size classes            | **Left** to the 新刊候補 layout change. Today both pages are a 40 rem column, so folding in changes nothing on the iPad.                                                                                                               |
| One menu                | **Left** to the header-and-menu change (storage line). This change moves _towards_ it and adds nothing to the bar: triage's EN, ⟳ and サインアウト go, and 新刊候補 uses ☰'s language and sign-out.                                   |
| Scan button stays clear | **Left** to the header-and-menu change. That change will modify "Scanning starts from a floating button" (owner, 2026-12-21), which this change also modifies (hidden on 新刊候補), so it must start from this change's archived text. |

**Order with the future header-and-menu change:** it will also modify "A header
menu reaches the purchase list", so it should start after this change is
archived.

## Open review findings

From
`gh issue list -R othiym23/manga-db --state open --search "<term> in:title,body"`,
run on 2026-12-21. The terms were `app/shop/app.js`, `app.js`, `sync.js`,
`index.html`, `app/triage`, `triage.js`, `triage.css`, `triage`, `withRetry`,
`showPanel`, `SETTLED`, `attention` and `outbox`.

**Fixed here** (the PR says `Fixes #N`):

- **#318** (deploy:smoke: check the triage manifest and an icon are served). The
  triage manifest and icons go, and D17's smoke check does the same for the
  shop's manifest and an icon, which the issue also suggested. Closed as done in
  its surviving form.
- **#379** (Triage page: the kept-add and 出版社 variant actions). Claude's
  call: closed as superseded.
  - It asked for the shop's kept-add actions on the triage page because the page
    had no outbox and the iPad used the page.
  - After this change, the iPad's 新刊候補 _is_ the shop app, whose 検索
    view and 要確認の追加 count already offer every one of those actions,
    through the outbox.
  - If the owner wants them on the 新刊候補 view itself, say so at Gate 2, and
    it stays open as a layout question for #270's change instead.

**Left open:**

- **#399** (warning and refusal text in English). This change gives Japanese
  text for its own kind's refusals (D13). The general fix (a SQLSTATE → label
  map for every kind, and `shop_add_warning`'s ids) is its own work across
  `adds.js` and the schema.
- **#391** (sync lock follow-ups). None of its three items is on the decision
  path's behaviour. Its item 2 (`lockedPass` timeout detection) is a one-liner
  the builder may fold in if `sync.js` is open anyway, but it isn't needed here.
- **#270** (filter and batch actions on 新刊候補). Its own change, built on this
  view (Gate 1).
- **#189** (書影 covers on triage cards). Blocked by #74. The Amazon covers stay
  as they are.
- **#188** (display title on cards). Needs a schema change to
  `discovery_candidates`. Its own change.
- **#178** (how a pending discovered copy gets purchase rows). An investigation.
  This change only routes its symptom (`has_records`) to
  要確認 (D13).
- **#362 and #295** (flaky shop stack tests). This change doesn't edit those
  tests or the code they suspect.
- **Matched by the search but not about these files:** #356 is this change.
  #310, #291, #82, #324, #255, #54 and #407 mention triage, `SETTLED` or
  `app.js` in passing.

## What's left to the builder

- **Names:**
  - the i18n keys for 新刊候補's labels (`menuTriage` and the moved triage keys,
    prefixed where they clash with the shop's, such as `title` and `queued`);
  - the CSS selector details under `#view-triage`;
  - the new stack tests' names.
- **Where the "candidates hidden while queued" filter reads the outbox:** one
  `all("outbox")` per list render is enough at this scale.
- **Whether `EDITIONS`** (edition_type → English) moves into `i18n.js`, or stays
  in `triage.js`.
- **The D11a fallback row,** and any null-tolerance it needs in `lists.js`,
  checked against `renderList`'s sort and card template.
- **The D11 hazard:** how `waitingStatus` is extended so a re-applied insert and
  a status change to `shop_copy` in one transaction both land. It needs a test
  that fails first.
- **Which dropped triage tests have no shop equivalent** (D16's conditional
  rows), checked by reading the shop's tests, not assumed.
- **The `proposal.md` revisions** are done in this commit. `tasks.md` is
  rewritten at step 3.

## Size

About **9 hours** of work, by part:

| Part                                                                                                                                                                      | Time  |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- |
| Migration, pgTAP, `db:dump` (D10)                                                                                                                                         | 1.5 h |
| `sync.js`: the `triage` kind, local apply and re-apply with the `waitingStatus` join, `SETTLED`, `classifyError`, `failure().hint`, `attentionText` (D3, D11, D13)        | 1.5 h |
| The view: `triage.js` ported, markup, menu entry, i18n keys, scan hiding, `prefs.view` and `#triage`, sync hooks, CSS fold, `sw.js` and `VERSION` (D2, D4, D12, D14, D15) | 2.5 h |
| Moved page, `stage_apps.py`, `smoke.py`, README (D6, D7, D17)                                                                                                             | 1 h   |
| Tests: retargeting about 10 triage tests, 5 new stack tests, unit test edits (D16)                                                                                        | 2 h   |
| Review fixes and CI                                                                                                                                                       | 0.5 h |

The owner's deploy steps (migration, sync, the two devices) take about 15
minutes, outside this estimate.
