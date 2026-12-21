# Design: kept-add-actions

Change issue: #309. Proposal and spec deltas approved at Gate 1, 2026-12-20.
Light path: this design (Gate 2) and `plan.md` (Gate 3) were approved together
on 2026-12-20, with three answers folded in here:

- **a.** Making from the book under a 巻 that has a 体現形 without an ISBN
  reuses that 体現形 (D7, now a decision).
- **b.** The series search under variant names is #381, a non-goal (D10).
- **c.** #292 is in scope: a title match must be confirmed (D16), before the
  known-series 出版社 shortcut (D4 step 5) relies on it.

Three more answers on the plan, 2026-12-20 (D7, D16 and the new D17):

- **d.** Several ISBN-less 通常版 体現形 on one 巻 make "make from the book"
  refuse (22023) and the add needs attention: as planned, nothing changes.
- **e.** Reusing an ISBN-less 体現形 while the form's 出版社 disagrees with the
  体現形's own logs a warning (D17).
- **f.** A title match confirmed by the 出版社 alone logs a warning for now
  (D17). Better signals (creators, NDC) are #384.

## Confirmed at Gate 2

The owner confirmed each reading as recommended (2026-12-20). The "If not" notes
are kept as the record of what was weighed.

- **(a) An edition-run add goes back to the worker** with the chosen 著作 and
  run, and the processor reads the record again, so NDL supplies the release
  date, 出版者 and シリーズ. _Why:_ the record exists (it was found), so one
  request fills everything; a hand-made volume would wait for NDL with nothing
  read until the weekly lookup. _If not:_ the edition-run action becomes a
  variant of "make from the book" (D7) with an edition-type argument, and the
  volume awaits NDL; `shop_add_run_choice` (D5) and the processor's run branch
  (D4) are dropped.
- **(b) `volume exists without ISBN` is settled by the processor with no tap.**
  _Why:_ the scanned ISBN is the same book's (Gate 1 answer 6), and the answer
  names no action on the card. _If not:_ the add is kept as today and the card
  gains a "this is that volume" action, an owner function running D8's steps;
  D8's apply_add branch stays either way.
- **(c) Discovery records an unknown 出版者 as a variant only, and creates
  nothing until it is linked.** _Why:_ discovery makes `pending` copies the
  owner never asked for; filing them under a guessed 出版社 would be a silent
  catalogue write, and the next monthly search (or the harvest) finds the record
  again once the variant is linked. _If not:_ classify proceeds with the series'
  出版社 as the add processor does (D4) and records the suggestion; the spec's
  "An unknown 出版者 is recorded" scenario changes (Gate 1 reopens for that
  requirement).
- **(d) `stored` and `superseded` count as owned for the without-ISBN case, and
  so does `duplicate`.** The spec delta already lists all six (`purchased`,
  `shelved`, `boxed`, `stored`, `superseded`, `duplicate`). _Why:_ a stored copy
  is still the owner's; a second copy of it is a duplicate. `is_owned()` leaves
  out `duplicate`, but the owner counts it, so D8 tests
  `is_owned(status) OR status = 'duplicate'`; `is_owned()` itself is unchanged
  (other callers depend on it). _If not:_ the owned set in D8 drops
  `stored`/`superseded`, and the spec delta is edited to match.

## Intent

The owner is in Japan from about 2026-12-25. Kept adds made while shopping must
be settled in the app, offline if need be, never in Studio. The 2026-12-20
smoke-test receipt showed the cases: a new volume NDL has not catalogued (add
10), a 出版者 printed under a name the catalogue doesn't know (add 11), and the
edition and without-ISBN cases the worker keeps. Success: each such kept add is
settled from its card in one or two taps, and a later record printed with the
same name matches without a tap.

**Non-goals** are in the proposal, filed as #366, #372–#379, #381 and #384.
**Anti-goals:** the worker creating a 出版社; a 体現形 with no 出版社; a
hand-made volume silently overwritten by NDL; any new path that writes the
catalogue from the app other than through an owner function.

## Approaches

1. **Variants as rows plus a name view; each app action an owner function
   (chosen).** The worker and discovery match against one view; every app action
   is a SECURITY DEFINER function queued in the outbox like `retry_add`. This is
   the shape Gate 1 approved (answer 2) and reuses settle-kept-adds' patterns
   (functions by op id, repeat writes nothing, one outbox kind per function).
2. **Variants as a `text[]` of aliases on 出版社.** Rejected: a variant must
   exist before it is linked (an unlinked variant is the owner's to-do), and an
   array on 出版社 can't hold an unlinked name, a suggestion or a unique key
   after normalization.
3. **Make from the book as a client-side insert of 巻/体現形/個別資料 through
   PostgREST.** Rejected: several writes, not one transaction; it would repeat
   `apply_add`'s copy and purchase rules in JavaScript; offline replay could
   leave half a volume.

For sharing `apply_add`'s steps: **call `apply_add` with a built volume (chosen,
D7)** over **factoring the copy step into its own function** (rejected: rewrites
a deployed function's body for no behaviour gain, and its 72 pgTAP checks would
be re-proved through a new seam).

## Decisions

### D1. The variant table and the name view

- **`publisher_variant`**: `id serial` PK, `name text NOT NULL` (the 出版者 as
  first printed, `CHECK (btrim(name) <> '')`), `created_at`, `modified_at` and
  the trigger. Natural key `UNIQUE (name)` (the harness checks plain columns
  only). **Uniqueness after normalization** is a unique expression index,
  `publisher_variant_name_key_idx ON publisher_variant (publisher_name_key(name))`,
  so 「ＫＡＤＯＫＡＷＡ」 and 「KADOKAWA」 are one variant (spec "A variant is
  recorded once"). No stored key column: that would be a derived value, which
  ADR-006 forbids without an exemption.
- **`publisher_name_key(text)`**, IMMUTABLE SQL:
  `regexp_replace(normalize($1, NFKC), '\s+', '', 'g')`, mirroring `ndl._norm`
  (NFKC maps U+3000 to a space before it is removed). Task 1's first test
  creates the index; if PostgreSQL 17 marks `normalize()` STABLE rather than
  IMMUTABLE the index is refused, and the fallback is a stored key column with
  an owner-approved FD exemption. (Builder check, not expected.)
- **The name.** ADR-008 would allow NCR2018's 異形名称, but the NCR2018 text is
  not in `data/sources/`; with no sourced term the table stays English, like
  `shop_add_*`. A glossary row is left for whenever the source is at hand.
- **View `publisher_name`** (security_invoker): `出版社_id`, `name`, `kind`
  (`native` | `variant`), the UNION ALL of every `出版社.native_name` and every
  linked variant's name. An unlinked variant is absent, so it matches nothing.
- **Matching stays in Python** (`_publisher_matches(printed, name)`: a name
  contained in the printed 出版者 after `_norm`); the matching ids are a set, so
  two names of one 出版社 count once (spec "Two names of one 出版社"). The view
  does not expose the normalized form: Python normalizes, as today.

### D2. Link and suggestion side tables, and their functions

- **`publisher_variant_link`** (`variant_id` PK FK, `出版社_id NOT NULL` FK,
  indexed) and **`publisher_variant_suggestion`** (same shape): ADR-006 side
  tables. Linked and suggested are kept exclusive by the functions (no trigger;
  no role has DML on either).
- **`record_publisher_variant(name text, suggested integer DEFAULT NULL) RETURNS jsonb`**
  (worker only): inserts `ON CONFLICT ((publisher_name_key(name))) DO NOTHING`,
  reads the id back; when `suggested` is given, the variant is unlinked and it
  has no suggestion, inserts it. Returns `{id, recorded}`, `recorded` true when
  it wrote anything (a new variant or a new suggestion): the worker reports only
  those (D10).
- **`link_publisher_variant(variant_id integer, 出版社_id integer) RETURNS text`**
  (owner only): locks the variant; already linked to that 出版社 returns
  `linked` without writing; linked elsewhere is refused 55000 (spec "A linked
  variant stays linked"); otherwise inserts the link, deletes the suggestion,
  and queues every add kept as `unknown_publisher` naming the variant
  (`clear_kept(shop_add_id)`, D3, for each `shop_add_kept_variant` row). Errors:
  P0002 (no such variant), 23503 (no such 出版社).
- **`create_publisher_for_variant(variant_id integer, native_name text, english_name text) RETURNS text`**
  (owner only): trims both, refuses an empty one (22023); if a 出版社 has that
  `native_name`, links to it and creates none; else inserts
  the 出版社 (`country` default `jp`) and links. A variant already linked to
  a 出版社 of that native name returns `linked` without writing (a replay);
  linked elsewhere is 55000. Shares the link steps with `link_publisher_variant`
  through an internal `_link_variant(variant_id, 出版社_id)` (no grant).

### D3. A kept add names its variant

- **`shop_add_kept_variant`** (`shop_add_id` PK FK →
  `shop_add_kept(shop_add_id)`, `variant_id NOT NULL` FK, indexed): the same
  pattern as `shop_add_kept_publisher`, deleted with the kept row, global
  through the variant.
- **`keep_add` gains a sixth argument, `variant integer DEFAULT NULL`** (DROP
  and CREATE, as shop_add_found did); each keep replaces the add's
  `shop_add_kept_variant` row, or deletes it when NULL.
- **One helper deletes kept rows.** Every function that deletes a kept row now
  deletes its `shop_add_kept_variant` row first (the FK refuses otherwise).
  `clear_kept(shop_add_id integer)` (internal, no grant) deletes kept 出版社,
  kept variant and kept rows in that order; `retry_add`, `choose_add_publisher`,
  `withdraw_add` and `apply_add`'s not_found branch call it (CREATE OR REPLACE,
  same signatures, so grants stand).
- **`shop_add_state` gains, appended** (CREATE OR REPLACE VIEW can only append):
  `variant` (jsonb `{id, name, suggested: {出版社_id, native_name} | null}` from
  `shop_add_kept_variant`), `awaiting_ndl` (D6) and `work_choice` (jsonb, the
  pending separate-work or run choice, D5, so the card can show it).

### D4. The processor's order: the 出版社 can wait for the 著作

`describe` (`scripts/discover/adds.py`) becomes:

1. **出版社:** the owner's choice; else the names in `publisher_name` that
   `_publisher_matches` the record's 出版者, as a set of 出版社 ids. One: used.
   Several: kept `ambiguous`, `N publishers` (as today). None: the 出版社 is
   unknown for now.
2. **Edition marker:** with a run choice (D5) whose `edition_type` is the
   record's marker, use its 著作 and type; with none, or of another type, keep
   `ambiguous`, `edition <marker>` (as today).
3. **Spin-off subtitle:** with a separate-work choice, a new 著作 titled
   `<title proper> : <subtitle>` (spec "A separate work for a spin-off");
   otherwise keep (as today).
4. **著作:** separate-work choice: new (skip `_one_work`); run choice: the
   chosen 著作, its 巻次 the typed one, else the record's, else keep
   `ambiguous`, `no volume`; otherwise `_one_work` as today, and then **the
   match is confirmed (D16)** with step 1's 出版社 set: unconfirmed keeps
   `ambiguous`, `work unconfirmed`. When step 1 found no 出版社, the variant is
   still recorded, with no suggestion (the 著作 is in doubt). The same holds for
   every keep after step 1 that carries a printed 出版者 (an edition marker, a
   spin-off, no volume, several ISBN-less 体現形): the variant is recorded and
   the kept add names it, so the owner can link the name and a later pass can
   settle it.
5. **Unknown 出版社:** if the 著作 is an existing one (matched and confirmed,
   which with no 出版社 means confirmed by its label; or chosen), the 出版社 is
   that 著作's latest ja 体現形's, in `_LATEST`'s order (release date desc nulls
   last, 巻次 desc, id desc); the add proceeds and the variant is recorded with
   that 出版社 suggested (spec "An unknown 出版者 on a known work"). If
   the 著作 is new: keep `unknown_publisher` with the variant's id, the variant
   recorded with no suggestion (spec "An unknown 出版者 on a new work"). A run
   choice on a 著作 with no ja 体現形 has no 出版社 to lend, so with an unknown
   出版者 it is kept `unknown_publisher` too, and linking the variant settles it
   (the run choice outlives the kept row, D5).

**A spin-off printed as an edition** (「X 新装版 : 外伝」). Steps 2 and 3 each
keep it: a run choice passes the marker and the add is kept for the subtitle,
and the separate-work choice that follows deletes the run choice, so the add is
kept for the marker again. Make from the book is no exit: it is not offered for
either reason, and it would file a 新装版 as 単行本. So a separate-work choice
on a spin-off also passes the marker, and the new
著作's volume goes in the marker's run (`edition_type` is the marker, which
`apply_add` supports, D9).

`describe` stays read-only: it returns the volume plus an optional
`Variant(name, suggested)`, and `_Keep` gains a `variant` name. `_write` calls
`record_publisher_variant` in the same transaction before `apply_add` or
`keep_add`.

**#292 and step 5.** Step 5 files an unknown 出版者 under the matched 著作's
出版社, so a wrong title match would be filed and suggested there. D16 closes
that: with no 出版社, only the label can confirm the match, and an unconfirmed
match keeps the add before step 5 runs.

**`_existing_volume(conn, work_id, number, edition, edition_type)`** reads
the 巻
of that run (no longer only `単行本`) and returns a 巻次 (new 体現形), or
`("体現形", id)` when exactly one 体現形 of that 巻 and 版表示 has no ISBN (D8),
or keeps `ambiguous`, `volume exists without ISBN` when several have none.

**`due_adds`** joins the choice tables; `Add` gains `separate_work: bool` and
`run: RunChoice | None` (著作_id, edition_type, 巻次 | None).

### D5. Work choice: side tables and owner functions

- **`shop_add_separate_work`** (`shop_add_id` PK FK → shop_add).
- **`shop_add_run_choice`** (`shop_add_id` PK FK, `著作_id NOT NULL` FK indexed,
  `edition_type edition_type NOT NULL`,
  `CHECK (edition_type IN ('新装版','文庫版','完全版','愛蔵版'))`), and
  **`shop_add_run_volume`** (`shop_add_id` PK FK → `shop_add_run_choice`,
  `巻次 text NOT NULL CHECK (btrim(巻次) <> '')`): the optional typed 巻次, with
  no NULL (ADR-006).
- They outlive the kept row, like `shop_add_publisher_choice`: the processor
  reads them on the next pass.
- **`choose_add_separate_work(add_op_id uuid) RETURNS text`**: for an add kept
  `ambiguous` with detail `several works`, `no volume`, `work unconfirmed` or
  `spin-off: …`; inserts the row, deletes any run choice, `clear_kept`, returns
  `queued`. A queued add already having the row returns `queued` without
  writing; otherwise 55000; a reason/detail it doesn't apply to is 22023.
- **`file_add_under_run(add_op_id uuid, 著作_id integer, edition_type edition_type, 巻次 text DEFAULT NULL) RETURNS text`**:
  for an add kept `ambiguous` with detail `edition <type>`; `edition_type` must
  be that detail's type (22023); the 著作 must have a ja 表現形 (22023); upserts
  the run choice and run volume (deleting the volume when `巻次` is NULL),
  deletes any separate-work row, `clear_kept`, returns `queued`. Same-choice
  replay on a queued add writes nothing.
- **The detail strings are the worker's own** (`adds.py`). The functions read
  them through one SQL function,
  **`kept_add_offers(reason, detail) RETURNS text[]`** (`make`, `separate`,
  `run`, `link`, `choose`): the actions a kept add offers. Its COMMENT names
  `adds.py` as the strings' source, and a pytest checks each `_Keep` detail the
  worker raises against it (D12). The app reads the same list from
  `shop_add_state.offers` (appended), so card and server never disagree.

### D6. Awaiting NDL

- **`release_awaiting_ndl`** (`体現形_id` PK FK,
  `next_lookup_at timestamptz NOT NULL DEFAULT now()`, `created_at`,
  `modified_at`). Only `apply_add` (D7) inserts a row, and only the worker's
  functions change one; the owner has SELECT, so a DELETE as `authenticated`
  fails 42501 (spec "Only the processor confirms").
- **`note_release_unconfirmed(体現形_id) RETURNS void`** (worker): sets
  `next_lookup_at = now() + add_retry_interval()` (7 days), when NDL has no
  record or several (spec "Still not catalogued").
- **`confirm_release(体現形_id integer, found jsonb) RETURNS void`** (worker;
  `found` = `{release_date|null, 出版者|null, シリーズ_id|null}`): in one
  transaction fills `release_date` and `出版者` only where NULL; if the 体現形
  has a `体現形_シリーズ_未確認` row and `シリーズ_id` is given, inserts the
  `体現形_シリーズ` row and deletes the 未確認 row; records the ISBN as seen;
  deletes the mark. Never touches 巻, 巻次, 出版社 or the 著作.
- **The lookup** (`adds.confirm_releases(conn, client, report)`) runs in the add
  tick after `process`'s adds, with the same client, turn and budget (no new NDL
  client, ADR-012), at most `LIMIT` due marks, oldest `next_lookup_at` first,
  sharing `process`'s offline flag (after a stop, nothing is sent).
  `distinct_records` on the reply; with exactly one record: compute the シリーズ
  through `_series` on the 体現形's own 出版社, compare the record's volume
  (`_split`) with the 巻次 and its 出版者 with the 体現形's 出版社's names in
  `publisher_name`, call `confirm_release`, and report `release-confirmed`, plus
  `release-differs` with both values when either differs (spec "The owner's
  values stand"). `has_work` also counts due marks, so the tick runs for them.
- **Report kinds** (new, `report.Kind`): `RELEASE_CONFIRMED`, `RELEASE_DIFFERS`,
  `PUBLISHER_VARIANT` (D10).

### D7. Make from the book: one owner function over `apply_add`

`make_add_from_book(add_op_id uuid, 著作_id integer, 巻次 text, 出版社_id integer) RETURNS text`:

1. Lock the add by op id (P0002). `added` returns `added` without writing (spec
   "Making from the book twice"); withdrawn or queued is 55000; kept with
   `kept_add_offers` lacking `make` is 22023.
2. The ISBN must match `^9784` (22023, spec "A non-Japanese ISBN is not made
   from the book"); a 体現形 with the ISBN is refused 23505, named in the
   message, so the outbox lists it as needing attention (spec "Refused when
   sent"); 巻次 trimmed and NFKC-normalized, non-empty (22023); the 著作 must
   have a ja 表現形 (22023); the 出版社 must exist (23503 from the insert).
3. **An ISBN-less 体現形 is reused (Gate 2–3 answer a).** If the 著作's ja
   表現形 has a 単行本 巻 of that exact 巻次 whose 通常版 体現形 without an ISBN
   is exactly one, `clear_kept`, then `apply_add(add_id, volume)` with
   `{体現形_id, awaiting_ndl: true}`: D8's branch writes the ISBN onto it and
   settles the copies; the 体現形 keeps its 出版社, シリーズ and other fields,
   so the 出版社 argument does not change it. When the argument names another
   出版社 than the 体現形's own, the function logs a `publisher_differs` warning
   (D17) and goes on; it does not refuse. Several such 体現形: 22023, named in
   the message (the processor keeps the same case `ambiguous`, D4); the owner
   accepted that the add then needs attention (answer d). None: steps 4 and 5.
4. The シリーズ: the one シリーズ of the latest 単行本 体現形 of that 出版社
   under the 著作's ja 表現形 (`_LATEST`'s order), if that 体現形 has exactly
   one; else NULL (未確認). Only the 単行本 run is read, because the volume is
   a 単行本, and a 文庫 or 新装版 label must not land on it.
5. `clear_kept`, then `apply_add(add_id, volume)` with
   `{著作_id, 巻次, 出版社_id, 出版者: null, release_date: null, シリーズ_id, 版表示: '通常版', edition_type: '単行本', awaiting_ndl: true}`.
   `apply_add` runs as postgres inside this SECURITY DEFINER function, finds or
   creates the 単行本 巻 by exact
   巻次, creates the 体現形, and gives the copy (or the bought line), origin and
   `shop_add_added` as for any add (Gate 1 answer 4). With `awaiting_ndl` it
   inserts the `release_awaiting_ndl` row and does **not** record the ISBN as
   seen (`confirm_release` does).
6. Returns `added`. No NDL request: it is a database function.

Step 3 is the owner's answer a (2026-12-20): the book in hand is the volume the
catalogue already knows, so a second 体現形 would be a duplicate. The volume
then awaits NDL like any volume made from the book, and NDL fills only what is
empty (D6). The owner expects review to surface any issue with it.

### D8. The scanned ISBN onto a 体現形 known without one (`apply_add`)

A volume key `体現形_id` (from D4) selects a new branch in `apply_add`, between
step 2 (the ISBN is on a 体現形) and step 3 (a new 体現形):

- lock the 体現形, check its ISBN is NULL (else 22023), set it (the
  `isbn_normalize` trigger runs);
- **bought add:** its line takes a copy as step 2's bought branch does (lowest
  buyable, not in cart, no line; else a new copy), status `duplicate` when a
  copy is owned in the wider sense below, else `purchased`; a `want` copy thus
  becomes `purchased` on the line (spec "A bought add of a wanted volume");
- **not bought, a copy owned** (`is_owned(status) OR status = 'duplicate'`): a
  new `duplicate` copy, with origin;
- **not bought, none owned:** the lowest-numbered copy, unchanged, or a new copy
  with the add's status when there is none;
- record the ISBN as seen, insert `shop_add_added`. The 体現形 keeps its own
  origin (`v_new_release` false). With `awaiting_ndl` (from make-from-book, D7
  step 3) it inserts the `release_awaiting_ndl` row instead of recording the
  ISBN as seen, as D7's own path does.

The wider owned set is used in the existing bought branch too, so a
duplicate-only 体現形 also makes a bought copy `duplicate`. This changes the
existing bought branch for one case (a 体現形 whose only owned copy is
`duplicate`); reading (d) is that case, and a pgTAP case pins it. A `duplicate`
copy on a later line of the same purchase does not count: two copies bought at
once are not "already owned", so the earlier line stays `purchased` (310, "Two
bought adds of one ISBN").

### D9. Edition types through `apply_add`

`apply_add`'s volume gains `edition_type` (default `単行本`), used for its
`edition_run` insert and 巻 lookup/insert. Signature unchanged (CREATE OR
REPLACE; grants stand). The processor sets it from a run choice (D4); a new run
is made by the existing `INSERT … edition_run ON CONFLICT DO NOTHING` (spec "A
new edition run").

### D10. Discovery: classify through the names, record variants

- `Run` gains `publisher_names: tuple[str, ...]` (every name in `publisher_name`
  of the run's 出版社); `load_runs` reads them. `publisher_name` stays for the
  search locator.
- `classify(record, runs, known, seen, names)` stays pure; `names` is the view
  as `[(出版社_id, name)]`. It first keeps the runs whose title matches; of
  those, the runs whose `publisher_names` match are "matched" as before. When
  none match and some title-matched run exists: if the record's 出版者 matches
  any name in the view, `unmatched` (another publisher, no variant; spec
  "Another publisher's record is ignored"); if it matches none, a new outcome
  kind `variant`, with the 出版者 and a suggestion (the 出版社 when every
  title-matched run has the same `publisher_id`, else none).
- `harvest.handle` for `variant`: `record_publisher_variant`, one
  `PUBLISHER_VARIANT` report line when `recorded`; creates nothing; does not
  record the ISBN as seen (spec "An unknown 出版者 is recorded"). The tally
  gains `variants`.
- The followed-series search passes the record's 出版者 unchanged; its locator
  still names the native name (`search.py`). A known limit: NDL's `publisher=`
  filter on 角川書店 may not return records printed ＫＡＤＯＫＡＷＡ; the
  harvest still sees them. Filed as #381 (post-trip).

### D11. Synced data for the forms

- **View `shop_work`** (security_invoker), one row per 著作 with a ja 表現形:
  `著作_id`, `title`, `読み`, `followed` (`is_followed(w)`),
  `latest_volume_designation`, `出版社_id`, `シリーズ_id` (from the latest
  ja 体現形 in `_LATEST`'s order; NULL when none), `edition_types text[]`
  (the 表現形's `edition_run` types).
- **View `shop_publisher_variant`** (security_invoker), one row per unlinked
  variant: `id`, `name`, `suggested_publisher_id`, `suggested_name`. The variant
  list's source; a linked variant is absent (spec "A linked variant SHALL NOT be
  listed").
- Both join `SNAPSHOT_SOURCES` (`order: "著作_id"`, `"id"`).
- **Size,** by the real catalogue (about 1,000 著作): a row is about 250–300
  bytes as JSON (a title of about 20 kana/kanji at 3 bytes, a reading of about
  30, ids, a short array), so about 300 KB raw, about 60–80 KB gzipped, in one
  or two 1,000-row pages. Variants: tens of rows. Both well within what the
  snapshot already holds (`shop_copy` has 3,000 rows).

### D12. The app

- **Card actions** (`ownerNodes`, `app/shop/adds.js`) come from the add's
  `offers` (D5), no client-side reason logic. Each is drawn in the existing rows
  (choices primary; retry and withdraw in `.actions`):
  - `link` (unknown_publisher): the variant's name; a primary 「〇〇にリンク」
    when it suggests one; 「出版社を選ぶ」 opens the 出版社 picker (the synced
    出版社, searchable) with 「新しい出版社」: native name prefilled from the
    variant, English name, both required;
    - `make` (9784…, not_found or the five ambiguous details, `work unconfirmed`
      among them): 「本から作成」 opens the form;
  - `separate`: 「別の作品」, one tap;
  - `run`: 「版に追加」 opens the 著作 picker; once a 著作 is chosen, it reads
    「既存の〇〇に追加」 or 「〇〇を新しく始める」 from the 著作's
    `edition_types`, with an optional 巻次.
- **The forms** are one `<dialog id="settle-add">` with a mode per action: 著作
  picker (followed 著作 first, by title; then a substring search on `title` and
  `読み` after NFKC and white-space folding, over `shop_work`), 巻次 field,
  出版社 picker, new-出版社 fields. Choosing a 著作 prefills the 出版社 with its
  `出版社_id`. An empty 巻次 blocks submit with 「巻次が必要です」 (spec "No
  巻次, no request"). All from the snapshot, offline.
- **The variant list:** unlinked variants no kept add names are listed in their
  own section, `#variants`, just above the kept adds' `#adds` (built so, Task 8:
  the existing stack tests read `#adds ul` and count `#adds li`, which a second
  list inside `#adds` would have changed), with the suggested link as one tap,
  plus the picker and create form; `needsOwner`'s count adds them (spec "Counted
  with the kept adds"). A variant a kept add names is shown on that card only.
- **Outbox kinds** (new), each with a `replayRpc` and a SETTLED rule: `add_make`
  → `make_add_from_book` (settled: the add's row is `added`), `add_separate` →
  `choose_add_separate_work` and `add_run` → `file_add_under_run` (settled: the
  add left kept), `variant_link` → `link_publisher_variant` and `variant_create`
  → `create_publisher_for_variant` (settled: the variant is absent from
  `shop_publisher_variant`). `knownAdds` shows a queued
  `add_make`/`add_separate`/`add_run` as the add's `action`; a queued
  `variant_*` marks the variant (and every add naming it) as waiting. Refusals
  (22023, 23505, 55000, P0002) go to `attention` through the existing
  `DATA_ERROR` rule, labelled with the add or the variant name; `DATA_ERROR`
  already covers them.
- An added add with `awaiting_ndl` reads 「NDL未確認」 (spec "Awaiting NDL
  shown").
- Labels in `i18n.js` (both languages); `sw.js`'s cache version bumped.

### D13. Backfill (add 11)

In the migration: for each add kept `unknown_publisher`, the printed name is
`coalesce(shop_add_found.出版者, shop_add_kept.detail)` (today's worker puts the
printed 出版者 in the detail; the found row holds it from shop-adds-polish on);
insert the variant (`ON CONFLICT ((publisher_name_key(name))) DO NOTHING`),
unlinked, no suggestion, and the `shop_add_kept_variant` row. Nothing is linked
or seeded. On euterpe this gives add 11 the variant ＫＡＤＯＫＡＷＡ. A pgTAP
case runs the same statement on a fixture kept add.

### D14. Grants

Following `20261220000100_settle_kept_adds.sql`'s closing block:

- New tables: `REVOKE ALL … FROM anon, authenticated, discovery_worker`, then
  `GRANT SELECT … TO authenticated, discovery_worker`. No role has DML on them;
  writes go only through functions.
- 出版社: unchanged. `authenticated` keeps its default DML (the owner may
  already edit 出版社 in Studio); the worker has no INSERT on it, and the spec's
  "The worker cannot link or create" is pinned for both paths (functions and a
  direct INSERT).
- Worker functions (`record_publisher_variant`, `note_release_unconfirmed`,
  `confirm_release`, the new `keep_add`): revoked from PUBLIC, anon,
  authenticated, service_role; granted to `discovery_worker`.
- Owner functions (`link_publisher_variant`, `create_publisher_for_variant`,
  `make_add_from_book`, `choose_add_separate_work`, `file_add_under_run`):
  revoked from PUBLIC, anon, discovery_worker, service_role; granted to
  `authenticated`.
- Internal (`clear_kept`, `_link_variant`): revoked from everyone.
  `publisher_name_key` and `kept_add_offers`: granted to authenticated,
  discovery_worker and service_role, like `add_retry_interval`.
- The new views are security_invoker, so their readers need the underlying
  grants.
- All functions are SECURITY DEFINER, owned by postgres,
  `search_path = public, pg_temp`. The writing roles default to SERIALIZABLE
  (ADR-007); the app's `withRetry` retries 40001.
- No RLS: the shop_add tables use grants, not RLS, and the new tables follow
  them.

### D15. Idempotent replays

Each owner function is keyed by the add's op id (or the variant id), and a
repeat of the same request writes nothing: `make_add_from_book` (added returns
`added`), `link_publisher_variant` and `create_publisher_for_variant` (same link
returns `linked`), `choose_add_separate_work` and `file_add_under_run` (queued
with the same choice returns `queued`). This matches settle-kept-adds D6. The
outbox entry's own `op_id` is not passed to the server: as for `retry_add`, the
state is the idempotency key, so a lost response replays harmlessly.

### D16. A title match is confirmed (#292)

**The rule** (spec "A title match is confirmed by the label or the 出版社").
After `_one_work` returns one 著作 (its title rules unchanged), and when the
owner chose no 著作, `_confirmed(conn, work_id, c, publisher_ids)` reads two
signals against the 著作's ja 体現形. Each signal agrees, disagrees or is
unknown.

- **Label.** `c.series_title` after `_norm`:
  - agrees when it equals the name of a シリーズ joined to one of those 体現形
    through `体現形_シリーズ`;
  - disagrees when it equals the name of some シリーズ in the catalogue, of any
    出版社, but of none of those;
  - is unknown when the record has no label, or its label is no シリーズ.

  The disagreement needs a known シリーズ because a spelling the catalogue
  doesn't hold proves nothing: #238 notes that シリーズ names are spine-logo
  spellings, which may not be NDL's.

- **出版社.** The set from D4 step 1 (the owner's chosen 出版社, or the ids the
  record's 出版者 matches through `publisher_name`):
  - agrees when one of those 体現形 has one of its ids;
  - disagrees when the set is not empty and none has any;
  - is unknown when the set is empty (the unknown-出版者 path).

The match stands when one signal agrees and neither disagrees. `_confirmed`
returns which signals agreed (`label`, `出版社` or `both`), or nothing. When the
出版社 agreed and the label is unknown (the record has no label, or its label is
no シリーズ), the match is confirmed **by the 出版社 alone**, and D17's warning
is raised. Otherwise `describe` raises `_Keep("ambiguous", "work unconfirmed")`,
with the variant when step 1 found no 出版社. One query reads both signals:
the 著作's ja 体現形 with their `出版社_id` and シリーズ names. A second reads
the set of every シリーズ name.

**The 薬屋のひとりごと case.** The manga 著作 has
a スクウェア・エニックス volume in ビッグガンガンコミックス. The light novel's
record is labelled ヒーロー文庫 and printed 主婦の友社.

- With 主婦の友社 a known 出版社, the 出版社 signal disagrees.
- With 主婦の友社 unknown, nothing agrees.

Either way the add is kept. **The KADOKAWA case:** a novel and a manga of one
出版社 (105), labelled 角川スニーカー文庫 and カドコミ. The 出版社 agrees, but
the label disagrees, so the add is kept.

**What is used, and why.** Both signals are fields the code already parses:
`Candidate.series_title` (`dcndl:seriesTitle`) and `Candidate.publisher` (every
`dc:publisher`). Both are in the stored live replies:

- seriesTitle is in the forthcoming, JPRO-sourced record ダンダダン 27
  (ジャンプコミックス, `tests/load/fixtures/ndl/dandadan-shueisha.xml`), in the
  JPRO OAI fixture, and in the manga isbn= fixtures (YKコミックス,
  マーガレットコミックス);
- it is in 21 of the 25 records of `kusuriya-lightnovel.xml` (ヒーロー文庫, Ray
  Books). It is missing from 「薬屋のひとりごと [1]」 and from the forthcoming
  「小説 薬屋のひとりごと 亡妃の秘宝」.

**Not used:**

- **Creators.** `Candidate.creators` is `dc:creator`, names with no role.
  - An adaptation's 原作者 is the novel's author (日向夏 on both), so a name
    agrees falsely.
  - The role is only in `<author>` (責任表示). Pre-publication records give the
    generic 「著・文・その他」 there (ダンダダン 27, 小説 薬屋), which cannot
    tell 原作 from 著.
  - Adds write no credits (#377), so add-made 著作 have none to compare with.
- **NDC.** It is not parsed. It is missing from the forthcoming records above
  and from every JPRO OAI record, which are exactly the trip's new releases. The
  catalogue also holds no NDC or form per 著作 to compare with.

**Costs, said plainly:**

- A known-work add whose 著作 has no ja 体現形 is now kept. A 著作 the processor
  makes always has one, so this is a 著作 made by hand or loaded without
  volumes.
- A series that moved 出版社 (移籍) with no shared label is kept. The owner
  settles it with 本から作成 under the right 著作 (D7).
- Residual risk: a same-出版社 novel and manga where neither record nor
  catalogue has a label still match on the 出版社 alone. This is the owner's
  スーパーカブ case (light novel and manga are both KADOKAWA), and it is not
  closed here: the match stands, and **logs a warning** (D17, answer f). Better
  signals are #384.

**To verify live** (each fails safe, keeping the add, if wrong):

- that a manga adaptation's isbn= record carries its コミックス label (no stored
  reply has the 薬屋 manga);
- how often the real catalogue's シリーズ names equal NDL's seriesTitle (#238).

**Outside the processor:** `series.classify` (discovery) is unchanged. It
already requires the run's 出版社 as well as the title.

### D17. Warnings the owner can see

Two cases settle an add and still deserve a look: a reused 体現形 whose 出版社
disagrees with the form's (D7 step 3), and a title match the 出版社 alone
confirmed (D16). Neither is a refusal, so neither is in the needs-attention list
(that holds what the owner must act on). The paths differ: the first is raised
inside a SECURITY DEFINER function, which writes no CSV; the second in the
worker, which does. **One side table serves both, and the card shows it.**

- **`shop_add_warning`** (`shop_add_id` FK → `shop_add`,
  `kind text NOT NULL CHECK (kind IN ('publisher_differs', 'publisher_only_match'))`,
  `detail text NOT NULL CHECK (btrim(detail) <> '')`, `created_at`;
  `PRIMARY KEY (shop_add_id, kind)`). An ADR-006 side table: it outlives the
  kept row, nobody has DML (the owner and `service_role` only SELECT), and it is
  never deleted, since the add is settled.
- **Writers, both `ON CONFLICT DO NOTHING`, so a replay writes nothing:**
  - `_warn_add(shop_add_id, kind, detail)` (internal, no grant), called by
    `make_add_from_book` step 3 with the form's and the 体現形's 出版社 native
    names in `detail`;
  - **`record_add_warning(shop_add_id integer, kind text, detail text) RETURNS void`**
    (worker only; revoked from the owner), which accepts only
    `publisher_only_match` (22023 otherwise), called by `_write` in the same
    transaction as `apply_add`, with the 出版社 and the record's 出版者 in
    `detail`. Only an `added` add gets one.
- **The worker also reports it.** `report.Kind.ADD_WARNING` (the same CSV as
  `release-differs`, D6) gets one line per warning the worker raises, with the
  add's ISBN and `detail`. This costs one enum member and one call, and it is
  how the worker's own run reads. It is not the owner's channel, because the
  owner does not open the CSV; the card is.
- **The owner sees it on the add's card.** `shop_add_state` gains `warnings`
  (jsonb array of `{kind, detail}`, appended), so it is in the snapshot and
  works offline. The card of an added add with a warning draws a 「注意」 line
  per warning, in the existing detail row beside 「NDL未確認」. A warning does
  not count in `needsOwner`.
- **Rejected:** the report CSV alone (the function path has none, and the owner
  does not read it); a log line (not seen); the needs-attention list (nothing to
  act on, so it would be noise); a column on `shop_add` (a deployed table, and
  one add could need two warnings).

## The migration, and its order

- **One file:** `supabase/migrations/20261221000600_kept_add_actions.sql`. #370
  (purchase-transaction-number, merged) added
  `20261221000400_purchase_transaction_number.sql`, main's latest; #344
  (discount-plan fees, pre-trip, not yet proposed) comes before this change on
  the board and is left `000500`. At implementation the number is one after
  main's latest; rename if #344 took another.
- **No object overlap with #370's migration** (now on main): it touches `購入`,
  `record_purchase`, `clean_printed_number`, `discount_program_member_number`
  and `save_discount_program`; this change touches none of them. The files both
  change (`manga.sql`, `app/shop/cache.js`, `i18n.js`, `index.html`, `sw.js`,
  `app.js`, `deploy/README.md`, `tests/deploy/test_shop_stack.py`) no longer
  conflict: #370 is on main, and the implementation workspace starts from main.
- **deploy/README step:** main's latest is step 24 (#283, "Amazon covers"). This
  change adds **step 25, "Kept-add actions"**: three read-only pre-checks of the
  adds kept as "unknown publisher" (review 1), `deploy:migrate` (dry run first),
  a check that add 11 lists ＫＡＤＯＫＡＷＡ, `deploy:sync` (which runs
  `deploy:stage-apps`), the worker rebuild (step 12) before the owner links or
  settles anything, a check for unknown-publisher adds left without a variant,
  and the owner's checks on the phone: add 11 linked to 角川書店, add 10 made
  from the book.

## Open findings on the touched files (workflow rule 6)

Searched 2026-12-20 (`gh issue list --state open --search "<file> in:body"` for
`adds.py`, `series.py`, `harvest.py`, `apply_add`, `keep_add`,
`choose_add_publisher`, `adds.js`, `cache.js`, `sync.js`, `shop_add_state`, and
"kept add"):

| Issue | What                                                       | Here                                                                                            |
| ----- | ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| #292  | a same-titled work matches the wrong 著作 (`adds.py`)      | **fixed here** (D16, Gate 2–3 answer c): D4's unknown-出版者 path depends on it                 |
| #366  | English editions; non-Japanese ISBNs out of NDL lookups    | **left open**: make-from-book refuses non-978-4, the boundary #366 will use                     |
| #254  | in-person NDL priority; add passes queue (`adds.py`)       | **left open**: D6's lookups take the add tick's existing turns, so nothing new to queue         |
| #240  | edition-marker checks match inside words, miss glued forms | **left open**: D4 reuses `_strip_marker`; no new marker parsing                                 |
| #362  | flaky `test_kept_adds_ask_for_owner` (cover box None)      | **left open**: the new stack test is separate; it must not lean on the cover box (Task 9 note)  |
| #350  | check on the phone: a kept add shows its found record      | **left open**: an owner check, unaffected                                                       |
| #335  | shop polish pass (wrapping, long labels)                   | **left open**: the new labels follow its rules (short, no mid-word wraps); checked in the stack |

Only #292 is fixed here.

## Left to the builder

- Exact Japanese and English label wording (short; #335).
- Whether the 著作 picker is a list or a `<datalist>`.

- Ordering due marks within the add tick's `LIMIT` (adds first, then marks).

## Testing

pgTAP (a new `supabase/tests/370_kept_add_actions.test.sql`, plus harness lists
if a check names the new tables), pytest (`tests/discover/test_adds.py`, whose
#292 test reuses the stored live reply
`tests/load/fixtures/ndl/kusuriya-lightnovel.xml`, so no NDL request is needed;
`test_series.py`, `test_harvest.py` one case, and a new
`tests/discover/test_offers.py` for the detail strings against
`kept_add_offers`), bun (a new `tests/app/test_shop_adds.py` running `adds.js`'s
pure parts under bun, as `test_shop_cache.py` does: offers → buttons, the 著作
search, the variant count), and stack (two WebKit tests in
`tests/deploy/test_shop_stack.py`, one per flow cluster, to keep the stack's
cost down; `~/.claude/rules/tests-carry-their-weight.md`). The scenario → test
map is in `plan.md`.
