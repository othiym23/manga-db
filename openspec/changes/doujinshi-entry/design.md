# Design: doujinshi-entry

Change issue: #312. Gate 1 was approved on 2026-12-22, with 「購入済みにする」
kept. Gate 2 was approved on 2026-12-22, with the owner's answers to its two
questions folded in (D8, D17; the last section). The proposal and the spec
deltas are the authority; where this design found a delta incomplete, the delta
was changed in the same commit (listed under "Spec deltas changed here").
Decisions marked **(my call)** were settled here without the owner.

## Intent

At Comiket 109 (three days; the owner leaves around 2026-12-25) the owner buys
同人誌 for cash, with no receipt, often offline. Today the app can only put such
a book on the 会計 board as an uncatalogued line. This change lets the owner
enter a 同人誌 on the phone, offline, with its サークル (held or new), event,
成人指定, date and copy, and later its cover photo, and mark a held wanted book
bought without a 購入.

## Goals

- One idempotent database call records the 同人誌, its circles, its event
  iteration, its access point and one copy, and goes through the write queue
  like every other write.
- A form in the shop app that works offline from the snapshot and fits a 320 px
  phone.
- 「購入済みにする」 on a held wanted or `pending` 同人誌 copy.
- A cover photo, reduced on the device, uploaded only after its entry is
  recorded.
- **The cut line (owner, Gate 1 answer 7):** part one (the entry, its copy,
  「購入済みにする」) deploys alone; part two (the photo) follows if ready.

## Non-goals

As the proposal lists them, plus, from this design:

- **A second copy of a held 同人誌.** The function always makes a new 同人誌.
  When the duplicate check finds an owned book, the form says so; a second copy
  stays in Studio.
- **Editing or resending a refused entry from the form** (a 「フォームに戻す」
  like 「ボードに戻す」). A refused entry can be dismissed; a follow-up issue
  covers the rest.
- **Showing 同人誌 covers on cards** (as the proposal says).
- **Entering an event's schedule** (`即売会_回次_開催`).

## Constraints

- **Deadline:** part one must be deployable by 2026-12-24. The plan orders tasks
  so part one is complete, tested and deployable before any part-two task.
- **Offline first:** every input comes from the snapshot; nothing in the form
  needs the network.
- **Schema rules** (`.claude/rules/schema.md`): new tables have natural keys and
  `FD:` lines; every FK `ON DELETE RESTRICT`; writing roles run SERIALIZABLE and
  clients retry 40001 (ADR-007); English names for operation tables (`doujinshi`
  is allowed, ADR-010 §3).
- **Owner-only:** `authenticated` at `aal2`; `anon`, `aal1` and
  `discovery_worker` refused.
- **#305 follows:** the call's arguments must take new optional keys (a 著作
  and 巻次, a 458 JAN, an edition link) without stranding queued calls.
- **#311 writes `同人誌_書影` too**, so both follow one object path rule.
- **iOS:** the PWA's IndexedDB is the only store for waiting photos; WebKit's
  canvas cannot encode WebP (it falls back to PNG).

## Decisions

### D1. Two parts, in this order

- **Part one** (the cut line's first half):
  - migrations: the `doujinshi_entry` origin value (its own file, as
    `shop_issue` had: an enum value can't be used in the transaction that adds
    it), the operation tables, `record_doujinshi`, `check_origin` and
    `item_provenance` re-created (D9);
  - the client: snapshot sources for events (D14), the form view (D13), the
    queued entry and its local rows (D15), the duplicate check (D16),
    「購入済みにする」 (D12), labels (D24);
  - pgTAP, bun and WebKit tests for every part-one scenario; the deploy section.
- **Part two:** `attach_doujinshi_cover` (D21), the IndexedDB `photos` store
  (D19), photo capture and reduction, the queued cover (D20), the blur (D22),
  their tests.
- **Why this split:** part two touches IndexedDB's version (D19), Storage
  uploads and on-device camera behaviour, the three places most likely to need a
  second try. Part one touches none of them. Part one's form shows no photo
  field at all; part two adds it.

### D2. One function with one JSON argument

`record_doujinshi(op_id uuid, entry jsonb) RETURNS jsonb`.

| Approach                                                                                           | For                                                                                                                                    | Against                                                                                                                                                        |
| -------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **A. `entry jsonb`** (recommended)                                                                 | The signature never changes: #305 adds keys, not parameters. One GRANT forever. Circles (a list of either-or objects) are JSON anyway. | Keys are checked by hand in plpgsql, and a misspelt key must be refused explicitly.                                                                            |
| B. Named SQL parameters with defaults, as `record_purchase` (circles still `jsonb`)                | PostgREST matches by name, and types are checked for free.                                                                             | Every new argument is DROP + CREATE + a new GRANT (`record_purchase` has six GRANT versions); old and new signatures must not overlap. Mixed shape either way. |
| C. One function per step (`create_circle`, `create_iteration`, `create_doujinshi`), queued in turn | Small functions.                                                                                                                       | Several queued writes per entry, each needing the ids of the one before: exactly what an offline queue can't supply. Not atomic.                               |

**Unknown keys are refused** (22023, naming the key), so a misspelt key never
drops a value silently. A missing optional key takes its default, so a call
queued by this version stays valid after #305 adds keys. The function returns
`{"同人誌_id", "個別資料_id", "replayed"}`; a later version may add keys.

### D3. The entry's keys

| Key                | Required            | Value                                                                                                                             |
| ------------------ | ------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `title`            | yes                 | trimmed (ASCII and U+3000 white space); widths kept, as `choose_add_new_work` keeps a title's                                     |
| `成人指定`         | yes                 | a `成人指定.name`                                                                                                                 |
| `status`           | yes                 | `pending`, `want`, `purchased` or `shelved`                                                                                       |
| `publication_date` | no                  | ISO date                                                                                                                          |
| `purchase_date`    | when `purchased`    | ISO date; refused for any other status                                                                                            |
| `circles`          | no (empty: unknown) | an array, in order, of `{"サークル_id": n}` or `{"new": {"key": uuid, "優先名称", "優先名称の読み", "優先名称_ローマ字読み形"?}}` |
| `event`            | no                  | `{"即売会_回次_id": n}` or `{"即売会": "<優先名称>", "回次": n}`                                                                  |

The keys are the column names they fill, so the mapping needs no table.
`purchase_date` and `publication_date` are separate keys (D8), which the Gate 1
delta had folded into one date: the delta is changed to match. The client always
sends the event as `{"即売会", "回次"}`, by the 即売会's natural key: it reads
plainly in the attention list, and it doesn't matter whether the iteration
existed when the entry was queued.

### D4. Idempotent by operation id, op row first

- **Table `doujinshi_entry`:** `op_id uuid PRIMARY KEY`,
  `同人誌_id integer NOT NULL UNIQUE`, `個別資料_id integer NOT NULL UNIQUE`,
  audit columns. Both FKs `ON DELETE RESTRICT DEFERRABLE INITIALLY IMMEDIATE`.
  Natural key `op_id` (the client's id), as `purchase_op` and
  `candidate_decision`. `FD: op_id -> 同人誌_id, 個別資料_id`. Append-only:
  `authenticated` gets SELECT and INSERT (SELECT for D20's lookup); no API role
  may UPDATE or DELETE.
- **Steps**, following `record_purchase` and `decide_candidate`:
  1. A row for `op_id` returns its ids with `replayed: true` and writes nothing
     (new circles and iterations included).
  2. Validate every key (D10) before writing anything.
  3. Take the 同人誌 and 個別資料 ids with `nextval`, defer the op row's FKs,
     and insert the op row **first**. A concurrent replay of the same op then
     collides on `doujinshi_entry_pkey`, the key step 1 read, which SERIALIZABLE
     reports as 40001 (retried, then step 1 answers), not as 23505 on the access
     point key, which would send a good write to attention (`record_purchase`'s
     #245, same reasoning).
  4. Circles (D5), the iteration (D7), the access point (D6), the 同人誌, its
     circle links, its iteration link, the copy and its origin (D9).
- **Client:** `classifyError` also counts 23505 on `doujinshi_entry_pkey` as
  `replayed`, as it does for `purchase_op_pkey`.
- **A deleted 同人誌:** the RESTRICT keys mean a mistaken entry deleted in
  Studio needs its op row deleted first. That is deliberate: the op row is the
  copy's origin record (D9).

### D5. New circles carry a client key

Two entries queued offline may both name a circle created on the spot.

| Approach                                               | Result                                                                                                                                                                        |
| ------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A. Each `new` circle is created; the second gets `(2)` | Two circles for one, which the owner then merges in Studio. Wrong at the very moment the feature is meant for.                                                                |
| B. Reuse a circle with the same 優先名称 and reading   | Guesses: two real circles can share a name and reading, and the spec's "a taken name gets a qualifier" would become "a taken name is reused", silently linking the wrong one. |
| **C. A client key per new circle** (recommended)       | Exact: the device makes one uuid per circle it creates, and every entry that names that circle repeats its full `new` object with the same key.                               |

- **Table `doujinshi_entry_circle`:** `client_key uuid PRIMARY KEY`,
  `サークル_id integer NOT NULL UNIQUE REFERENCES サークル ON DELETE RESTRICT`,
  audit columns; `FD: client_key -> サークル_id`; SELECT and INSERT for
  `authenticated` only.
- **In the function:** a `new` circle whose key is recorded links that circle
  when the circle's 優先名称 is the name sent, and is refused (22023, naming the
  key) when it isn't, as the catalog/doujinshi delta requires ("a client key
  recorded for another name"); otherwise the circle is created (D6) and its key
  recorded. A rename in Studio while a second entry is queued sends that entry
  to attention, which the owner sees; corrected at planning (was "its name is
  not compared again").
- **Why each entry repeats the whole object:** if the first entry is refused,
  the second still creates the circle; replay order never matters.
- **On the device:** a circle made in the form is added to the snapshot's
  `サークル` at once (D15), carrying its key, so the next entry's circle search
  finds it and sends `{"new": …}` with the same key.
- **Delta changed:** catalog/doujinshi now says a new circle carries a client
  key and a later entry with that key links the circle the first made, with a
  scenario.

### D6. Access points, with the lowest free qualifier

- **A circle:** base = its trimmed 優先名称, as the loader assigns
  (`scripts/load/access_points.py`): base, then `base (2)`, `base (3)`, … until
  one is free.
- **The 同人誌:** base =
  `同人誌_典拠形アクセス・ポイント(title, first circle, iteration)`, then the
  same loop.
- **No shared helper:** the loops are four lines each, inside the function; a
  helper across two tables would need dynamic SQL.
- **Races:** each loop reads the candidate key before inserting it, so a
  concurrent insert of the same key is a serialization failure (40001, retried),
  not a 23505. The pgTAP race test must hold two real sessions (the
  `postgres-serializable` skill: a test that doesn't race passes without the
  fix); the device sends one entry at a time, so this is a backstop.

### D7. The event

- `{"即売会_回次_id": n}`: that iteration, or 22023 naming `event` if absent.
- `{"即売会", "回次"}`: the 即売会 by its 優先名称 (natural key), else 22023
  naming `event.即売会`; a 回次 of zero or less, 22023 naming `event.回次`. The
  iteration is found by `即売会_回次_natural_key`, or inserted
  (`ON CONFLICT ON CONSTRAINT … DO NOTHING`, then selected).
- No 即売会 and no schedule row is ever written (owner, Gate 1 answer 6).

### D8. Dates: publication, purchase, and where a copy was bought

- **A 新刊 bought at the event** (the common case): the form's one date fills
  both `publication_date` and `purchase_date`.
- **A 既刊 bought at the event** (published at C107, bought at C109): the Gate 1
  delta would record C109's day as its publication date, which is wrong and
  stays wrong (there is no edit form).

  | Approach                                        | Cost                                                     | Result                                                     |
  | ----------------------------------------------- | -------------------------------------------------------- | ---------------------------------------------------------- |
  | A. Keep one date for both                       | none                                                     | a wrong publication date on every 既刊                     |
  | B. Ask for two dates                            | two date controls on a 320 px form, used once in a while | right, but slower for the common case                      |
  | **C. A 「既刊」 switch** (recommended, my call) | a checkbox; the function's keys are separate anyway (D3) | the date is the purchase date only; publication date blank |

  With 「既刊」 on, the event is cleared and becomes optional: the event a
  同人誌 links is where it was first sold, which is what its access point names,
  and the form can't know it. The owner may pick the debut event if known.
  **Settled (owner, Gate 2 answer 1):** a 既刊 bought at C109 keeps its debut
  event, left blank unless known; it is never recorded as C109. Where it was
  bought is read from its purchase date (below), not from its event.

- **The time on a purchase date** (`個別資料.purchase_date` is `timestamptz`):
  **noon in Asia/Tokyo** on the date, for both the entry function and
  「購入済みにする」 (my call). Noon keeps the same calendar date when shown in
  any zone from UTC−3 to UTC+14; midnight would show as the day before anywhere
  west of Japan. The device clock was rejected: it would differ between the two
  paths, and nobody reads a 同人誌's purchase time.
- **Where a copy was bought, without a 購入:** read it from the purchase date
  falling within an iteration's `即売会_回次_開催` days (the owner attends one
  event a day). No schema now (my call). A copy-to-iteration side table was the
  alternative; it is additive later if the inference proves too weak. This makes
  C109's schedule row worth entering (D23).

### D9. A new origin: `doujinshi_entry`

| Approach                                  | For                                                                                                                                     | Against                                                                                                                                                                      |
| ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A. `manual`, filled by `check_origin`     | no migration; `created_by = authenticated` already tells it from Studio                                                                 | `origin_source`'s comment and catalog/provenance define manual as "Studio, SQL by hand": an app entry labelled manual is the kind of row the provenance checks exist to find |
| **B. A new value** (recommended, my call) | every other app path has one (`shop_add`, `checkout`, `shop_issue`); the op row is a real source record that `item_provenance` can name | an enum migration of its own, a `check_origin` branch, a view column, a provenance delta                                                                                     |

- **The value:** `doujinshi_entry` (English, ADR-010 §3; no glossary row).
- **Its source record:** the `doujinshi_entry` row naming the copy.
  `check_origin` refuses a `doujinshi_entry` copy that is not a 同人誌 copy or
  that no op row names (23514), as it does for a checkout copy with no
  `purchase_item`.
- **`item_provenance`** gains `item_doujinshi_entry_op` (the op id) at the end,
  so "A volume can be traced to its origin" holds for these copies.
- **The comment** on `origin_source` is re-written with the new value, citing
  this design.
- **Delta added:** `specs/catalog/provenance/spec.md`, an ADDED requirement
  whose source joins the list at archive, as `shop-magazines` did.

### D10. Validation, refusals and readings

- **Every refusal** is raised before any write, SQLSTATE 22023, with DETAIL the
  key's path (`title`, `成人指定`, `status`, `purchase_date`, `event.即売会`,
  `circles[2].優先名称の読み`, …). The app shows the field's label from that
  path, else the message. A stand-in with another circle and the same circle
  twice name `circles`.
- **The 成人指定** is looked up in `成人指定` (not left to the FK's 23503), so
  the refusal names the field.
- **A new circle's reading:** the server trims it, applies NFKC (U+3000 and
  half-width katakana become what `name_reading` allows), then casts to
  `name_reading` inside a sub-block that turns the domain's 23514 into 22023
  naming the field. The name and romanized name are trimmed only.
- **On the device** (my call, delta changed): the reading field converts
  hiragana to katakana and applies NFKC as the owner types, then checks
  `name_reading`'s four rules. The iPhone's kana keyboard types hiragana, so
  without this every reading typed at the event would be refused. The rules are
  ported to `entry.js` from the domain's CHECKs, and a bun test runs the same
  cases as `name_reading`'s pgTAP.
- **Not marked unchecked:** the function never writes `同人誌_成人指定_未確認`.

### D11. Access

- `record_doujinshi` and `attach_doujinshi_cover` are SECURITY INVOKER, as
  `decide_candidate`: the owner may do every step (default DML on the 同人誌
  tables, INSERT on `item_origin`).
  `REVOKE EXECUTE … FROM PUBLIC, anon, service_role, discovery_worker; GRANT EXECUTE … TO authenticated`.
- `aal1` is refused by the existing pre-request `require_second_factor`; pgTAP
  covers `anon`, `discovery_worker` and an `aal1` claims setting, as
  `140_api_access` does.
- The new tables:
  `REVOKE ALL … FROM anon, authenticated, service_role, discovery_worker; GRANT SELECT, INSERT … TO authenticated`.
- Storage: the existing policy `manga_megami_owner_aal2` already lets the owner
  at `aal2` insert into `doujinshi_cover_image`. No change.

### D12. 「購入済みにする」

- **What it does:** queues a compare-and-set PATCH of the copy:
  `status = 'purchased', purchase_date = <date at noon Tokyo>` where
  `id = … AND status = <the status shown>`. It reuses `replayStatus` (cart.js's
  `status` writes) with an optional `purchase_date`, under a new kind `bought`
  so the pending and attention lists can name it. `REAPPLY` and `SETTLED` reuse
  `status`'s.

  | Approach                                                          | For                                                                                                        | Against                                                      |
  | ----------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
  | **A. The queued PATCH** (recommended)                             | no server code; the "changed elsewhere" check, its attention text and its replay rule exist and are tested | the client computes the timestamp                            |
  | B. A function `mark_doujinshi_bought(op_id, copy_id, from, date)` | the server computes noon Tokyo, and can refuse a book copy                                                 | a migration, pgTAP and a GRANT for what a PATCH already does |

- **Queued:** yes, like every write (spec "Offline write queue").
- **The date:** a small sheet with the date and the button, prefilled as the
  form's date is, from the event last used on the device (D14's rule): today at
  the event, else the event's first day, else today. One tap to confirm.
- **Where:** the market card of a `want` 同人誌 copy (beside 「カゴに入れる」),
  each wanted or `pending` 同人誌 in circle browsing, and the form's duplicate
  notice (D16). An `in cart` copy doesn't get it: it is on the 会計 board
  already.
- **Not on a copy still waiting to be sent** (a local row, D15): its id isn't
  the server's yet. The card shows 「送信待ち」 instead (my call; delta
  changed). Changing the queued entry's status in place would race a pass in
  flight.

### D13. The form is its own view

| Approach                                               | For                                                                                                                                                                                              | Against                                                  |
| ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------- |
| **A. A view** (`#view-doujinshi`, recommended)         | eight fields and a circle list scroll as a page; iOS's keyboard and a modal `dialog` fight over scrolling; the header names it like every view; the camera's return lands on a page, not a modal | "The header names the view" gains a name (delta changed) |
| B. A sheet over the market (`dialog`, as `settle-add`) | the list stays underneath                                                                                                                                                                        | a long scrolling modal with a keyboard at 320 px         |

- **Reached from:** 「同人誌を登録」 at the foot of the market preset's 同人誌
  groups (shown even when none are wanted), and in each circle of circle
  browsing, which opens the form with that circle chosen. Sending or
  「キャンセル」 returns to where it came from.
- **Order of fields**, top to bottom: title; サークル (chosen chips in order, a
  search box over the cached circles, 「新しいサークル…」 opening name, reading
  and romanized name inline); 即売会 (a select of the held ones, by reading)
  and 回次 (numeric keypad); 「既刊」; the date (D14); 成人指定 (a four-button
  segmented control, none chosen); status (segmented, as an add's); the photo
  (part two); 「送信」 and 「キャンセル」.
- **At 320 px**, labels sit above their fields; the 成人指定 and status controls
  wrap between whole buttons, as triage-layout D4 allowed.
- **A draft** of the fields is kept in `prefs` as the owner types, and
  「同人誌を登録」 reopens the form with it after the app is reloaded (iOS may
  reload a PWA after the camera, under memory pressure); it is cleared on send
  or cancel (my call). Part one does not reopen the form at launch: launch keeps
  "The app reopens on 新刊 when it was shown last" (final review I1). Part two,
  which brings the camera, may add that with a MODIFIED delta of it.
- **Modules:** `app/shop/entry.js` (pure: defaults, checks, payload, local rows;
  tested in bun) and `app/shop/entry-form.js` (the view). Part two adds
  `app/shop/photo.js`.

### D14. Events and their days on the device

- **New snapshot sources:** `即売会` (id, 優先名称, 優先名称の読み),
  `即売会_回次` with its schedule embedded
  (`*, 即売会_回次_開催(first_day, last_day)`), and `成人指定` (name, jpro_code,
  informal_name) for the form's four choices and D22's blur (added at planning).
- **The date rule** (spec): the iteration typed (即売会 + 回次) is looked up on
  the device. With a schedule, the date is a select of its days, today chosen
  when it is one of them, else the first day. With none, or no event, a date
  input, today by default. "Today" is the device's date.
- **The status default:** `purchased` when the date is today, `want` otherwise;
  recomputed when the date changes until the owner chooses a status.
- **Last used:** `prefs.lastEvent = {即売会_id, 回次}`, written on send.

### D15. An entry shown before sync

- **Local ids:** negative integers from a `prefs` counter, kept on the queued
  entry's `meta` (`{同人誌_id, 個別資料_id, circles: {key: id}}`), so every
  re-apply builds the same rows. Negative integers, not strings, because
  `search.js` and `lists.js` compare ids by subtraction.
- **What is added**, in `enqueue`'s transaction and again by `REAPPLY` on each
  fresh snapshot while the entry is queued:
  - a `同人誌_一覧` row (title, circles' ids and names, 即売会 and 回次,
    成人指定 and its informal name, `所蔵` from the status, the copy's id and
    status);
  - a `doujinshi_purchase_list` row when the status is one it lists;
  - a `サークル` row per new circle not already added.
- **Replaced:** once the entry is sent, the pass's refresh replaces each source
  whole and nothing re-applies it, so the server's rows take the local ones'
  place. If two entries share a new circle and the snapshot refreshes between
  them (a 40001 past its retries), the circle shows twice until the second is
  sent; rare, harmless, accepted (my call).
- **Cards on local rows** show 「送信待ち」 and no buttons.

### D16. The duplicate check

Before sending, the form looks in the snapshot (local rows included) for a
同人誌 whose title equals the entry's after NFKC and lower-casing, and whose
first circle is the entry's first (by id, or by client key for a new one). With
no circle chosen, the entry's first circle is the unknown stand-in, which the
server will link (a same-titled book under it is likely the same one; fix round
1). If found, it shows that book with its status and:

- 「購入済みにする」 when its copy is `want` or `pending` (D12, with the form's
  date), which closes the form and queues no entry;
- 「別の同人誌として登録」, which sends the entry anyway;
- for an owned copy, 「所蔵あり」 and only the second button.

### D17. `pending` 同人誌 and the market preset

- **Before this change:** `doujinshi_purchase_list` includes `pending`, but the
  market lists only `want` and `in cart` 同人誌 (`DOUJINSHI_STATUSES`), so an
  announced book shows only in circle browsing.
- **Settled (owner, Gate 2 answer 2):** the market lists `pending` 同人誌 too,
  after the wanted ones (`want`, `in cart`) in each circle, with their status
  label. The owner enters `pending` for books announced for a coming event; at
  that event they are exactly what the list is for.
- **Cost:** `DOUJINSHI_STATUSES` gains `pending`; `compareDoujinshi` sorts a
  circle's `pending` copies after its wanted ones (a status rank between the
  circle and the title); the card is a wanted card's, and shows its status
  「未定」 (`status.pending`, which exists), since `showsStatus` hides only
  `want` on the list; it offers 「購入済みにする」 (D12).
- **Delta:** none here. market-doujinshi-only (archived 2026-12-23) REMOVED
  "Presets per kind of shopping" and replaced it with "Shopping presets, the
  market for 同人誌", which already carries this change's additions (`pending`
  at the market, and its scenario).

### D18. One object path rule, shared with #311

`<同人誌_id>/<sha256 of the stored bytes>.<ext>`, `ext` from the MIME type
(`jpg`, `png`, `webp`): the loader's `storage.object_path` rule, unchanged.

| Approach                                          | For                                                                                                                      | Against                                                                                         |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------- |
| **A. `<同人誌_id>/<sha256>.<ext>`** (recommended) | #311 needs no change; objects group by 同人誌; the spec already requires uploading after the entry, when the id is known | the device must learn the id (D20)                                                              |
| B. `entry/<op_id>/<sha256>.<ext>`                 | known offline                                                                                                            | two rules for one bucket; a loaded and an app cover of one 同人誌 live under different prefixes |
| C. `<sha256>.<ext>`                               | one rule, known offline, deduplicates                                                                                    | no grouping; an object can't be traced to its row without the table                             |

`attach_doujinshi_cover` refuses a path that doesn't follow the rule for its
同人誌 (22023), and `同人誌_書影`'s table comment states the rule.

### D19. The photo on the device

- **Size and format:** the long edge reduced to **1600 px**, JPEG at quality
  0.85, about 250–450 KB a cover (my call). JPEG because WebKit's
  `canvas.toBlob` can't write WebP; `photo.js` checks the blob's type and keeps
  whatever PNG or JPEG it gets. 1600 px keeps a cover's text legible; the app
  shows the 600 px rendition anyway. Re-encoding drops EXIF, GPS included.
- **Against storage:** 60 photos are about 25 MB, far below an iOS origin's
  quota. The form checks `navigator.storage.estimate()` as `cacheImages` does,
  and refuses a photo rather than fail later.
- **Where it waits:** a new object store `photos` (key → `{type, bytes}`, as
  `images` stores bytes), which means IndexedDB version 2. `onupgradeneeded`
  becomes
  `if (oldVersion < 1) {…the seven stores}; if (oldVersion < 2) createObjectStore("photos")`.
  - **Not in the outbox entry:** `pendingCount` and the queue's render read
    every entry, and would read every photo's bytes each time.
  - **Not in `images`:** `pruneImages` deletes every key not in the current
    snapshot's images.
- **Taken with** `<input type="file" accept="image/*">` (no `capture`, so iOS
  offers the camera and the library), decoded with `createImageBitmap` and drawn
  to a canvas.

### D20. The cover in the queue

- **One more queued write**, kind `doujinshi_cover`, queued with its entry in
  the same transaction and just after it (`created_at` order). Its payload:
  `{entry_op_id, photo_key, mime, sha256, label}`. It counts with the waiting
  writes, as the spec asks, with no other change to the count.
- **Its replay:**
  1. read `doujinshi_entry?op_id=eq.<entry_op_id>` for the 同人誌's id. No row:
     the entry is in `attention` → `attention` ("its entry was refused"), so the
     cover waits with it and keeps its photo; still in the outbox → `stop`
     (can't happen in replay order, but keeps the rule total).
  2. upload to `<id>/<sha256>.jpg` with `upsert: false`; Storage's "already
     exists" counts as uploaded (the bytes are the same, by their hash). The
     reply's shape is captured from the stack's Storage and used as the test
     fixture (live-api-shapes rule; the loader's `_already_exists` is the source
     reading).
  3. call `attach_doujinshi_cover`; idempotent, so a replay writes nothing.
  4. on success, delete the photo from `photos` in the settling transaction.
- **Why a lookup, not the entry's reply:** the reply can be lost (the case the
  op id exists for), and a cover queued by an earlier page would have no reply
  to read. The lookup works whatever happened.
- **Dismissing a refused entry** dismisses its cover too, and deletes the photo.

### D21. `attach_doujinshi_cover`

`attach_doujinshi_cover(image_path text, image_mime text, 同人誌_id integer DEFAULT NULL, entry_op_id uuid DEFAULT NULL) RETURNS integer`
(the cover row's id). Exactly one of the two targets (22023 otherwise); an
unknown op id is P0002 (attention, the spec's "refused, nothing written"). The
MIME type must be PNG, JPEG or WebP, and the path must follow D18. The same path
on the same 同人誌
returns the existing row; the first cover is `is_main`, later ones not (the
`one_main` index backs it). Plain named parameters here, not JSON: a cover has
nothing #305 will add.

### D22. The blur

- `.photo.adult img { filter: blur(24px) }` when the form's 成人指定 has JPRO
  code 03 or 04 (成人向け（性）, 成人向け（暴力）), read from the vocabulary's
  `jpro_code`, not its label, so a renamed row still blurs.
- The photo is a button (`aria-pressed`, label 「写真を表示」): a tap shows it
  clear until the 成人指定 or the photo changes.
- The photo is shown nowhere else in this change.

### D23. C109's schedule on euterpe

- **Can't be checked from here.** The owner checks it, with
  `mise run deploy:tunnel` running, in one line (read-only):

  ```sh
  env PGPASSWORD="$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)" PGOPTIONS='-c default_transaction_read_only=on' psql "postgresql://postgres@127.0.0.1:15432/postgres" -c "SELECT e.優先名称, r.回次, h.開催地, h.first_day, h.last_day FROM 即売会 e LEFT JOIN 即売会_回次 r ON r.即売会_id = e.id AND r.回次 = 109 LEFT JOIN 即売会_回次_開催 h ON h.即売会_回次_id = r.id WHERE e.優先名称 = 'コミックマーケット'"
  ```

  Or in Studio: table `即売会_回次_開催`. After part one is deployed, the app
  shows it too: choosing コミックマーケット 109 in the form offers its days.

- **What each answer means:**
  - no row: コミックマーケット isn't held, and the form can't offer it. That
    blocks the trip's use; add the 即売会 in Studio.
  - a row with no 回次: the first entry creates the iteration; no days offered.
  - a 回次 with no days: the form takes any date, today by default. At the event
    that is right, but D8's "where bought" has nothing to read.
  - days: the form offers them.
- **If missing,** the owner adds the iteration and its `即売会_回次_開催` row in
  Studio, with the days and 開催地 from Comiket's own announcement. Not in a
  migration (my call): the dates need a source the owner holds, migrations must
  not depend on euterpe's rows, and event entry is deferred (answer 6).

### D24. Labels and glossary

- New labels, Japanese / English: 「同人誌を登録」 / "Add doujinshi",
  「新しいサークル…」 / "New circle…", 「購入済みにする」 / "Mark bought",
  「既刊」 / "Back issue", 「別の同人誌として登録」 / "Add as another",
  「写真を表示」 / "Show photo"; 「送信待ち」 exists. Field names come from
  existing glossary rows (サークル, 即売会, 回次, 成人指定, 優先名称の読み).
- **登録 has no glossary row.** Adding one with a source is a part-one task (a
  dictionary entry, as 一覧 and 未確認 have). 既刊 has a row (`unverified`); its
  identifier column gains the label, and it goes on the Gate 4 list.

### D25. Tests

**Where:**

- **pgTAP:** `supabase/tests/440_doujinshi_entry.test.sql` (part one: the
  function, the tables, origin, access), `441_doujinshi_cover.test.sql` (part
  two); renumbered at planning from 420/421, since cover-attach holds 420 and
  doujinshi-loads 430. `000_harness` passes unchanged: both new tables have
  natural keys and `FD:` lines.
- **bun (pytest):** `tests/app/test_shop_entry.py` over `entry.js`: date and
  status defaults, the reading check and its hiragana conversion, the duplicate
  match, the payload, local rows.
- **WebKit stack:** `tests/deploy/test_shop_doujinshi_entry.py`, reusing
  `test_shop_stack.py`'s fixtures; offline is `context.set_offline(True)`. The
  form is checked at **320 and 390 px**, in Japanese and English (nothing
  overflows; 「送信」 reachable), and `test_header_names_the_view` gains the new
  view. Part two's photo is set with `set_input_files` from a fixture JPEG.
- **Cost** (tests-carry-their-weight): one world seeds the 即売会, two circles
  (one with a name to collide with), a schedule and a held 同人誌; the
  offline/online scenarios share one page where they chain (enter offline →
  relaunch → online).

**Scenario → test:**

| Spec                | Scenario                                                                                                   | Test                                    | Part |
| ------------------- | ---------------------------------------------------------------------------------------------------------- | --------------------------------------- | ---- |
| catalog/doujinshi   | An entry with an existing circle and a new iteration                                                       | 440                                     | 1    |
|                     | An announced book is pending                                                                               | 440                                     | 1    |
|                     | A purchased entry needs a purchase date                                                                    | 440                                     | 1    |
|                     | A 既刊 bought at the event                                                                                 | 440                                     | 1    |
|                     | A status outside the four is refused                                                                       | 440                                     | 1    |
|                     | An unheld 即売会 is refused                                                                                | 440                                     | 1    |
|                     | A new circle is created with the entry                                                                     | 440                                     | 1    |
|                     | A new circle whose name is taken gets a qualifier                                                          | 440                                     | 1    |
|                     | A new circle named again by its key                                                                        | 440                                     | 1    |
|                     | A 合同誌 keeps the circles' order                                                                          | 440                                     | 1    |
|                     | No circle links the unknown stand-in                                                                       | 440                                     | 1    |
|                     | The same base twice gets a qualifier                                                                       | 440                                     | 1    |
|                     | A missing 成人指定 is refused                                                                              | 440                                     | 1    |
|                     | A reading with no katakana is refused                                                                      | 440                                     | 1    |
|                     | A stand-in with a real circle is refused                                                                   | 440                                     | 1    |
|                     | An entered 同人誌 is not unchecked                                                                         | 440                                     | 1    |
|                     | Replayed after a lost response                                                                             | 440                                     | 1    |
|                     | The first cover is main / A second cover is not main / Attached twice / An unknown operation id is refused | 441                                     | 2    |
| catalog/provenance  | An entered copy records its origin                                                                         | 440                                     | 1    |
|                     | An entry origin without its entry is refused                                                               | 440                                     | 1    |
| platform/api-access | The owner enters a 同人誌 / Other roles cannot enter a 同人誌                                              | 440                                     | 1    |
| client/shopping-pwa | Entered offline at the event                                                                               | stack                                   | 1    |
|                     | The event's days are offered / Today outside the schedule / No schedule, today by default                  | bun (rules) + stack (one schedule case) | 1    |
|                     | An announced book entered before the event                                                                 | bun + stack                             | 1    |
|                     | A 既刊's date is its purchase date                                                                         | bun                                     | 1    |
|                     | A new circle offline                                                                                       | stack                                   | 1    |
|                     | Two entries share a new circle                                                                             | stack                                   | 1    |
|                     | A reading the rules refuse / A hiragana reading is converted                                               | bun + stack                             | 1    |
|                     | No rating, no request                                                                                      | stack                                   | 1    |
|                     | The event is remembered                                                                                    | stack                                   | 1    |
|                     | A refused entry is kept for attention                                                                      | stack (part 2 adds the photo assertion) | 1, 2 |
|                     | A wanted book bought offline / Offered from the entry form / Changed elsewhere                             | stack                                   | 1    |
|                     | An entry waiting to be sent can't be marked bought                                                         | stack                                   | 1    |
|                     | The bar follows the view / The entry form's name / The sign-in view                                        | stack (`test_header_names_the_view`)    | 1    |
|                     | Blurred once R-18 is chosen / All ages is clear                                                            | stack                                   | 2    |
|                     | Photo taken offline, uploaded later / No upload before the entry / A failed upload is retried              | stack (Storage routed to 500 once)      | 2    |

**Not automatable:** the camera, HEIC from the library, EXIF orientation and
memory on a real iPhone. Part two's Gate 4 includes an on-device check
(live-api-shapes rule: platform behaviour is verified on the device).

### D26. Open review findings on the files touched (workflow rule 6)

- **#391** item 2, `sync.js` `lockedPass`'s timeout detection: left open
  (unrelated to the queue's new kinds; its fix wants its own test).
- **#415**, `app.js`'s 新刊 reload after a pass that isn't `ok`: left open.
- **#449**, search results' covers: left open (another view).
- **#157**, a missing pgTAP for a blank サークル access point: left open; this
  change refuses a blank 優先名称 before the CHECK is reached.
- **#223**, the doujinshi loader's circle positions: #311's.

None is fixed here: part one's deadline leaves no room for unrelated fixes.

## Spec deltas changed here

- **catalog/doujinshi:** separate publication and purchase dates (D3, D8); a new
  circle's client key (D5); scenarios "A 既刊 bought at the event" and "A new
  circle named again by its key"; "A purchased entry needs a date" names the
  purchase date.
- **catalog/provenance:** new delta, the `doujinshi_entry` origin (D9).
- **client/shopping-pwa:** the 「既刊」 switch (D8); hiragana converted in the
  reading (D10); two offline entries share a new circle (D5); 「購入済みにする」
  not offered on an entry waiting to be sent (D12); the header names the new
  view (D13, a MODIFIED requirement). No preset delta: market-doujinshi-only
  (archived 2026-12-23) replaced "Presets per kind of shopping" with "Shopping
  presets, the market for 同人誌", which already carries this change's additions
  (D17).

## Risks

- **The deadline.** Mitigated by the cut line; part one has no IndexedDB
  upgrade, no Storage write and no camera.
- **IndexedDB version 2** (part two): a page still running the old code opens
  version 1 against a version 2 database and fails with VersionError until it
  reloads. The update flow reloads on a new version (`test_shop_update.py`); a
  stack test opens version 1 data under version 2 and checks the queue survives.
- **Storage's duplicate reply** differs between versions; captured from the
  stack (D20).
- **iOS camera and memory:** a 12 MP photo decodes to about 48 MB; the canvas
  stays under WebKit's 16.7 M-pixel limit. Checked on the iPhone at Gate 4.
- **Entering the same book twice** (in Airtable and the app, or twice in the app
  past the duplicate check) makes `(2)`; Studio fixes it.
- **C109's schedule** may be missing (D23): the form still works; only the
  offered days and the "where bought" inference are lost.

## Deploy

Part one, once merged (each command one line; a new deploy/README.md section
carries them):

1. Mac: `mise run deploy:tunnel` (leave it running).
2. Mac: `deploy:migrate -- --dry-run`, expecting the two part-one files (the
   origin value, then the entry), then `deploy:migrate`.
3. Mac: `deploy:sync` (runs `deploy:migrated` first).
4. No worker rebuild and no root step: no worker or compose file changes.
5. Mac: `deploy:smoke`.
6. Owner: run D23's check; add C109's schedule in Studio if it is missing.
7. Owner, on the iPhone: open 漫画女神 online so it reloads; enter one test
   同人誌 online and one offline, then keep them or delete them in Studio (op
   row, origin, copy, links, 同人誌, in that order).

Part two: one migration (`attach_doujinshi_cover`), then steps 1–5 again, and on
the iPhone: open online (the IndexedDB upgrade runs), enter a 同人誌 with a
photo offline, close the app, reopen online, and check the cover in Studio
(`同人誌_書影`).

## Owner answers (Gate 2, 2026-12-22)

1. **A 既刊 bought at C109** (D8): it keeps its debut event, left blank unless
   known; it isn't recorded as C109.
2. **`pending` 同人誌 in the market** (D17): yes, they show in the market list,
   after the wanted ones in each circle.
