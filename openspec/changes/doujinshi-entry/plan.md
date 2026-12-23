# doujinshi-entry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** At Comiket 109 the owner enters a 同人誌 on the phone, offline, with
its サークル (held or new), event, 成人指定, date and copy, marks a held wanted
or `pending` one bought without a 購入, and (part two) attaches a cover photo
that is uploaded once the entry is recorded.

**Architecture:**

- **One database call per entry:** `record_doujinshi(op_id, entry jsonb)`,
  idempotent by op id, writes the 同人誌, new circles (by client key), the
  iteration, the access point, one copy and its `doujinshi_entry` origin.
- **The app** builds the call from the snapshot alone, queues it like every
  write, and shows local rows (negative ids) until the next snapshot replaces
  them. 「購入済みにする」 is a queued compare-and-set PATCH (kind `bought`).
- **Part two:** the photo is reduced on the device, kept in IndexedDB v2's
  `photos` store, and sent by a queued `doujinshi_cover` write after its entry:
  a Storage upload, then `attach_doujinshi_cover`.

**Tech Stack:** PostgreSQL 17 and pgTAP; browser ES modules with pure rules
tested in bun through pytest; Playwright WebKit for the stack suite; psycopg 3
for the two-session race test.

**Spec:** `openspec/changes/doujinshi-entry/` (proposal.md, design.md D1–D26,
and the deltas under `specs/`: catalog/doujinshi, catalog/provenance,
client/shopping-pwa, platform/api-access). The design's names and numbers are
binding; where this plan renumbers a file, the reason is given below.

## Global Constraints

**The cut line (owner, Gate 1 answer 7; design D1) is binding:**

- **Part one** (Tasks 1–7): the entry, its copy, 「購入済みにする」, `pending`
  in the market. It merges and deploys alone. No IndexedDB version change, no
  Storage write, no camera, no photo field in the form.
- **Part two** (Tasks 8–11): the cover function, IndexedDB v2, the photo, the
  blur, the upload. It starts from `main` after part one has merged.

**Version control and migrations:**

- jj only. Commits are `jj commit -m "$(cat <file>)"`, the message written to a
  file in the session's scratchpad (`rm -f` it first), ending with the session's
  attribution lines. Never `git commit`, `checkout`, `stash`, `rebase` or
  `worktree`.
- Part one implements on the bookmark `doujinshi-entry`, in
  `jj workspace add ../manga-db-workspaces/impl-doujinshi-entry -r doujinshi-entry`;
  part two on a new bookmark `doujinshi-entry-photo`, in
  `jj workspace add ../manga-db-workspaces/impl-doujinshi-photo -r main`.
- **New migrations only** (none deployed is edited), each one transaction:
  - `supabase/migrations/20261224000300_doujinshi_entry_origin.sql`: the enum
    value alone (it can't be used in the transaction that adds it, as
    `20261222000200_shop_issue_origin.sql`);
  - `supabase/migrations/20261224000400_doujinshi_entry.sql`: part one's tables,
    `check_origin`, `item_provenance` and `record_doujinshi`;
  - `supabase/migrations/20261224000500_doujinshi_cover.sql`: part two's
    `attach_doujinshi_cover`.
  - The names sort after main's latest, cover-attach's
    `20261224000200_cover_attach.sql` (renamed when the branch was rebased onto
    it), and `deploy:migrate` applies each unrecorded file in name order.
- `manga.sql` comes only from `mise run db:dump`.
- **pgTAP files are `440_doujinshi_entry.test.sql` and
  `441_doujinshi_cover.test.sql`,** not design D25's 420/421: cover-attach holds
  420 and doujinshi-loads 430.
- **Grants** follow `candidate_decision`:
  `REVOKE ALL … FROM anon, authenticated, service_role, discovery_worker`, then
  `GRANT SELECT, INSERT … TO authenticated` on the two new tables; functions
  `REVOKE EXECUTE … FROM PUBLIC, anon, service_role, discovery_worker` and
  `GRANT EXECUTE … TO authenticated`. Functions are SECURITY INVOKER with
  `SET search_path = public, pg_temp`.
- Every new table, function and changed comment cites the design,
  `(doujinshi-entry Dn)`, in its `COMMENT ON`.
- New tables have a natural key and an `FD:` line (000_harness checks both), the
  audit columns and the `update_modified_at` trigger.

**Requests and secrets:** no NDL, Amazon or euterpe request from any task, test
or check (the NDL hook asks the owner; say so in any agent brief). No secret on
a command line: DSNs come from environment variables. `.env` is never read.

**Fixed values:**

| What                         | Value                                                                                                   |
| ---------------------------- | ------------------------------------------------------------------------------------------------------- |
| Copy statuses an entry takes | `pending`, `want`, `purchased`, `shelved`                                                               |
| Purchase time on a date      | noon Asia/Tokyo: `YYYY-MM-DDT12:00:00+09:00`                                                            |
| Refusal                      | SQLSTATE 22023, DETAIL the key path (`title`, `成人指定`, `status`, `purchase_date`, `circles[N].…`, …) |
| Unknown entry key            | 22023, DETAIL the key                                                                                   |
| Local ids                    | negative integers from `prefs.localIds`                                                                 |
| Market's 同人誌 statuses     | `want`, `in cart`, then `pending` (after the wanted ones in each サークル)                              |
| Adult 成人指定 (blur)        | `jpro_code` `03` or `04`                                                                                |
| Photo (part two)             | long edge 1600 px, `image/jpeg` quality 0.85 (PNG kept if WebKit gives PNG)                             |
| Cover object path            | `<同人誌_id>/<sha256 hex of the stored bytes>.<jpg\|png\|webp>`                                         |
| IndexedDB (part two)         | database `shop` version 2, store `photos` (out-of-line keys, `{type, bytes}`)                           |
| Stack widths                 | 320 and 390 px, in Japanese and English                                                                 |
| Stack test data              | titles start 買物試験; new circles start 試験 (`_clear_world` deletes both)                             |

**Copy, verbatim** (Japanese / English; D24): 「同人誌を登録」 / "Add
doujinshi"; 「新しいサークル…」 / "New circle…"; 「購入済みにする」 / "Mark
bought"; 「既刊」 / "Back issue"; 「別の同人誌として登録」 / "Add as another";
「所蔵あり」 / "Owned"; 「写真を表示」 / "Show photo"; 「送信」 and
「キャンセル」 and 「送信待ち」 reuse the existing keys `settleSend`, `cancel`
and `pending`.

**Files other changes are editing now.** till-safety and triage-robustness merge
first and edit `app/shop/app.js`, `cart.js`, `triage.js`, `sw.js` (and add
`press.js`) and `tests/deploy/test_shop_stack.py`. This plan never touches
`cart.js`, `triage.js` or `press.js`. Its edits to the shared files are named in
each task's **Files** and kept to additions at named places: `app.js`
(`VIEW_TITLES`, `showPanel`'s callers, `attentionText`, the list's and search's
click handlers), `sw.js` (`PRECACHE` lines, then `mise run shop:version`), and
`test_shop_stack.py` (`_clear_world`, `RESET_DEVICE`, `VIEW_NAMES`,
`_doujinshi`). After a rebase, re-run `mise run shop:version` rather than
resolving `VERSION` by hand.

## Review Focus

1. **A waiting entry under a held circle, searched while online.** Circle
   browsing draws a circle from `circle_or_title_lookup`'s answer once it comes,
   and that answer can't hold a local row (negative id). The owner expects the
   book just entered to stay listed until it is sent. Pinned in Task 5,
   `test_local_entry_survives_circle_lookup`.
2. **「送信」 tapped twice** (a slow phone at the event) must queue one entry,
   not two (which the server would record as `… (2)`). Pinned in Task 4, in
   `test_entry_offline_at_the_event` (a double click, then one outbox entry).
3. **The form after a reload mid-entry** (iOS reloads a PWA under memory
   pressure, design D13): the fields typed come back. Pinned in Task 4, in
   `test_entry_checks_on_device` (reload, then the draft is there; since the
   final review's I1, launch opens on 新刊 and 「同人誌を登録」 restores it).
4. **"Today" just after midnight in Japan:** the date must be the device's local
   date, not UTC's (`toISOString` would give the day before). Pinned in Task 4:
   the offline test runs at 2026-12-30 00:30 in Asia/Tokyo and expects
   2026-12-30; and in Task 3's bun `todayOf` case.
5. **A title typed with stray width or white space** (「　冬の本　」, 「冬の本」
   in full-width digits or Latin): the server trims it (ASCII and U+3000) and
   the duplicate check matches it after NFKC and case folding. Pinned in Task 2
   (pgTAP `title is trimmed`) and Task 3 (bun `findDuplicate` cases).

---

## File map

| File                                                                                     | Part | What it is                                                                                                            |
| ---------------------------------------------------------------------------------------- | ---- | --------------------------------------------------------------------------------------------------------------------- |
| `supabase/migrations/20261224000300_doujinshi_entry_origin.sql`                          | 1    | `origin_source` gains `doujinshi_entry`, and its comment                                                              |
| `supabase/migrations/20261224000400_doujinshi_entry.sql`                                 | 1    | `doujinshi_entry`, `doujinshi_entry_circle`, `check_origin`, `item_provenance`, `record_doujinshi`                    |
| `supabase/tests/440_doujinshi_entry.test.sql`                                            | 1    | pgTAP for the above                                                                                                   |
| `tests/tooling/test_concurrency.py`                                                      | 1    | one two-session race on `record_doujinshi`                                                                            |
| `app/shop/entry.js`                                                                      | 1, 2 | pure rules: dates, statuses, readings, duplicates, payload, local rows, refusal fields; part two: adult, upload reply |
| `app/shop/entry-form.js`                                                                 | 1, 2 | the view `#view-doujinshi`; part two adds the photo                                                                   |
| `app/shop/cache.js`                                                                      | 1    | snapshot sources `成人指定`, `即売会`, `即売会_回次` (with `即売会_回次_開催`)                                        |
| `app/shop/sync.js`                                                                       | 1, 2 | kinds `doujinshi` and `bought`; part two `doujinshi_cover` and `enqueueAll`                                           |
| `app/shop/lists.js`, `app/shop/search.js`                                                | 1    | `pending` at the market, local-row cards, 「購入済みにする」, 「同人誌を登録」 per circle                             |
| `app/shop/app.js`, `index.html`, `shop.css`, `i18n.js`, `sw.js`                          | 1, 2 | the view's wiring, markup, styles, labels, precache                                                                   |
| `app/shop/idb.js`, `app/shop/photo.js`                                                   | 2    | version 2 with `photos`; capture, reduction, hashing                                                                  |
| `supabase/migrations/20261224000500_doujinshi_cover.sql`, `supabase/tests/441_…test.sql` | 2    | `attach_doujinshi_cover` and its pgTAP                                                                                |
| `tests/app/test_shop_entry.py`                                                           | 1, 2 | bun tests of `entry.js`                                                                                               |
| `tests/deploy/test_shop_doujinshi_entry.py`                                              | 1, 2 | WebKit stack tests of the form, 「購入済みにする」 and (part two) the photo                                           |
| `tests/deploy/test_shop_stack.py`                                                        | 1, 2 | `_clear_world`, `RESET_DEVICE`, `VIEW_NAMES`, `_doujinshi` (a `pending` book)                                         |
| `tests/deploy/fixtures/storage_duplicate.json`                                           | 2    | Storage's "already exists" reply, captured from the stack                                                             |
| `docs/domain/glossary.md`                                                                | 1    | the 登録 row; 既刊's identifier column                                                                                |
| `deploy/README.md`                                                                       | 1, 2 | step 30, part one; then its part-two steps                                                                            |

---

## Part one: the entry, its copy, and 「購入済みにする」

### Task 1: The origin and the operation tables

**Files:**

- Create: `supabase/migrations/20261224000300_doujinshi_entry_origin.sql`,
  `supabase/migrations/20261224000400_doujinshi_entry.sql`,
  `supabase/tests/440_doujinshi_entry.test.sql`
- Modify: `manga.sql` (regenerated)

**Produces:**

- `origin_source` value `doujinshi_entry`; the type's comment re-written with
  it, citing `(doujinshi-entry D9)` (D9).
- **`doujinshi_entry`** (D4): `op_id uuid PRIMARY KEY`,
  `同人誌_id integer NOT NULL UNIQUE REFERENCES 同人誌 ON DELETE RESTRICT DEFERRABLE INITIALLY IMMEDIATE`,
  `個別資料_id integer NOT NULL UNIQUE REFERENCES 個別資料 ON DELETE RESTRICT DEFERRABLE INITIALLY IMMEDIATE`,
  audit columns. `FD: op_id -> 同人誌_id, 個別資料_id`.
- **`doujinshi_entry_circle`** (D5): `client_key uuid PRIMARY KEY`,
  `サークル_id integer NOT NULL UNIQUE REFERENCES サークル ON DELETE RESTRICT`,
  audit columns. `FD: client_key -> サークル_id`.
- **`check_origin()`** re-created whole from `20261222000300_shop_magazines.sql`
  (the latest), plus:
  - `'doujinshi_entry'` in the item tables list `v_is_item`;
  - for an item with source `doujinshi_entry`: 23514 unless the copy has a
    `同人誌_id` and a `doujinshi_entry` row names it;
  - a copy with a `doujinshi_entry` row under another source: 23514, as the
    other side rows.
  - Trigger
    `origin_check AFTER INSERT OR DELETE OR UPDATE ON doujinshi_entry DEFERRABLE INITIALLY DEFERRED`.
- **`item_provenance`** re-created with `item_doujinshi_entry_op uuid` added
  last (the op id, through `doujinshi_entry` when the source is
  `doujinshi_entry`), and its comment naming it.

- [ ] **Step 1: Write the first part of `440_doujinshi_entry.test.sql`** (one
      transaction, `plan(n)` updated in Task 2), as postgres with direct
      inserts:
  - `doujinshi_entry has its natural key and FD` (`has_pk`, and the comment
    `~ 'FD: op_id'`); the same for `doujinshi_entry_circle`;
  - `An entered copy records its origin`: insert a 同人誌, its circle link, a
    copy, a `doujinshi_entry` row and `item_origin (…, 'doujinshi_entry', …)`;
    `SET CONSTRAINTS ALL IMMEDIATE` passes; `item_provenance` returns the op id
    in `item_doujinshi_entry_op` and `item_source = 'doujinshi_entry'`;
  - `An entry origin without its entry is refused`: a 同人誌 copy with origin
    `doujinshi_entry` and no op row;
    `throws_ok('SET CONSTRAINTS ALL IMMEDIATE', '23514')` inside a savepoint;
  - `a book copy cannot have the entry origin` (a 体現形 copy, 23514);
  - `authenticated may not update or delete doujinshi_entry`
    (`has_table_privilege` false for UPDATE and DELETE, for both tables);
  - `anon and discovery_worker have nothing on the entry tables`.
- [ ] **Step 2: Run `mise run db:test`.** Expected: 440 fails (no tables).
- [ ] **Step 3: Write both migration files** as above; run `mise run db:dump`
      and `mise run check:sql`.
- [ ] **Step 4: Run `mise run db:test` and `mise run db:test -- --reverse`.**
      Expected: all pass, 000_harness included, and the snapshot is current.
- [ ] **Step 5: Commit**
      `doujinshi-entry: the doujinshi_entry origin and the entry's tables (D4, D5, D9)`.

### Task 2: `record_doujinshi`

**Files:**

- Modify: `supabase/migrations/20261224000400_doujinshi_entry.sql`,
  `supabase/tests/440_doujinshi_entry.test.sql`, `manga.sql`,
  `tests/tooling/test_concurrency.py`

**Consumes:** Task 1's tables and origin.

**Produces:** `record_doujinshi(op_id uuid, entry jsonb) RETURNS jsonb`
returning `{"同人誌_id": int, "個別資料_id": int, "replayed": bool}` (D2). Keys
and values as D3; steps as D4 (op row first, with `nextval` ids and the FKs
deferred); circles as D5, except that a recorded key whose circle's `優先名称`
is not the name sent is refused (the spec's "a client key recorded for another
name"; design D5 is corrected to match); access points as D6 (lowest free `(n)`,
reading each candidate before inserting it); the event as D7
(`ON CONFLICT ON CONSTRAINT 即売会_回次_natural_key DO NOTHING` then select);
purchase date at noon Asia/Tokyo (D8); the copy's origin `doujinshi_entry` with
`originated_at = now()` (D9); validation and the reading as D10, every refusal
before any write.

- [ ] **Step 1: Add to `440`,** calling the function as `authenticated` with
      `request.jwt.claims` at `aal2` (as `400_candidate_decisions` does), one
      named assertion per scenario, with the spec's values (ぱんだ亭, ねこ工房,
      冬の本, コミックマーケット 109, 2026-12-30):
  - `An entry with an existing circle and a new iteration`: the iteration
    exists; access point `ぱんだ亭. 冬の本 (コミックマーケット 109)`;
    publication date 2026-12-30; one `purchased` copy with
    `purchase_date = '2026-12-30 12:00+09'`; no `purchase_item` for it; the
    returned ids are the rows';
  - `An announced book is pending`; `A purchased entry needs a purchase date`
    (`throws_ok … '22023'`, and `DETAIL` `purchase_date`, read with a
    `GET STACKED DIAGNOSTICS` helper `refusal_detail(sql text) RETURNS text`
    declared in the test); `A purchase date for want is refused`;
    `A 既刊 bought at the event`; `A status outside the four is refused`
    (`in cart`); `An unheld 即売会 is refused` (and no 即売会 or iteration
    written); `回次 0 is refused` (`event.回次`);
  - `A new circle is created with the entry` (reading, romanized name, access
    point 「ねこ工房」, no `サークル_メンバー` row);
    `A new circle whose name is taken gets a qualifier` (`ねこ工房 (2)`);
    `A new circle named again by its key` (one サークル, both 同人誌 link it);
    `a client key under another name is refused` (the key's circle's `優先名称`
    differs from the name sent: 22023, `circles[0].new.key`);
  - `A 合同誌 keeps the circles' order`; `No circle links the unknown stand-in`
    (`[サークル不明]. …`); `The same base twice gets a qualifier` (`… (2)`);
  - `A missing 成人指定 is refused` (no 同人誌, サークル, iteration or copy
    written: count before and after);
    `A 成人指定 outside the vocabulary is refused`;
  - `A reading with no katakana is refused` (`neko`, DETAIL
    `circles[0].優先名称の読み`); `a hiragana reading is refused by the server`
    (the server applies NFKC, not kana conversion);
    `a half-width katakana reading is accepted as full-width` (ﾈｺ → ネコ);
  - `A stand-in with a real circle is refused`;
    `the same circle twice is refused`; `an unknown key is refused` (`titel`,
    DETAIL `titel`);
  - `title is trimmed` (「　冬の本　」 stores 「冬の本」) and
    `a blank title is refused`;
  - `An entered 同人誌 is not unchecked` (no `同人誌_成人指定_未確認` row);
  - `Replayed after a lost response`: the same op id twice, with a new circle;
    one 同人誌, one copy, one new サークル; equal ids; the second
    `replayed = true`;
  - `The owner enters a 同人誌` (aal2 succeeds, and `circle_or_title_lookup`
    finds it); `Other roles cannot enter a 同人誌` (`anon`, `discovery_worker`:
    42501; an `aal1` claims setting: refused by `require_second_factor`, as
    `140_api_access` checks it; no 同人誌 written).
- [ ] **Step 2: Add `test_record_doujinshi_races` to
      `tests/tooling/test_concurrency.py`,** with the file's `container` fixture
      and `_race` helper, in one test (one container): two sessions as
      `authenticated` call the same op id concurrently; then two calls with
      different op ids and the same title, circle and event. In each, one
      commits and the other fails with 40001 (never 23505); retried, the first
      pair returns the same ids with `replayed`, and the second pair's retry
      gets `… (2)`.
- [ ] **Step 3: Run `mise run db:test`** and
      `uv run --locked pytest tests/tooling/test_concurrency.py -k record_doujinshi`.
      Expected: fail (no function).
- [ ] **Step 4: Write `record_doujinshi`** with its grants and comment; run
      `mise run db:dump` and `mise run check:sql`.
- [ ] **Step 5: Run both again, and `mise run db:test -- --reverse`.** Expected:
      pass.
- [ ] **Step 6: Commit**
      `doujinshi-entry: record_doujinshi, idempotent by op id (D2–D8, D10, D11)`.

### Task 3: The entry's rules on the device

**Files:**

- Create: `app/shop/entry.js`, `tests/app/test_shop_entry.py`
- Modify: `app/shop/cache.js` (`SNAPSHOT_SOURCES`)

**Produces:**

- **Snapshot sources** (D14), appended after `stand_in_circle`:
  `{ name: "成人指定", select: "name, jpro_code, informal_name", order: "name" }`,
  `{ name: "即売会", select: "id, 優先名称, 優先名称の読み", order: "id" }`,
  `{ name: "即売会_回次", select: "*, 即売会_回次_開催(first_day, last_day)", order: "id" }`.
- **`entry.js`** (pure; imports only `fold` from `search.js`):
  - `todayOf(now: Date) -> "YYYY-MM-DD"`, the device's local date;
  - `iterationOf(iterations, 即売会_id, 回次) -> row | null`;
  - `scheduleDays(iteration) -> string[]`: every day from each
    `即売会_回次_開催` row's `first_day` to `last_day`, unique, sorted;
  - `dateChoice(days: string[], today: string) -> {mode: "days" | "any", days, chosen}`:
    `days` mode chooses today when listed, else the first day; `any` chooses
    today;
  - `defaultStatus(date, today) -> "purchased" | "want"`;
  - `normalizeReading(text) -> string`: hiragana U+3041–U+3096 to katakana
    (+0x60), then NFKC, then trim;
  - `readingProblem(text) -> null | "katakana" | "script" | "comma" | "trim"`,
    `name_reading`'s four CHECKs in that order of report (generate the regex
    sources with `chr(92)`, per the unicode-escapes rule, and check with
    `grep -c u30A1 app/shop/entry.js`);
  - `findDuplicate({title, firstCircle}, books) -> row | null`, `books` being
    `同人誌_一覧` rows (local ones included), matching `fold(title).trim()` and
    the first `サークル_id` (or the new circle's local id);
  - `entryPayload(form) -> object` with exactly D3's keys: `title`, `成人指定`,
    `status`, `publication_date` (absent when 「既刊」 is on), `purchase_date`
    (only for `purchased`), `circles` (`{"サークル_id"}` or the whole
    `{"new": {key, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形?}}`),
    `event` (`{"即売会", "回次"}` by name, or absent);
  - `localRows(payload, ids: {同人誌_id, 個別資料_id, circles: {key: id}}, {ratings, events}) -> {list, wanted, circles}`:
    a `同人誌_一覧` row (columns as the view, `所蔵` from the status via
    `OWNED_STATUSES`), a `doujinshi_purchase_list` row when the status is
    `pending` or `want` (else null), and a `サークル` row per new circle;
  - `noonTokyo(date) -> string`: `${date}T12:00:00+09:00`;
  - `refusalField(details) -> string | null`: the i18n key of the field a 22023
    DETAIL path names (`title` → `entry.title`, `circles[N].優先名称の読み` →
    `entry.reading`, …), else null.

- [ ] **Step 1: Write `tests/app/test_shop_entry.py`** in `test_shop_adds.py`'s
      style (one bun process, `cache.js` and `search.js` stubbed where needed),
      with:
  - `test_dates`: the three schedule scenarios (2030-08-10 to 12 with today
    2030-08-11, then 2030-08-20; no schedule) give the spec's choices;
    `defaultStatus` gives `want` on 2030-08-20 and `purchased` on today;
    `todayOf(new Date("2026-12-29T15:30:00Z"))` under `TZ=Asia/Tokyo` is
    `2026-12-30` (Review Focus 4);
  - `test_readings`: 「ねここうぼう」 → 「ネココウボウ」; `neko` → `katakana`;
    the cases of `name_reading` in `010_collection_model.test.sql` give the same
    verdicts;
  - `test_duplicates`: 「　冬の本 」 and 「冬の本」 match; another first circle
    doesn't; a new circle matches by its local id (Review Focus 5);
  - `test_payload`: a 新刊 bought today (both dates), a 既刊 (no publication
    date, no event), `pending` (no purchase date), no circle (`circles: []`),
    and a new circle repeated whole with its key; no other key ever appears;
  - `test_local_rows`: `purchased` gives `所蔵: true` and no wanted row; `want`
    gives both; ids are the negative ones given.
- [ ] **Step 2: Run** `uv run --locked pytest tests/app/test_shop_entry.py -q`.
      Expected: fail (no module).
- [ ] **Step 3: Implement** `entry.js` and the sources.
- [ ] **Step 4: Run** it, `tests/app` whole, and `mise run check`. Expected:
      pass.
- [ ] **Step 5: Commit**
      `doujinshi-entry: the entry's rules and the event sources on the device (D3, D8, D10, D14–D16)`.

### Task 4: The form and the queued entry

**Files:**

- Create: `app/shop/entry-form.js`, `tests/deploy/test_shop_doujinshi_entry.py`
- Modify: `app/shop/sync.js`, `app/shop/app.js` (`VIEW_TITLES`, the market's and
  attention list's handlers, `attentionText`), `app/shop/index.html` (the
  section `#view-doujinshi`, the market's 「同人誌を登録」),
  `app/shop/shop.css`, `app/shop/i18n.js`, `app/shop/sw.js` (`PRECACHE`, then
  `mise run shop:version`), `tests/deploy/test_shop_stack.py` (`_clear_world`,
  `RESET_DEVICE`, `VIEW_NAMES`)

**Consumes:** `record_doujinshi` (Task 2); `entry.js` and the sources (Task 3);
`enqueue`, `changeSource`, `syncNow` (sync.js).

**Produces:**

- **sync.js:**
  - kind `doujinshi`: payload is the entry object; `meta` is
    `{label: title, ids: {同人誌_id, 個別資料_id, circles}, rows: localRows(…)}`;
    `REPLAY.doujinshi` calls
    `db.rpc("record_doujinshi", {op_id, entry: payload})` through `withRetry`;
    `classifyError` also returns `replayed` for 23505 on `doujinshi_entry_pkey`;
  - `applyEntry(t, payload, entry)`: adds `entry.meta.rows` to `同人誌_一覧`,
    `doujinshi_purchase_list` and `サークル` through `changeSource`, each row
    only when its id is absent; used as `enqueue`'s `applyLocal` and as
    `REAPPLY.doujinshi`. No `SETTLED.doujinshi`: a refused entry is dismissed.
- **entry-form.js:** `openEntryForm({circleId = null, from: "list" | "search"})`
  shows `#view-doujinshi` with D13's fields and order (no photo field); fills
  the event from `prefs.lastEvent`, the date and status by Task 3's rules; keeps
  a draft in `prefs.entryDraft` on every input; on 「送信」 checks the title,
  the 成人指定 and each new reading, shows the duplicate (D16) when there is
  one, else takes local ids from `prefs.localIds`, enqueues, writes
  `prefs.lastEvent`, clears the draft, calls `syncNow()` and returns to `from`.
  「送信」 is disabled from its first tap until the enqueue ends.
- **app.js:** `VIEW_TITLES.doujinshi = "addDoujinshi"`; `attentionText` names a
  `doujinshi` item by `meta.label` and its field by `refusalField`.
- **Labels** (both languages): `addDoujinshi`, `newCircle`, `backIssue`,
  `addAsAnother`, `ownedAlready`, and the field and check messages
  (`entry.title`, `entry.reading`, `entry.ratingNeeded`, `entry.readingKana`,
  …).

- [ ] **Step 1: Extend `test_shop_stack.py`:**
  - `_clear_world`: delete `doujinshi_entry` rows of the test 同人誌 (before
    their copies), `doujinshi_entry_circle` rows and the circles whose
    `優先名称 LIKE '試験%'` (the `circles` subquery widens to them), and
    `即売会_回次_開催` rows of iterations noted 買物試験 (before the
    iterations);
  - `RESET_DEVICE`: also deletes `lastEvent`, `entryDraft` and `localIds`;
  - `VIEW_NAMES` gains `"doujinshi": "同人誌を登録"` / `"Add doujinshi"`, and
    `test_header_names_the_view` reaches it from the market preset's button (as
    it reaches スキャン from the scan button).
- [ ] **Step 2: Write `test_shop_doujinshi_entry.py`,** importing the fixtures
      and helpers it needs from `tests.deploy.test_shop_stack` (`world`,
      `doujinshi`, `shop_aal2_context`, `shop_signed_in`, `_preset`,
      `_device_queues`, `_sync_idle`, `_circle`, `_circle_book`, `TITLE`,
      `MARKET`), and a fixture `entry_events` adding iterations
      コミックマーケット 110 (no schedule) and 120 (schedule 2030-08-10 to
      2030-08-12), noted 買物試験. Tests:
  - `test_entry_offline_at_the_event`: context `timezone_id="Asia/Tokyo"`,
    `page.clock.set_fixed_time` 2026-12-30 00:30 JST; offline; enter
    「買物試験冬の本」 under the cached 試験サークル at コミックマーケット 109,
    All ages, date and status untouched (the form shows 2026-12-30 and
    `purchased`), 「送信」 double-clicked (one outbox entry: Review Focus 2);
    circle browsing lists it as owned; then a second entry under
    「新しいサークル…」 試験ねこ工房 / しけんねここうぼう (shown as
    シケンネココウボウ), `want`; then a third choosing the 試験ねこ工房 the
    search now offers; reopening the form shows コミックマーケット and 109;
    online and 同期; then by SQL: three 同人誌, one 試験ねこ工房, both its books
    link it, the first copy `purchased` on 2026-12-30 JST with no
    `purchase_item`, and `_device_queues` empty. (Scenarios: Entered offline at
    the event; A new circle offline; Two entries share a new circle; A hiragana
    reading is converted; The event is remembered.)
  - `test_entry_dates_and_pending`: online, clock 2030-08-11; choosing
    コミックマーケット 120 offers the three days with 08-11 chosen; at
    2030-08-20 (`set_fixed_time` again) 08-10 is chosen and the status reads
    `want`; コミックマーケット 110 gives a date input reading today; an entry
    for 110 with a future date shows `want`, then `pending` is chosen and sent:
    the copy is `pending` with no purchase date. Then 「既刊」 on: the event
    clears; sent `purchased` with today, the 同人誌 has no publication date.
    (Scenarios: The event's days are offered; Today outside the schedule; No
    schedule, today by default; An announced book entered before the event; A
    既刊's date is its purchase date.)
  - `test_entry_checks_on_device`: reading `neko` says the reading needs
    katakana; no 成人指定 says it is needed; neither queues anything. Then the
    page reloads and the typed title and circle are back (Review Focus 3).
    (Scenarios: A reading the rules refuse; No rating, no request.)
  - `test_entry_refused_kept_for_attention`: route
    `**/rest/v1/rpc/record_doujinshi` to a 400 with PostgREST's error body
    (`{"code":"22023","details":"circles[0].優先名称の読み","hint":null,"message":"…"}`,
    the shape `test_error_classes` already uses); the entry leaves the queue,
    the attention list names its title and the reading field. (Scenario: A
    refused entry is kept for attention; part two adds the photo assertion.)
  - `test_entry_form_fits`: at 320 and 390 px, Japanese and English, with a new
    circle open: no element's right edge past the viewport, and 「送信」
    reachable by scrolling.
- [ ] **Step 3: Run**
      `uv run --locked pytest -m stack tests/deploy/test_shop_doujinshi_entry.py -q`
      and `-k test_header_names_the_view` in `test_shop_stack.py`. Expected:
      fail.
- [ ] **Step 4: Implement** sync.js's kind, the form, its markup, styles and
      labels, app.js's wiring, the precache line and `mise run shop:version`.
- [ ] **Step 5: Run** both again, `tests/app`, and `mise run check`. Expected:
      pass.
- [ ] **Step 6: Commit**
      `doujinshi-entry: the entry form, offline, through the write queue (D5, D13–D16, D24)`.

### Task 5: 「購入済みにする」, `pending` at the market, and waiting cards

**Files:**

- Modify: `app/shop/sync.js`, `app/shop/lists.js`, `app/shop/search.js`,
  `app/shop/entry-form.js` (the duplicate notice's button), `app/shop/app.js`
  (the list's and search's click handlers), `app/shop/index.html` (the
  `doujinshi-card` template and a `dialog#bought-sheet`), `app/shop/shop.css`,
  `app/shop/i18n.js` (`markBought`), `app/shop/sw.js` (version),
  `tests/deploy/test_shop_doujinshi_entry.py`, `tests/deploy/test_shop_stack.py`
  (`_doujinshi`, `test_market_lists_doujinshi_by_circle`)

**Consumes:** `noonTokyo`, `dateChoice` (Task 3); the form's date rule and
`openEntryForm` (Task 4); `replayStatus`, `setLocalStatus`, `COPY_SOURCES`.

**Produces:**

- **sync.js:** kind `bought`, payload
  `{id, from, to: "purchased", purchase_date, label}`. `replayStatus` sends
  `purchase_date` with the status when the payload has one (the same
  compare-and-set, re-read and attention as `status`). `REPLAY.bought`,
  `REAPPLY.bought` and `SETTLED.bought` reuse `status`'s, with `SETTLED.bought`
  also looking in `同人誌_一覧`'s `item_statuses` (a `purchased` copy leaves
  `doujinshi_purchase_list`).
- **`markBought(row, date)`** in entry-form.js: enqueues `bought` with
  `noonTokyo(date)`, applying `setLocalStatus(t, id, "purchased")`; the sheet
  `#bought-sheet` holds the date (prefilled by the form's rule from
  `prefs.lastEvent`) and the button.
- **lists.js:** `DOUJINSHI_STATUSES = ["want", "in cart", "pending"]`;
  `compareDoujinshi` ranks `pending` after the others within a circle (a key
  between the circle id and the title); `renderDoujinshiCard` adds
  `button.bought` 「購入済みにする」 for `want` and `pending`, and for a local
  row (`個別資料_id < 0`) shows 「送信待ち」 and no buttons.
- **search.js:** `renderCircles` merges the device's local `同人誌_一覧` rows
  (negative ids) into the `fresh` answer for their circles; each wanted or
  `pending` book gets `button.bought` unless local; each circle gets
  `button.add-doujinshi` with `data-circle-id`, which opens the form with it.

- [ ] **Step 1: Write the stack tests:**
  - in `test_shop_stack.py`, `_doujinshi` gains a third book
    「買物試験同人誌・未定」 with a `pending` copy (key `"pending"`), and
    `test_market_lists_doujinshi_by_circle` asserts it is listed under
    試験サークル after the `want` card, with 「未定」, and not on the want list
    (Scenario: An announced 同人誌 at the market). Check the other tests using
    `doujinshi` still pass with the third book.
  - in `test_shop_doujinshi_entry.py`:
    - `test_mark_bought_offline`: clock 2026-12-30 JST,
      offline, 「購入済みにする」
      on the `want` card, date kept; the card leaves the market at once; online:
      the copy is `purchased` on 2026-12-30 JST, no `purchase_item`. (Scenario:
      A wanted book bought offline.)
    - `test_mark_bought_from_form`: enter 「買物試験同人誌・欲しい」 under
      試験サークル; the form shows the held book with 「購入済みにする」; tap
      it: no `doujinshi` entry is queued, and the copy becomes `purchased` with
      the form's date. (Scenario: Offered from the entry form.)
    - `test_mark_bought_changed_elsewhere`: the copy set `shelved` by SQL after
      the snapshot; the write ends in attention, and the copy stays `shelved`.
      (Scenario: Changed elsewhere.)
    - `test_waiting_entry_not_markable`: offline, enter a `want` book; its
      market card says 「送信待ち」 with no 「購入済みにする」 and no cart
      button. (Scenario: An entry waiting to be sent can't be marked bought.)
    - `test_local_entry_survives_circle_lookup`: route `record_doujinshi` to
      abort, so the entry stays queued while online; search 試験サークル; once
      `circle_or_title_lookup` has answered (wait for its response), the local
      book is still listed. (Review Focus 1.)
- [ ] **Step 2: Run** them. Expected: fail.
- [ ] **Step 3: Implement** the above, and `mise run shop:version`.
- [ ] **Step 4: Run** both stack files' doujinshi tests
      (`-k "doujinshi or circle or market"`), `tests/app`, and `mise run check`.
      Expected: pass.
- [ ] **Step 5: Commit**
      `doujinshi-entry: mark bought, pending at the market, waiting cards (D12, D15, D17)`.

### Task 6: The glossary

**Files:**

- Modify: `docs/domain/glossary.md`

- [ ] **Step 1: Add a 登録 row** (トウロク, "register, enter on a list"), kind
      `usage`, status `unverified`, its definition quoted from a dictionary
      entry opened now (精選版 日本国語大辞典 登録, kotobank, as the 一覧 and
      未確認 rows cite), and the UI label 「同人誌を登録」 in its identifier
      column. **Never write a definition or quote without the page open:** if
      the entry can't be reached, stop and ask the owner.
- [ ] **Step 2: Add 「既刊」 (UI label, the entry form)** to the 既刊 row's
      identifier column; it stays `unverified`, on the Gate 4 list.
- [ ] **Step 3: Run** `mise run format` and `mise run check`, and
      `uv run --locked pytest tests/test_glossary_anki.py -q`. Expected: pass.
- [ ] **Step 4: Commit**
      `doujinshi-entry: 登録 in the glossary; 既刊 as a UI label (D24)`.

### Task 7: Part one's deploy step, checks and PR

**Files:**

- Modify: `deploy/README.md` (a new step 30, "同人誌 entry")

- [ ] **Step 1: Write step 30's part-one steps,** each command one line, no `\`,
      and no `sudo` (OWNER commands on euterpe are for a root shell):
  1. Mac: the tunnel in one terminal (`mise run deploy:tunnel`). In another, a
     dry run, expecting `20261224000300_doujinshi_entry_origin.sql` and
     `20261224000400_doujinshi_entry.sql` listed, nothing applied:
     `env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate -- --dry-run`
  2. Mac: the same without `--dry-run`. Expected: `applied` twice.
  3. Mac: the same `env MIGRATE_DSN=… mise run deploy:sync` (it runs
     `deploy:migrated` and `deploy:stage-apps` first).
  4. **OWNER, on euterpe: none.** No compose file, worker or Storage policy
     changes, so nothing is rebuilt or restarted (say so in the step).
  5. Mac: `mise run deploy:smoke`.
  6. OWNER, on the Mac with the tunnel up: C109's schedule (design D23), read
     only, the one line from D23:
     `env PGPASSWORD="$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)" PGOPTIONS='-c default_transaction_read_only=on' psql "postgresql://postgres@127.0.0.1:15432/postgres" -c "SELECT e.優先名称, r.回次, h.開催地, h.first_day, h.last_day FROM 即売会 e LEFT JOIN 即売会_回次 r ON r.即売会_id = e.id AND r.回次 = 109 LEFT JOIN 即売会_回次_開催 h ON h.即売会_回次_id = r.id WHERE e.優先名称 = 'コミックマーケット'"`,
     with D23's four outcomes and what each means; a missing schedule is added
     in Studio from Comiket's announcement.
  7. OWNER, on the iPhone: open 漫画女神 online so it updates; enter one test
     同人誌 online and one offline (airplane mode), then 同期; mark one wanted
     book bought. To remove the test rows, one line in Studio's SQL editor, in
     one transaction (the origin check runs at commit):
     `BEGIN; DELETE FROM doujinshi_entry WHERE 同人誌_id = <id>; DELETE FROM item_origin WHERE 個別資料_id IN (SELECT id FROM 個別資料 WHERE 同人誌_id = <id>); DELETE FROM 個別資料 WHERE 同人誌_id = <id>; DELETE FROM 同人誌_サークル WHERE 同人誌_id = <id>; DELETE FROM 同人誌_即売会_回次 WHERE 同人誌_id = <id>; DELETE FROM 同人誌 WHERE id = <id>; COMMIT;`
  - Rolling back is `deploy:sync` of the previous shop files; the migration can
    stay (the old app never calls the function).
- [ ] **Step 2: Run every check:** `mise run check`; `mise run db:test` and
      `-- --reverse`; `uv run --locked pytest -q`; `mise run check:stack`;
      `mise exec -- openspec validate doujinshi-entry --strict`.
- [ ] **Step 3: Commit** `doujinshi-entry: deploy step 30, part one`.
- [ ] **Step 4: The part-one PR.** Push `doujinshi-entry`, open the PR with the
      part-one rows of Task 12's scenario map, and write "Part one of #312;
      leaves #312 open for part two" (no closing keyword next to #312). Watch
      both workflows (`gh run list --branch doujinshi-entry --limit 2`, then
      `gh run watch <id> --exit-status`); merge with `gh pr merge --squash` and
      a squash message written to a file once CI passes on current `main`.

> **Merge and deploy point.** Part one is complete here: merged, it is deployed
> by step 30's part-one steps, and the owner can use it at Comiket 109 whether
> or not part two is ready. Part two starts from `main` after this merge.

---

## Part two: the cover photo

### Task 8: `attach_doujinshi_cover`

**Files:**

- Create: `supabase/migrations/20261224000500_doujinshi_cover.sql`,
  `supabase/tests/441_doujinshi_cover.test.sql`
- Modify: `manga.sql`

**Produces:**
`attach_doujinshi_cover(image_path text, image_mime text, 同人誌_id integer DEFAULT NULL, entry_op_id uuid DEFAULT NULL) RETURNS integer`
(the cover row's id), per D21: exactly one target (22023 otherwise); an unknown
op id is P0002; MIME PNG, JPEG or WebP; the path must be
`<同人誌_id>/<64 hex>.<jpg|png|webp>` matching the MIME type (22023); the same
path on the same 同人誌 returns the existing row; the first cover is `is_main`.
Grants as the Global Constraints; `同人誌_書影`'s table comment gains the path
rule (D18).

- [ ] **Step 1: Write `441`,** as `authenticated` at `aal2`, after one
      `record_doujinshi` call:
  - `The first cover is main` (by op id, `image/jpeg`);
    `A second cover is not main`; `Attached twice` (one row, the same id back);
  - `An unknown operation id is refused` (P0002, nothing written);
    `both targets refused`; `a path for another 同人誌 refused`;
    `a gif refused`;
  - `Only the owner attaches covers` (`anon`, `discovery_worker`, `aal1`).
- [ ] **Step 2: Run `mise run db:test`.** Expected: 441 fails.
- [ ] **Step 3: Write the migration;** `mise run db:dump`, `mise run check:sql`.
- [ ] **Step 4: Run `mise run db:test` and `-- --reverse`.** Expected: pass.
- [ ] **Step 5: Commit** `doujinshi-entry: attach_doujinshi_cover (D18, D21)`.

### Task 9: IndexedDB version 2 and the photo on the device

**Files:**

- Create: `app/shop/photo.js`
- Modify: `app/shop/idb.js`, `app/shop/entry.js`, `app/shop/sw.js`,
  `tests/app/test_shop_entry.py`, `tests/deploy/test_shop_doujinshi_entry.py`,
  `tests/deploy/test_shop_stack.py` (`RESET_DEVICE` clears `photos`)

**Produces:**

- **idb.js:** `VERSION = 2`; `onupgradeneeded` reads `event.oldVersion`: `< 1`
  creates the seven stores, `< 2` creates `photos`. The header comment lists
  `photos` (key → `{type, bytes}`).
- **photo.js:**
  `reducePhoto(file: File) -> Promise<{type, bytes: ArrayBuffer, width, height}>`
  (`createImageBitmap`, a canvas with the long edge at most 1600 px,
  `toBlob("image/jpeg", 0.85)`, keeping the blob's own type);
  `sha256Hex(bytes) -> Promise<string>` (`crypto.subtle`);
  `roomFor(bytes) -> Promise<boolean>` (`navigator.storage.estimate()`, as
  `hasRoom`).
- **entry.js:** `coverPath(同人誌_id, sha256, type) -> string` (D18, as
  `scripts/load/storage.py` `object_path`); `isAdult(name, ratings) -> boolean`
  (`jpro_code` `03` or `04`); `uploadedAlready(status, body) -> boolean`, from
  the captured reply.

- [ ] **Step 1: Capture Storage's duplicate reply** from the stack: upload one
      object to `doujinshi_cover_image` twice as the owner with
      `x-upsert: false`, and save the second reply's status and body to
      `tests/deploy/fixtures/storage_duplicate.json` (live-api-shapes rule; cite
      the loader's `_already_exists` beside it as the source reading).
- [ ] **Step 2: bun tests** in `test_shop_entry.py`:
      `coverPath(7, "ab…",     "image/jpeg")` is `7/ab….jpg`; `isAdult` for the
      four ratings; `uploadedAlready` true for the fixture and false for a 500.
- [ ] **Step 3: Stack test `test_idb_upgrade_keeps_queue`:** build a version-1
      `shop` database in the page (the seven stores, one outbox entry and one
      attention item) before the app loads, then load it: the database is
      version 2 with `photos`, and both items are still there (design Risks).
- [ ] **Step 4: Run** them. Expected: fail.
- [ ] **Step 5: Implement;** add `photo.js` to `PRECACHE`;
      `mise run shop:version`.
- [ ] **Step 6: Run** `tests/app`, the new stack test, `test_shop_update.py`,
      and `mise run check`. Expected: pass.
- [ ] **Step 7: Commit**
      `doujinshi-entry: IndexedDB v2 photos, and the photo's reduction (D18, D19)`.

### Task 10: The photo in the form, its blur and its upload

**Files:**

- Modify: `app/shop/entry-form.js`, `app/shop/sync.js`, `app/shop/app.js`
  (`attentionText`, dismissal), `app/shop/index.html`, `app/shop/shop.css`,
  `app/shop/i18n.js` (`showPhoto`), `app/shop/sw.js`,
  `tests/deploy/test_shop_doujinshi_entry.py`

**Consumes:** Tasks 8 and 9.

**Produces:**

- **sync.js:**
  - `enqueueAll(items: {kind, payload, meta?}[], applyLocal, stores = []) -> Promise<string[]>`:
    queues several entries in one transaction over the usual stores plus
    `stores`, in `nextCreatedAt` order; `enqueue` becomes a wrapper of it.
  - kind `doujinshi_cover`, payload
    `{entry_op_id, photo_key, mime, sha256, label}`, queued with its entry by
    `enqueueAll(…, ["photos"])`, the photo put under `photo_key` in the same
    transaction. `REPLAY.doujinshi_cover` per D20: read
    `doujinshi_entry?op_id=eq.<entry_op_id>&select=同人誌_id`; no row and the
    entry in `attention` → `attention` with reason `entryRefused`; no row and
    the entry still queued → `stop`; else upload to `coverPath(…)` with
    `upsert: false` (`uploadedAlready` counts as done), then
    `attach_doujinshi_cover(image_path, image_mime, entry_op_id)`. `settle`
    deletes the photo for this kind; `dismissAttention` of a `doujinshi` item
    also dismisses its cover and deletes the photo.
  - `pendingCount` counts covers with the writes (no other change).
- **entry-form.js:** a file input `accept="image/*"` (no `capture`); the reduced
  photo shown in `.photo` (a button, `aria-pressed`, label
  「写真を表示」), with class `adult` while `isAdult` and not tapped; a tap
  clears it until the 成人指定 or the photo changes (D22); a photo refused when
  `roomFor` is false; the draft keeps the photo's key, not its bytes.

- [ ] **Step 1: Stack tests,** setting the photo with `set_input_files` from the
      existing fixture `COVER` (`tests/deploy/make_cover_fixtures.py`,
      `cover-299x475.jpg`):
  - `test_photo_offline_uploaded_later`: offline, enter with a photo; close the
    page; while it waits, the bucket holds no object under any path for it
    (Storage list as the service role); open a new page online: one main
    `同人誌_書影` row whose object exists, and the `photos` store is empty.
    (Scenarios: Photo taken offline, uploaded later; No upload before the
    entry.)
  - `test_photo_upload_retried`: route the first Storage POST to a 500; the
    entry is recorded and the cover stays queued; pull to sync: one object, one
    cover row. (Scenario: A failed upload is retried.)
  - `test_photo_blur`: with a photo, choose R-18: `.photo` has `adult` and a
    computed `filter` containing `blur`; tap: clear; choose All ages: clear.
    (Scenarios: Blurred once R-18 is chosen; All ages is clear.)
  - `test_entry_refused_kept_for_attention` gains a photo: after the refusal,
    the cover is in attention with it and the `photos` store still holds the
    photo; dismissing the entry deletes both.
- [ ] **Step 2: Run** them. Expected: fail.
- [ ] **Step 3: Implement;** `mise run shop:version`.
- [ ] **Step 4: Run** the stack file, `tests/app` and `mise run check`.
      Expected: pass.
- [ ] **Step 5: Commit**
      `doujinshi-entry: the cover photo, blurred when adult, uploaded after its entry (D19–D22)`.

### Task 11: Part two's deploy steps and PR

**Files:**

- Modify: `deploy/README.md` (step 30's part two)

- [ ] **Step 1: Write the part-two steps,** one line each, no `\`, no `sudo`:
      the tunnel, the dry run expecting `20261224000500_doujinshi_cover.sql`,
      the apply, `deploy:sync`, `deploy:smoke`; **OWNER, on euterpe: none** (the
      bucket and its policy exist: `supabase/storage/setup.sql`); then, on the
      iPhone: open online (IndexedDB upgrades to version 2), enter a 同人誌 with
      a photo offline, close the app, reopen online, and check the cover in
      Studio (`同人誌_書影`, and the object in `doujinshi_cover_image`).
- [ ] **Step 2: Run every check,** as Task 7 Step 2.
- [ ] **Step 3: Commit** `doujinshi-entry: deploy step 30, part two`.
- [ ] **Step 4: The part-two PR** from `doujinshi-entry-photo`, with
      `Fixes #312` in its body and the whole scenario map (Task 12). Watch CI;
      merge with the squash message from a file once it passes on current
      `main`; then `gh issue view 312 --json state`.

---

### Task 12: Verification, the scenario map and Gate 4

- [ ] **Step 1: Run every check** on the final branch (Task 7 Step 2's list).
- [ ] **Step 2: The scenario → test map,** one line per `#### Scenario:`, in
      each PR body (part one's rows in the first):
  - **catalog/doujinshi** (all `440` unless named):
    - An entry with an existing circle and a new iteration; An announced book is
      pending; A purchased entry needs a purchase date; A 既刊 bought at the
      event; A status outside the four is refused; An unheld 即売会 is refused;
      A new circle is created with the entry; A new circle whose name is taken
      gets a qualifier; A new circle named again by its key; A 合同誌
      keeps the circles' order; No circle links the unknown stand-in; The same
      base twice gets a qualifier; A missing 成人指定 is refused; A reading with
      no katakana is refused; A stand-in with a real circle is refused; An
      entered 同人誌 is not unchecked: the assertions of the same names
    - Replayed after a lost response: `440`, and `test_record_doujinshi_races`
    - The first cover is main; A second cover is not main; Attached twice; An
      unknown operation id is refused: `441`
  - **catalog/provenance:** An entered copy records its origin; An entry origin
    without its entry is refused: `440`
  - **platform/api-access:** The owner enters a 同人誌; Other roles cannot enter
    a 同人誌: `440` (and `441` for covers)
  - **client/shopping-pwa:**
    - Entered offline at the event; A new circle offline; Two entries share a
      new circle; A hiragana reading is converted; The event is remembered:
      `test_entry_offline_at_the_event` (and bun `test_readings`)
    - The event's days are offered; Today outside the schedule; No schedule,
      today by default; An announced book entered before the event; A 既刊's
      date is its purchase date: `test_entry_dates_and_pending` (and bun
      `test_dates`, `test_payload`)
    - A reading the rules refuse; No rating, no request:
      `test_entry_checks_on_device` (and bun `test_readings`)
    - A refused entry is kept for attention:
      `test_entry_refused_kept_for_attention`
    - A wanted book bought offline: `test_mark_bought_offline`
    - Offered from the entry form: `test_mark_bought_from_form`
    - An entry waiting to be sent can't be marked bought:
      `test_waiting_entry_not_markable`
    - Changed elsewhere: `test_mark_bought_changed_elsewhere`
    - Blurred once R-18 is chosen; All ages is clear: `test_photo_blur`
    - Photo taken offline, uploaded later; No upload before the entry:
      `test_photo_offline_uploaded_later`
    - A failed upload is retried: `test_photo_upload_retried`
    - Committed copies never listed; Want list in shelf order; Out of print only
      at the market; Queued at the used bookstore; Wanted doujinshi at the
      market: their existing tests (`test_presets_hide_committed`,
      `test_want_list_order`, `test_out_of_print_market_only`,
      `test_queued_used_bookstore_only`,
      `test_market_lists_doujinshi_by_circle`)
    - An announced 同人誌 at the market: `test_market_lists_doujinshi_by_circle`
    - The bar follows the view; The entry form's name:
      `test_header_names_the_view`; The sign-in view:
      `test_password_alone_shows_nothing`
- [ ] **Step 3: Gate 4, the owner,** after each deploy:
  - part one: step 30's iPhone checks; the 登録 row's source and 既刊's label;
  - part two, on the iPhone (not automatable: design D25): a camera photo and a
    library photo (HEIC), an upright cover from a phone held sideways (EXIF
    orientation), and ten photos in a row without the app reloading.
- [ ] **Step 4: Archive** with `/opsx:archive` once both parts have passed Gate
      4 (catalog/provenance's source joins the origins list, as "shop issue"
      did).
