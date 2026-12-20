# Design: settle-kept-adds

**Gate 1 approved 2026-12-19** (comment on #281; #280 folded in). This is the
Gate 2 design (docs/workflow.md step 2), written 2026-12-19 on `main` at
`cb48ce0` (after #306 receipt-details, #308 and #313). Inputs: `proposal.md` and
its Gate 1 answers, the spec deltas in this folder, issues #280, #281 and #309,
ADR-003, ADR-006, ADR-007 and ADR-012, `scripts/discover/adds.py`, the shop
migrations (`20261215000100_shop_purchases.sql`,
`20261215000200_shop_add_processing.sql`, `20261219000200_receipt_details.sql`,
`20261219000300_purchase_views.sql`), `app/shop/` (`adds.js`, `sync.js`,
`app.js`, `index.html`, `i18n.js`, `cache.js`), `tests/discover/test_adds.py`,
`supabase/tests/300_purchases.test.sql`, `310_add_processing.test.sql` and
`tests/deploy/test_shop_stack.py`.

Each decision says who made it:

- **owner, 2026-12-19:** answered at Gate 1;
- **design call:** made while writing this design, not yet seen by the owner.
  The real choices among them are numbered under "Design calls" at the end.

## Owner decisions carried in (owner, 2026-12-19)

- An add stores its copy's status, `want`, `queued` or `research`, default
  `want`; the processor gives the new copy that status (#280).
- `not_found` adds are retried weekly, without end; the kept list shows each
  one's next retry date. "I want to avoid periodic tasks that I need to remember
  to do."
- Kept adds needing the owner are counted, except `already_tracked` (shown as
  登録済み, not counted).
- Actions: retry, withdraw, and choose the 出版社 when several matched. The
  other kept cases are a known gap tracked in #309, not "fix it in Studio" by
  design: "requiring fixes in Studio is an antipattern".
- Shown in the shop app only. A withdrawn add is kept, as an outcome in its own
  side table. The actions and a change of status go through the offline write
  queue.

## Today (file:line)

- **The add row** `shop_add` (`20261215000100_shop_purchases.sql:38-50`): op id,
  ISBN, title, note. Outcomes are side tables, `shop_add_added` and
  `shop_add_kept` (`:104-126`); a deferred trigger keeps them exclusive
  (`:154-185`). `shop_add_state` names the state (`added`, `kept`, else
  `queued`); its current text is `20261219000200_receipt_details.sql:1025-1046`.
- **Grants.** `authenticated` has default SELECT, INSERT, UPDATE and DELETE on
  the add tables (`20261215000100_shop_purchases.sql:213-216` revokes only the
  worker's); the worker reads them
  (`20261215000200_shop_add_processing.sql:11-12`) and writes only through
  `keep_add` and `apply_add`, SECURITY DEFINER, granted to it alone
  (`:252-261`).
- **The processor** (`scripts/discover/adds.py`): `_DUE` (`:77-82`) takes queued
  adds and `not_found` adds whose kept row is older than `RETRY_NOT_FOUND`, 7
  days (`:50`). `_one_publisher` keeps an add as `ambiguous` with detail
  `"2 publishers"` and no names (`:218-229`). `describe` calls it first
  (`:306`). `_outcome` reads the reason back, and reads a NULL reason as `added`
  (`:359-366`).
- **`apply_add`** (`20261219000200_receipt_details.sql:1580-1825`) returns
  without writing for any kept reason but `not_found`, and deletes a `not_found`
  kept row before retrying (`:1613-1619`). An unbought add's copy is always
  `want` (`:1756-1759`).
- **`keep_add`** (`20261215000200_shop_add_processing.sql:18-43`) upserts the
  kept row; the upsert's `modified_at` dates the next weekly retry.
- **The app** writes an add straight into `shop_add` with a PostgREST upsert,
  ignore-duplicates, by op id (`app/shop/sync.js:228-238`). Kinds the outbox
  replays: `status`, `purchase`, `add` (`:242`). A refusal goes to `attention`
  for SQLSTATE class 22, 23, P0001 or 55000; anything else stops the pass and
  keeps the write (`:43-57`). `knownAdds` merges `shop_add_state` with the
  device's unsent adds, newest first (`app/shop/adds.js:68-100`); `renderAdds`
  draws them with no button (`:110-128`), under 追加した資料 at the foot of the
  検索 view (`app/shop/index.html:238-241`, `app/shop/app.js:698`). The queue
  strip above every view shows 送信待ち and 未送信の追加
  (`index.html:91-106`, `app.js:902-909`).
- **Labels** (`app/shop/i18n.js:133-146`): the add states, the reasons, and the
  copy statuses `research` 調査中, `queued` 購入保留中, `want` 買いたい.

## Decisions

### D1. The add's status: a NOT NULL column, `copy_status` (owner, 2026-12-19; name: design call)

```sql
ALTER TABLE shop_add
ADD COLUMN copy_status item_status NOT NULL DEFAULT 'want',
ADD CONSTRAINT shop_add_copy_status_check
CHECK (copy_status IN ('want', 'queued', 'research'));
```

- **`item_status`, not a new enum:** it is the copy's status, and `apply_add`
  writes it into `個別資料.status` unchanged. The CHECK limits it to the three
  choices, so `in cart` is refused with 23514 (scenario "Status outside the
  add's choices rejected").
- **Existing rows read `want`** through the default, which is what `apply_add`
  gave them anyway. `record_purchase` inserts a bought add without the column,
  so it reads `want` and is never used (D2).
- **The table comment's `FD:` line** becomes
  `op_id -> isbn, title, note, copy_status`.
- **Rejected:** a side table `shop_add_status` with no row meaning `want`
  (ADR-006 rule 3 is about a missing relationship; this is an attribute every
  add has, with a default). Gate 1 already chose a column.

### D2. A bought add carries no status (design call; delta corrected)

A bought add's copy is `purchased` or `duplicate` whatever the add says
(`apply_add`, `:1761-1799`). So the app shows no status on a bought add (it
knows one by `shop_add_state.購入_id`), and `set_add_status` refuses one
with 55000. The proposal says checkout "offers no choice"; the deltas then said
every add not added or withdrawn shows and changes its status, bought ones
included. Both deltas now say "not bought" (D14).

### D3. Withdrawn: a third outcome table, inside the exclusivity check (owner, 2026-12-19)

```sql
CREATE TABLE shop_add_withdrawn (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    kept_reason shop_add_kept_reason NOT NULL,
    kept_detail text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);
-- FD: shop_add_id -> kept_reason, kept_detail
```

- **It keeps the reason it was kept for,** so the record says what the owner
  gave up on. `kept_detail` is nullable like `shop_add_kept.detail` (ADR-006 §4,
  notes-like).
- **`shop_add_outcome_exclusive`** is replaced by a version that counts the
  add's rows across the three tables and fails with 23514 when more than one
  exists, and gets a third constraint trigger on `shop_add_withdrawn` (scenario
  "One outcome at a time").
- **`shop_add_state`** puts `withdrawn` in its CASE **before** the `queued`
  fallback. This is the one line that stops the processor looking a withdrawn
  add up: `_DUE` takes `state = 'queued'`. A test pins it (scenario "A withdrawn
  add is not looked up").
- **The worker never writes it.** `apply_add` and `keep_add` both return without
  writing for a withdrawn add, so a pass that raced the owner's withdrawal does
  nothing (D9).

### D4. Which 出版社 matched, and which the owner chose: two tables (owner, 2026-12-19; shape: design call)

```sql
CREATE TABLE shop_add_kept_publisher (
    shop_add_id integer NOT NULL
        REFERENCES shop_add_kept (shop_add_id) ON DELETE RESTRICT,
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (shop_add_id, 出版社_id)
);

CREATE TABLE shop_add_publisher_choice (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);
-- FD: shop_add_id -> 出版社_id   (the choice)
```

- **The matched 出版社 hang off the kept row,** so they exist only while the add
  is kept, and say what the latest lookup found. `keep_add` replaces them on
  every keep: a later lookup that matches differently (a 出版社 merged or added
  since) replaces the list. Every path that deletes a kept row (retry, choose,
  withdraw, `apply_add`'s `not_found` retry) deletes its rows first.
- **The choice hangs off the add,** and outlives the kept row it was chosen
  from: the add goes back to `queued`, and the processor reads the choice when
  it next describes the record. If that pass keeps the add again for another
  reason (several 著作, say), the choice stays and is used on the retry after.
- **Both `出版社_id` columns are indexed** (CLAUDE.md: index FK columns).
- **Rejected:** an `integer[]` on `shop_add_kept` (no FK to 出版社; ADR-006
  wants rows), and the names in `detail` text (the app would parse prose).

### D5. `shop_add_state` gains three columns at its end (design call)

Appended after `購入_id` (`CREATE OR REPLACE VIEW` can only append):

| Column          | Value                                                                                           |
| --------------- | ----------------------------------------------------------------------------------------------- |
| `copy_status`   | `shop_add.copy_status`                                                                          |
| `next_retry_at` | for a `not_found` kept add, `shop_add_kept.modified_at + add_retry_interval()`; else NULL       |
| `publishers`    | for a kept add naming 出版社, a JSON array of `{"出版社_id", "native_name"}` by name; else NULL |

and `state` gains `withdrawn` (D3), with `reason` and `detail` read from the
withdrawn row for a withdrawn add.

- **One view, not a second one:** the app already syncs `shop_add_state` whole
  (`app/shop/cache.js:41`), and the worker reads it. A second view would be a
  second snapshot source and a join on the device.
- **`add_retry_interval()`** is a new IMMUTABLE SQL function returning
  `interval '7 days'`, with a comment citing Gate 1 question 2. The view uses
  it, and the processor's `_DUE` becomes
  `WHERE s.state = 'queued' OR s.next_retry_at <= now()`, so the interval lives
  in one place and `RETRY_NOT_FOUND` goes from `adds.py`. Granted to
  `authenticated` and `discovery_worker`.
- **`native_name`** is 出版社's name column (`adds.py:222`); the JSON key
  follows it.

### D6. The owner's writes: four functions, by the add's op id (owner, 2026-12-19; signatures: design call)

| Function                                                  | Allowed from                              | Writes                                                                 |
| --------------------------------------------------------- | ----------------------------------------- | ---------------------------------------------------------------------- |
| `set_add_status(add_op_id uuid, status item_status)`      | queued or kept, not bought                | `shop_add.copy_status`                                                 |
| `retry_add(add_op_id uuid)`                               | kept                                      | deletes the kept row and its 出版社 rows: `queued`                     |
| `choose_add_publisher(add_op_id uuid, 出版社_id integer)` | kept, naming that 出版社                  | upserts the choice; deletes the kept row and its 出版社 rows: `queued` |
| `withdraw_add(add_op_id uuid)`                            | kept (and, per design call 3, not bought) | moves the kept row's reason and detail into `shop_add_withdrawn`       |

- **By op id,** because an add made on the device has no server id until it is
  sent, and the outbox replays the add before any action on it (replay order is
  creation order, `sync.js:59-64`).
- **Each locks the `shop_add` row `FOR UPDATE`,** as `keep_add` and `apply_add`
  do, so an owner write and a worker pass on one add run one after the other,
  and at SERIALIZABLE (ADR-007) the loser retries.
- **Safe to repeat.** A repeat finds the add already where the first call left
  it and returns without writing: `retry_add` on a `queued` add;
  `choose_add_publisher` on a `queued` add whose choice is that 出版社;
  `withdraw_add` on a `withdrawn` add; `set_add_status` to the status it has.
  Each returns the add's state as text.
- **Refusals:** 55000 when the add is not in a state the action applies to
  (added, withdrawn, or queued without the matching earlier call), 22023 for a
  出版社 the kept add does not name, P0002 for no such op id.
- **SECURITY DEFINER, owned by `postgres`, EXECUTE for `authenticated` only,**
  as `apply_add` and `keep_add` are for the worker. The worker calling one gets
  42501 (scenario "The worker cannot withdraw").
- **The functions become the owner's only write path to an add after it is
  made** (design call 4): `authenticated` loses UPDATE and DELETE on `shop_add`,
  `shop_add_added`, `shop_add_kept` and `shop_add_purchase`, and gets only
  SELECT on the new tables. It keeps INSERT on `shop_add` and
  `shop_add_purchase` (the app's upsert and `record_purchase`, SECURITY
  INVOKER). A PostgREST upsert with ignore-duplicates is
  `ON CONFLICT DO NOTHING`, which needs INSERT only. Studio runs as `postgres`
  and is unaffected. Rejected: leaving the grants, which lets a direct PATCH
  change the status of an added add and skip every rule above.

### D7. `apply_add` gives the copy the add's status (owner, 2026-12-19)

Step 1 reads `copy_status` with the ISBN. Step 4's unbought insert
(`:1756-1759`) writes `copy_status` instead of `'want'`. The bought path is
unchanged. The 体現形-exists path that makes a copy (no copy in a want-list or
owned status) reaches the same insert, so it gets the add's status too. Step 1
also returns NULL for a withdrawn add. The function comment is updated to match.

### D8. The processor: name the 出版社, use the choice, read the outcome (design call)

In `scripts/discover/adds.py`:

- **`Add`** gains `publisher_id: int | None`, from a LEFT JOIN of
  `shop_add_publisher_choice` in `due_adds`.
- **`_one_publisher(conn, c, chosen)`** returns `chosen` when given, without
  reading the record's 出版社 name (spec: "use the chosen 出版社 instead of
  matching the record's 出版社 name"). Otherwise, as today, and when several
  match it raises `_Keep("ambiguous", f"{n} publishers", publishers=ids)`.
- **`_keep`** passes the ids to `keep_add`, whose new signature is
  `keep_add(shop_add_id, reason, detail DEFAULT NULL, publishers integer[] DEFAULT NULL)`.
  The old three-argument function is dropped and the grants re-made.
- **`describe(conn, c, publisher_id=None)`** passes the choice through.
- **`_outcome`** reads `state` as well as `reason`, and returns `"withdrawn"`
  when `apply_add` found the add withdrawn; today a NULL reason reads as `added`
  (`:366`), which would report a withdrawn add as added. The report's kind is
  `ADD_KEPT` for it, detail `withdrawn`.
- **`_DUE`** reads `next_retry_at` (D5). The add tick's pace, budget and lock
  wait are unchanged; retries are ordinary turns at the NDL lock (ADR-012 §2).

### D9. The worker and the owner on one add at once

- **The owner withdraws while a pass looks the add up.** The pass read the add
  as due, sent its request outside any transaction (`_tracked` commits before
  the request, `adds.py:420`), then calls `apply_add` or `keep_add`. Both lock
  the add first and find it withdrawn: `apply_add` returns NULL, `keep_add`
  returns without writing. The pass reports `withdrawn`. Nothing is made.
- **The owner retries or chooses while a pass keeps the add.** If the owner's
  call commits first, the add is queued and `keep_add` then keeps it again with
  what the pass found; the owner's choice survives (D4) and is used on the next
  pass. If the pass commits first, the owner's call finds it kept and applies.
  Either order ends in a state the owner can act on.
- **`keep_add` on an added add** still raises 55000 (`:33-36`), as today.

### D10. The app: choosing the status (owner, 2026-12-19; labels: design call 1)

- **The add form and the untracked scan result** each get a three-button group
  before 追加, `role="radiogroup"`, buttons with `aria-pressed`, 買いたい
  pressed until another is tapped: one tap stays one tap for the usual case. The
  pressed style is the existing `button[aria-pressed="true"]` rule
  (`shop.css:78-81`), which the theme change keeps.
- **`saveAdd`** takes `copy_status` and puts it in the outbox payload and the
  device's add; `replayAdd` sends it in the upsert. A device add without it
  (queued before this ships) sends none and reads `want` on the server.
- **Checkout** offers no choice: `record_purchase` makes its adds (D2).
- **In the list,** each add that is queued or kept and not bought shows the same
  three buttons with its status pressed; a tap queues `add_status` (D12).

### D11. The app: kept adds ask for the owner (owner, 2026-12-19; layout: design call 2)

- **The count.** The queue strip (`index.html:91-106`) gains
  `<p id="kept-adds" hidden>要確認の追加 <button>N</button></p>` beside
  未送信の追加, shown when N > 0. N counts kept adds whose reason is not
  `already_tracked` and that have no unsent action (D12). Tapping it opens the
  検索 view and scrolls to 追加した資料. The strip is above every view, so the
  owner sees the count wherever they are.
- **The order.** `knownAdds` sorts the counted kept adds first, newest first,
  then the rest newest first, as today.
- **Each kept add** shows, besides its ISBN, title, note, 要確認, reason and
  detail:
  - for `not_found`, 「次回照会 12/25」 from `next_retry_at`, as the device's
    local date (the owner travels; the date is what they read). When that time
    has passed and the add is still kept, 「まもなく照会」: the tick is waiting
    for its turn at NDL (design call 5);
  - for several 出版社, 「出版社を選ぶ」 and one button per 出版社 name;
  - 「再照会」 (retry), not for `title_only`, which has no ISBN to look up;
  - 「取り下げる」 (withdraw), after a `confirm()` naming the add, as
    `confirmCartOwned` asks before a duplicate: withdrawn is final.
  - `already_tracked` adds show 登録済み and no actions: they need nothing.
- **Styles:** the 出版社 buttons and 再照会 carry `class="primary"`; 取り下げる
  is plain. Text uses `--muted` and `--error` only, never `--accent` (D15).
- **A withdrawn add** stays in the list, below the counted ones, reading
  取り下げ済み.

### D12. The app: four outbox kinds (owner, 2026-12-19)

| Kind            | Payload                  | Replay                        | Local effect until the snapshot replaces it |
| --------------- | ------------------------ | ----------------------------- | ------------------------------------------- |
| `add_status`    | `{add_op_id, status}`    | `rpc("set_add_status")`       | the add shows the new status                |
| `add_retry`     | `{add_op_id}`            | `rpc("retry_add")`            | 送信待ち; not counted; no buttons           |
| `add_publisher` | `{add_op_id, 出版社_id}` | `rpc("choose_add_publisher")` | the same                                    |
| `add_withdraw`  | `{add_op_id}`            | `rpc("withdraw_add")`         | the same                                    |

- **`knownAdds` overlays the outbox:** it reads the queued entries of these
  kinds and marks each add with its unsent action, so the list and the count
  show the owner's action at once, offline included (spec: "the add SHALL show
  the owner's action until the server's state replaces it"). Once replayed and
  refreshed, the server's row says the rest.
- **Refusals** go to `attention`, as every write's do. `SETTLED` clears one when
  the snapshot shows the action took effect another way: `add_retry` and
  `add_publisher` when the add is no longer kept, `add_withdraw` when it is
  withdrawn, `add_status` when the add's status is the one asked for. A
  withdrawal refused because the worker added the add first stays in
  `attention`, reading why, until dismissed.
- **P0002 joins the data errors** in `classifyError`'s pattern (`sync.js:43`):
  an action on an add the server refused (never made) would otherwise stop every
  pass behind it for good. The add itself is in `attention` already.
- **Sent as RPCs,** with `withRetry` for 40001, as `replayPurchase` is.

### D13. Labels (design call 1)

| Key                  | 日本語                                                     | English                                         |
| -------------------- | ---------------------------------------------------------- | ----------------------------------------------- |
| status choices       | 買いたい / 購入保留中 / 調査中 (the existing `status.*`)   | the existing English labels                     |
| `keptAdds`           | 要確認の追加                                               | Adds to check                                   |
| `nextLookup`         | 次回照会 {date}                                            | Next lookup {date}                              |
| `lookupSoon`         | まもなく照会                                               | Lookup due                                      |
| `retryAdd`           | 再照会                                                     | Look up again                                   |
| `choosePublisher`    | 出版社を選ぶ                                               | Choose the publisher                            |
| `withdrawAdd`        | 取り下げる                                                 | Withdraw                                        |
| `confirmWithdraw`    | この追加を取り下げますか？取り下げると、もう照会しません。 | Withdraw this add? It won't be looked up again. |
| `addState.withdrawn` | 取り下げ済み                                               | Withdrawn                                       |

The status choices reuse the app's labels since #299, not #280's 欲しい / 後で
/ 調べる: one word per status everywhere in the app (design call 1). 照会 is the
word the app already uses for an ISBN lookup (`i18n.js:113`).

### D14. Spec deltas edited by this design

- **`catalog/volume-drafts`, "An add records an untracked volume":** "Until an
  add is `added` or `withdrawn`, the owner SHALL be able to change its status"
  becomes "Until an add that was not bought is `added` or `withdrawn` …", and a
  scenario "Status of a bought add is fixed" is added (D2). The proposal said a
  bought add offers no choice; the delta had not carried that to a change of
  status.
- **`client/shopping-pwa`, "An add says which status its copy gets":** "Each add
  that is not `added` or `withdrawn`" becomes "Each add that is not bought,
  `added` or `withdrawn`" (D2).
- **Not edited:** `proposal.md` (the Gate 1 record). If design call 3 is
  answered (a), "The owner settles a kept add" gains one sentence and a scenario
  at the plan step, as written in that call.

### D15. Order with other changes

- **receipt-details archives first** (proposal): this change's "Processing adds
  a found volume to the want list" delta is written against its text.
- **`pwa-theme-and-icons`** (designed, not merged) removes `--accent` and adds
  `button.primary`. This change's new UI uses `class="primary"` and only the
  tokens both versions define (`--muted`, `--error`, `--line`), so it works
  merged before or after the theme: before, `.primary` has no rule and the
  buttons are plain; after, they are filled. Whichever merges second rebases
  over the other's `shop.css`, `index.html` and `sw.js` `VERSION`; no other
  conflict is expected.
- **`release-pending-copies`** (#282) touches neither the add tables nor the add
  tick.

### D16. Deploy

`deploy:migrate` before the app files: an app that sends `copy_status` to a
database without the column is refused with a PostgREST schema error, which the
outbox keeps and retries (`sync.js:40-42`), so the wrong order only delays the
add. Then `deploy:sync`, the worker rebuilt and restarted (`deploy/README.md`
step 12), and the shop's new `VERSION`. The owner's check on the phone: add 1
retried from the kept list, add 2 showing its next retry date and set to 調査中,
and the add form offering three statuses. One "Before this closes" OWNER line,
as the issue already has.

## Open findings on files this change touches

Searched with
`gh issue list -R othiym23/manga-db --state open --search '"<name>" in:title,body'`
for `adds.py`, `apply_add`, `keep_add`, `shop_add`, `adds.js`, `sync.js`,
`i18n.js`, `app.js`, `index.html`, `cache.js`, `kept`, `310_add_processing`,
`test_adds` and `test_shop_stack` (2026-12-19):

- **#280, #281:** this change.
- **#309:** the follow-up for the other kept cases; left open by Gate 1.
- **#292** (a same-titled work matches the wrong 著作, `adds.py`): left open. It
  changes how a record is matched, a non-goal here; its fix keeps such an add as
  `ambiguous`, which this change makes visible and retryable.
- **#254** (in-person NDL priority; add passes overlapping): left open. Weekly
  retries stay scheduled work; part 1's pass lock is unaffected by D9, which
  relies on row locks, not on one pass at a time.
- **#314** (a sync pass skipped as `busy` across tabs is not retried,
  `sync.js`/`app.js`): left open. It affects every outbox kind equally, the new
  ones included, and its fix (wait for the Web Lock) is separate from adds; it
  arises only with the app open twice.
- **#295** (flaky `test_cart_undo_restores_status`): left open; a test this
  change does not touch.

## Risks

- **A withdrawn add looked up anyway,** if `shop_add_state`'s CASE ever puts
  `queued` before `withdrawn`. Pinned by the "A withdrawn add is not looked up"
  test through `_DUE` itself, not a copy of it.
- **Revoking `authenticated`'s UPDATE and DELETE** (D6) could break a write
  nobody listed. The app's only add write is the insert, and `record_purchase`
  inserts only; the existing stack tests for adds and checkout run against the
  new grants.
- **Two 出版社 that are one publisher entered twice** (add 1, Gate 1 question
  8): choosing either catalogues the volume under that row; merging the rows
  later is Studio work today. Not this change's to fix.
- **The weekly retry spends one NDL request per `not_found` add per week, for
  ever.** At today's few adds this is nothing; the kept list shows each date so
  the owner can withdraw what NDL will never have.

## Size

By the real work:

| Part                                                                                                                | Estimate |
| ------------------------------------------------------------------------------------------------------------------- | -------- |
| Migration: column, two 出版社 tables, withdrawn, exclusivity, view, `keep_add`, `apply_add`, four functions, grants | 2 h      |
| pgTAP in `300_purchases` and `310_add_processing`, `manga.sql`                                                      | 1.5 h    |
| `adds.py` (choice, names, outcome, `_DUE`) and `test_adds.py`                                                       | 1 h      |
| App: status buttons, count, order, retry date, actions, four kinds, overlay, labels                                 | 3 h      |
| Stack tests (extending the add tests), one `check:stack` run                                                        | 1.5 h    |
| **Total**                                                                                                           | **9 h**  |

## Scenario → test plan

pgTAP in `supabase/tests/300_purchases.test.sql` (the add row) and
`310_add_processing.test.sql` (processing and the owner's functions); Python in
`tests/discover/test_adds.py` (stub NDL client); WebKit in
`tests/deploy/test_shop_stack.py`. "Existing" means a test that already covers
the scenario and gains an assertion.

| Delta, scenario                                                         | Test                                                                                           |
| ----------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| volume-drafts: ISBN-only add                                            | existing `shop_add isbn only` (300) + `copy_status = 'want'`                                   |
| volume-drafts: Add for research                                         | 300: insert with `copy_status = 'research'`, queued                                            |
| volume-drafts: Status outside the add's choices rejected                | 300: `in cart` → 23514                                                                         |
| volume-drafts: Status of a kept add changed                             | 310: `set_add_status` on a kept `not_found` add → `research`, still kept                       |
| volume-drafts: Status of an added add is fixed                          | 310: `set_add_status` on an added add → 55000; status and copy unchanged                       |
| volume-drafts: Status of a bought add is fixed (D14)                    | 310: `set_add_status` on a bought add → 55000                                                  |
| volume-drafts: Empty add rejected, Price barcode rejected, Replayed add | existing (300)                                                                                 |
| volume-drafts: One outcome at a time                                    | existing exclusivity test (300) + withdrawn and kept in one transaction → 23514                |
| volume-drafts: Unknown work added                                       | existing `test_adds_new_work`                                                                  |
| volume-drafts: The add's status is the copy's                           | `test_adds_new_work` parametrized over `want` and `research` (the copy's status)               |
| volume-drafts: Another volume of a known work                           | existing `test_adds_known_work`                                                                |
| volume-drafts: Already tracked                                          | existing (310, `apply_add already tracked`)                                                    |
| volume-drafts: Nothing found                                            | existing `test_adds_not_found`                                                                 |
| volume-drafts: A not-found add is retried after a week                  | existing `test_adds_not_found_retried_after_a_week` (now through `next_retry_at`)              |
| volume-drafts: A not-found add waits for its next retry                 | the same test + 310: `next_retry_at` is the kept row's `modified_at` + 7 days                  |
| volume-drafts: Other kept adds are not retried                          | `test_adds_not_found_retried_after_a_week` + an `ambiguous` add kept 8 days ago, not due       |
| volume-drafts: Ambiguous match                                          | existing `test_adds_ambiguous`                                                                 |
| volume-drafts: Several matching 出版社 are named                        | new `test_adds_publishers_named`: two 出版社 rows match; kept, `publishers` names both         |
| volume-drafts: Duplicate records of one book are merged                 | existing `test_adds_duplicate_records_merged`                                                  |
| volume-drafts: Existing 著作 without a volume number                    | existing `test_adds_known_work_no_volume_kept`                                                 |
| volume-drafts: Existing 巻 without an ISBN                              | existing `test_adds_volume_without_isbn_kept`                                                  |
| volume-drafts: Title-only add                                           | existing `test_adds_title_only_no_request`                                                     |
| volume-drafts: A kept ambiguous add is retried                          | 310: `retry_add` → queued; `test_adds_publishers_named` continues: due again                   |
| volume-drafts: A 出版社 is chosen                                       | `test_adds_publishers_named` continues: choose the first, same stub → added, that 出版社       |
| volume-drafts: A 出版社 the add does not name is refused                | 310: `choose_add_publisher` with another 出版社 → 22023, still kept                            |
| volume-drafts: A withdrawn add is not looked up                         | new `test_adds_withdrawn_not_due`: kept `not_found` 8 days ago, withdrawn; no request          |
| volume-drafts: An added add cannot be withdrawn                         | 310: `withdraw_add` on an added add → 55000                                                    |
| volume-drafts: Withdrawing twice                                        | 310: two calls; one withdrawn row, the second returns `withdrawn`                              |
| volume-drafts: The worker cannot withdraw                               | 310: as `discovery_worker` → 42501 (beside the existing grant tests, `:566-580`)               |
| shopping-pwa: Default is want                                           | existing `test_add_online_sent` + server `copy_status = 'want'`                                |
| shopping-pwa: Added for research                                        | new `test_add_status_chosen`: pick 調査中, add from a scan; server `research`, listed          |
| shopping-pwa: Chosen offline                                            | existing `test_add_offline_sent_online`, choosing 購入保留中 first; server `queued`            |
| shopping-pwa: A kept add's status set to research                       | `test_add_outcome_shown`, extended: tap 調査中; server `research`, still kept                  |
| shopping-pwa: Kept adds counted and listed first                        | new `test_kept_adds_counted`: four server adds as in the scenario; count 2, order              |
| shopping-pwa: Next retry shown                                          | `test_kept_adds_counted`: the `not_found` add kept 2 days ago shows the date 5 days on         |
| shopping-pwa: Retry from the app                                        | `test_add_outcome_shown`, extended: kept `ambiguous`, 再照会; server queued; one fewer counted |
| shopping-pwa: 出版社 chosen from the app                                | `test_kept_adds_counted` continues: tap a 出版社; server queued with that choice               |
| shopping-pwa: Withdrawn offline                                         | new `test_withdraw_offline`: offline, 取り下げる; online; server withdrawn; not counted        |

`test_add_outcome_shown`'s assertion that a kept add has no button
(`test_shop_stack.py:2333`) is replaced. The plan gives each row its test name
and the fixture world it shares; the new stack tests share one world of four
adds where they can.

## Design calls

Made while writing this design; the owner has seen none of them. Each has a
recommendation.

1. **The status words in the add form.** #280 named them 欲しい / 後で /
   調べる. Since #299 the app labels the statuses 買いたい / 購入保留中 /
   調査中 everywhere else (card chips, filters, the triage page's button).
   - (a) The app's words: 買いたい / 購入保留中 / 調査中. **Recommended:** one
     word per status across the app; the copy the add makes will show that word
     on its card.
   - (b) #280's words in the add form only: shorter, but the same status reads
     two ways.
   - The new labels (要確認の追加, 次回照会, まもなく照会, 再照会, 出版社を選ぶ,
     取り下げる, 取り下げ済み) are proposals too; change any.

2. **How a kept add's actions are laid out.** Each kept add
   in 追加した資料 shows its reason, then its actions as buttons in the
   row: 再照会 and 取り下げる, plus one button
   per 出版社 under 「出版社を選ぶ」 when several matched. The
   count 「要確認の追加 N」 sits in the strip above every view, and tapping it
   jumps to the list.
   - (a) Buttons in each row, count in the strip. **Recommended:** one tap per
     action, nothing hidden, and the count is seen from the list and the 会計
     board alike.
   - (b) A separate 要確認 view in the bottom bar: more room, but a fourth view
     for what is usually zero to two adds.

3. **Withdrawing a bought add.** An add made at checkout is a book you have paid
   for; its receipt line waits for the add to become a copy. If you withdraw it,
   the line never gets its copy and stays "unresolved" for good.
   - (a) A bought add can't be withdrawn; the app
     shows 再照会 (and 出版社を選ぶ) only. **Recommended:** the purchase record
     stays whole; a bought add that can't be catalogued is exactly the case #309
     is collecting. The spec gains "A bought add SHALL NOT be withdrawn" and a
     scenario "A bought add cannot be withdrawn" (write rejected, still kept).
   - (b) Allow it; the line stays uncatalogued and `purchase_line_unresolved`
     shows it as withdrawn.

4. **The app's functions become the only way to change an add once it's made.**
   Today your signed-in session can also update or delete add rows directly
   through the API (nothing in the app does). This design removes that, so the
   rules (no status change once added, no withdrawing an added add) hold
   whatever sends the write. Studio is unaffected.
   - (a) Remove direct update and delete for the signed-in session.
     **Recommended:** the rules live in one place.
   - (b) Keep them; the rules hold only for writes through the functions.

5. **When a `not_found` add's retry is overdue** (the tick is waiting for its
   turn at NDL, or NDL is pausing everyone), its date would be in the past.
   - (a) Show 「まもなく照会」 instead of a past date. **Recommended:** it says
     what will happen without implying something broke.
   - (b) Show the past date as it is.

## Owner's answers to the design calls (2026-12-19)

1. The app's words 買いたい / 購入保留中 / 調査中, and the proposed new labels:
   all accepted.
2. Action buttons in each kept add's row, the count in the strip: accepted.
3. A bought add can't be withdrawn: accepted. The volume-drafts delta gains the
   sentence and the scenario "A bought add cannot be withdrawn"; the
   shopping-pwa delta offers withdrawal only for an add that was not bought.
4. The app's functions become the only way to change an add: accepted.
5. 「まもなく照会」 for an overdue retry: accepted ("it's like what the voice on
   the train says").
