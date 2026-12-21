# Design: kept-add-new-work

Change issue: #403. Light path: this design and `tasks.md` go to the owner with
the proposal and spec deltas, so Gates 1–3 are one approval, and there is no
`plan.md`. The owner approved all six recommendations on 2026-12-21 (proposal,
"Decided at Gates 1–3"); each decision below cites its answer. Motivation and
scope: `proposal.md`. Requirements: the two spec deltas.

## Context

- `kept-add-actions` (#309, migration `20261221000800_kept_add_actions.sql`,
  deployed as README step 25) gave a kept add these actions: `make`
  (`make_add_from_book`, under an **existing** 著作, settled at once in SQL),
  `separate` (`choose_add_separate_work`, queued; the processor makes a new
  著作 from the record), `run`, `link` and `choose`. Which ones a kept add
  offers is decided by `kept_add_offers(reason, detail)`, and `shop_add_state`
  drops `make` for an ISBN not beginning 9784.
- The processor's new-著作 path (`scripts/discover/adds.py`, the end of
  `_describe`) titles the 著作 with `_split`'s title. It forms the access points
  `<creator_name(first creator)>. <title>` and `<that>. 日本語` through
  `access_points.assign` against the taken values, which adds the " (2)"
  qualifier. It takes the 読み from `title_reading` when that is katakana only,
  and the 巻次 from `_split` (or "1"). It hands all of this to `apply_add`,
  which creates the 著作, 表現形, 巻, 体現形 and copy in one transaction.
  `_split` raises `volume unclear` for a glued number with no `dcndl:volume`.
- The 出版社 comes from `_publishers`: `publisher_names.matching_publishers`
  over the `publisher_name` view (native names plus linked variants), or the
  owner's choice among several.
- `shop_add_found` keeps the one record a keep read
  (`{title, creators, 出版者}`), and the snapshot carries it to the card
  (`found`).
- The add tick runs about once a minute between daily runs (`schedule.py`,
  `every=60`) and takes its NDL turn through the lock (ADR-012).

## Goals / Non-Goals

**Goals:** add 11 and its kind settle from the card in two taps (本から作成 →
「新しい著作」 → 送信), offline-safe, and the 著作 made this way is
indistinguishable from one the worker made.

**Non-goals:** see the proposal. Design-level non-goals: no SQL port of the
access-point, creator-name, reading or 出版社-matching rules, and no change to
`_split`, `_read_title` or `make_add_from_book`.

## Decisions

### D1. The worker builds the 著作, from a queued choice

Decided (owner, 2026-12-21, answer 3): settling on the worker's next pass is
acceptable.

The app records the owner's title and 巻次 as a **choice** (a side table,
written by an owner function). The processor settles the add on its next pass by
reading the record again and running its existing new-著作 path, with the
choice's title and 巻次 in place of `_split`'s.

_Why:_

- **One implementation of "a new 著作".** The access points
  (`access_points.assign` with its qualifier loop), `creator_name`'s date
  stripping, the katakana check on the reading, `_series`, `_release_date` and
  the 出版社 match through `publisher_name` all exist only in Python. Building
  the 著作 in SQL would port each, and the two copies would drift. The owner
  asked that a 著作 made in the app look like the worker's, and sharing the code
  is the only way to guarantee that.
- **It is the existing pattern.** 別の著作 and 版に追加 already queue a choice
  that the processor reads (kept-add-actions D5; Gate 2 confirmation (a): the
  record exists, so one request fills everything).
- **The record is complete.** The release date, シリーズ and 出版者 come from
  NDL, with no awaiting-NDL mark and no weekly lookup.
- **The 出版社 needs no form field.** "Under the add's 出版社, the linked
  variant's" is exactly what `_publishers` already computes. An unknown one
  keeps the add as "unknown publisher" naming its variant, which the owner links
  as today.

_Cost:_ one NDL request per choice, in the add tick's existing turn and budget,
and about a minute's wait online before the copy is owned. Offline, both
approaches wait for the outbox anyway.

_Rejected:_

- **An SQL owner function that creates the 著作 at once** (a
  `make_add_from_book` sibling calling `apply_add` with `title`, `著作_ap` and
  `表現形_ap`). It settles immediately, and it could serve `not_found` (#373).
  It was rejected because it needs SQL copies of the access-point, creator and
  出版社-matching rules, and a volume that awaits NDL for what the record
  already says. For `not_found` it would also make access points without a
  creator, unlike the worker's.
- **The worker computing the split and storing it as the prefill.** It keeps the
  prefill in Python, but add 11 is already kept and would need a retry to get
  one. The prefill is only a suggestion the owner confirms, so a small JS split
  is enough (D5).

### D2. Which keeps offer `new`

Decided (owner, 2026-12-21, answers 1 and 2): all four keeps below offer it, and
`not_found` does not (#373 stays open).

`kept_add_offers` gains `new` (after `separate`, before `run`) for `ambiguous`
with `volume unclear`, `several works`, `no volume` or `work unconfirmed`.
`shop_add_state.offers` drops `new` for an ISBN not beginning 9784, as it does
`make`.

- Each of these keeps is raised after reading **one** record, so the processor
  can read it again and act on the choice.
- **Not `N records`:** the processor can't tell which record the choice meant.
  `make` (an existing 著作) still serves it.
- **Not `not_found`:** there is no record to build from (#373, left open).
- **Not edition markers or `spin-off: …`:** 版に追加 and 別の著作 cover them,
  and a typed title would bypass the spin-off titling rule.

The app shows 「新しい著作」 inside the 本から作成 form, not as its own card
button. The card's 本から作成 button appears when `offers` has `make` **or**
`new`. In practice every `new` keep also offers `make`.

### D3. Schema

New migration, one number after main's latest:

- **`shop_add_new_work`**:
  `shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT`,
  `title text NOT NULL CHECK (title ~ '\S')`,
  `巻次 text NOT NULL CHECK (巻次 ~ '\S')`, `created_at`, `modified_at` and the
  trigger. `FD: shop_add_id -> title, 巻次`. It outlives the kept row, like
  `shop_add_separate_work` (ADR-006 §3). It is a table of its own, not a child
  of `shop_add_separate_work`: a child row would make `file_add_under_run`'s
  delete of the separate-work row fail under RESTRICT, and the two choices
  differ in what they carry.
- **`choose_add_new_work(add_op_id uuid, title text, 巻次 text) RETURNS text`**,
  SECURITY DEFINER, `search_path = public, pg_temp`, for `authenticated` only.
  Its shape is `choose_add_separate_work`'s:
  - P0002 when there is no such add;
  - when the add is not kept: `queued` if it is queued with the **same** title
    and 巻次 (no write), else 55000;
  - 22023 when `kept_add_offers` lacks `new`, or the ISBN doesn't begin 9784;
  - the title is trimmed but **not** NFKC-normalized (controller's ruling,
    review M3), so a 著作 made here keeps the record's widths as a worker-made
    one does, which was the reason for the owner's answer 3; the
    巻次 is NFKC-normalized and trimmed; either one blank (the title judged
    after NFKC, so 「　」 is blank) is 22023;
  - then upsert the row, delete any `shop_add_separate_work`,
    `shop_add_run_volume` and `shop_add_run_choice` row, `clear_kept`, and
    return `queued`.
- **`choose_add_separate_work` and `file_add_under_run`** are replaced (CREATE
  OR REPLACE, same signatures) so each also deletes `shop_add_new_work`. This is
  one line each, with the bodies copied from 000800.
- **`kept_add_offers`** is replaced with the `new` row. Its COMMENT names the
  new offer.
- **`shop_add_state`** is replaced: `work_choice` gains
  `{kind: 'new', title, 巻次}` (first in the coalesce: at most one choice
  exists), and the `offers` filter becomes
  `o.offer NOT IN ('make', 'new') OR a.isbn LIKE '9784%'`. There is no new
  column, so the app's snapshot shape is unchanged.
- **Grants** follow 000800's D14: the table gets REVOKE ALL, then SELECT to
  `authenticated` and `discovery_worker`. The function is revoked from PUBLIC,
  anon, `discovery_worker` and `service_role`, and granted to `authenticated`.
- `COMMENT ON` each new object, citing this change's design.

### D4. The processor

- `Add` gains `new_work: NewWork | None` (`title`, `volume`), and `_DUE` joins
  `shop_add_new_work`.
- In `_describe`, a new-work choice acts as a separate-work choice: it skips
  `_one_work`, and a spin-off subtitle doesn't keep the add. Edition markers
  still keep the add (`edition <type>`), as for any separate work without a
  marked spin-off. A queued add can't have both choices, since D3 deletes the
  other one.
- On the new-著作 path, with a choice:
  - `title` is the choice's;
  - `number` is `bare_volume(choice.volume)`;
  - `unclear` is ignored, and a spin-off title is not appended. The owner's
    title stands.
  - The access points, `_series`, the release date and the 出版社 are computed
    as now.
- **The reading.** `title_reading` is used only when it fits the owner's title:
  the record's title proper (`_read_title(...).proper` or `.full`) equals the
  owner's title under `_norm`. A trailing number in the reading is then stripped
  (the same `_TRAILING_VOLUME` shape, white space allowed), and the existing
  katakana check applies. Otherwise the 読み is NULL. For add 11, a reading such
  as 「クダギツネ ノ モナカ 2」 (shape assumed; the live record is not fetched)
  becomes 「クダギツネ ノ モナカ」. A NULL 読み is allowed.
  - _Why not keep today's rule unchanged?_ A reading that ends in a digit fails
    the katakana check, so the glued case, the very case this change exists for,
    would always lose its reading.
- No other path changes. `test_offers.py` keeps checking the detail strings
  against `kept_add_offers`.

### D5. The app

- **Prefill** (`adds.js`, a pure `newWorkPrefill(found)`): the record title as
  published, widths kept (the owner's title is not NFKC-normalized, D3), then
  - drop an edition marker, as `_strip_marker` does: leading, trailing, or a
    whole token before a volume number (「X 新版 2」);
  - cut at the ISBD separator (`\s[:=]\s`), which drops the subtitle, as the
    worker's new-著作 title does;
  - split a trailing number with `_TRAILING_VOLUME`'s shape (`第`, brackets or
    white space allowed before it, `巻` after, decimals allowed).
  - **Glued numbers are split here.** That is the point: the owner confirms what
    the worker would not guess.
  - The result is `{title, volume}`, with `volume` `""` when there is no number.
    With no `found`, both are empty.
  - JS `\d` is ASCII only, so the number is matched in either width
    (`[0-9０-９]`) and NFKC-normalized by `normalizeVolume`.
- **The form.** In `make` mode, when the add's `offers` has `new`, the 著作
  list starts with a 「新しい著作」 button. Choosing it switches the form to
  mode `new`, which:
  - shows a title field (`.settle-new-title`, label 「タイトル」/"Title")
    prefilled from `newWorkPrefill`, and the 巻次 prefilled;
  - hides the 出版社 picker;
  - is left by choosing a listed 著作, which returns to `make`.

  `openSettle`'s request gains `found` and `offers`.

- **`settleProblem`** handles mode `new`: a blank title gives `titleNeeded`
  (「タイトルが必要です」/"A title is needed"), and a blank 巻次 gives
  `volumeNeeded`.
- **The outbox:**
  - `chooseNewWork(addOpId, title, volume, label)` queues kind `add_new`, with
    payload `{add_op_id, title, 巻次}`;
  - `sync.js` gains `add_new: replayRpc("choose_add_new_work")`, settled by
    `addLeftKept`, like `add_separate`;
  - `ACTIONS.add_new = "new"`, so the card shows the action waiting.

  Refusals go to attention through the existing `DATA_ERROR` rule.

- **#394 (D6):** `normalizeVolume` reduces a bare number. After NFKC and trim, a
  full match of `^第?[(\[]?(\d+)[)\]]?巻?$` becomes the digits without leading
  zeros ("0" for all zeros), which is `bare_volume`'s rule. Any other value is
  returned as is. `makeFromBook`, `fileUnderRun` and `chooseNewWork` already
  call it. White space inside the number's form (「第 2 巻」, ASCII or
  full-width) is dropped first, as `bare_volume`'s `_norm` does.
- **Wording** (`i18n.js`, ja only; owner, 2026-12-21, answers 5 and 6):
  - `separateWork` becomes 「別の著作」, and `confirmSeparate` becomes
    「別の著作として追加しますか？」;
  - `workSearch` becomes 「著作を検索」, and `workNeeded` becomes
    「著作を選んでください」;
  - new keys: `newWork` (「新しい著作」/"New work"), `title`
    (「タイトル」/"Title") and `titleNeeded`.

  The comment above `ownerActions` that names 別の作品 is updated too.

- `index.html` gets the title field. `sw.js`'s cache version is bumped.

### D6. #394 is fixed in the form

Decided (owner, 2026-12-21, answer 4): the form only.

#394 offers two fixes: compare bare forms in SQL, or "reject anything but a bare
number in the form". **Chosen:** the form reduces 「02」, 「第2巻」 and
「(2)」 to 「2」 and sends other forms as typed. This is one pure function plus
bun cases. It also covers the new 著作's 巻次, which the worker reduces again
with `bare_volume`.

_Rejected:_ replacing `make_add_from_book` (about 150 lines copied into the new
migration) to compare by a SQL port of `bare_volume`. It would catch a direct
RPC call too. But only the owner's app calls it, and a second port of the volume
rule is the drift D1 avoids.

## Open findings on the touched files (workflow rule 6)

Searched 2026-12-21
(`gh issue list --state open --search "<term> in:title,body"` for `adds.py`,
`adds.js`, `i18n.js`, `sync.js`, `index.html`, `sw.js`, `deploy/README`,
`shop_add_state`, `kept_add_offers`, `make_add_from_book`,
`choose_add_separate_work`, `file_add_under_run`, `_describe`, `_read_title`,
`access_point`, `volume unclear`, `本から作成`, `別の作品`, "separate work",
"kept add", `test_adds`, `test_shop_stack`). The `_split` search matched the
word "split" in old loader issues, none of which is about `adds.py`.

| Issue | What                                                          | Here                                                                                                                                |
| ----- | ------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| #394  | `make_add_from_book`: a typed 「02」 makes a second 巻        | **fixed here** (D6, in the form)                                                                                                    |
| #373  | a new 著作 typed by hand when NDL has no record               | **left open**: needs the SQL path D1 rejects; `not_found` keeps its weekly retry                                                    |
| #399  | warning and refusal text in English in the ja UI (`sync.js`)  | **left open**: a separate mapping of server text; this change's refusals use the existing path and add no new server sentence shown |
| #396  | `keep_add` can name a variant the owner just linked           | **left open**: a race in `keep_add`, which this change doesn't touch; its cost is one extra pass                                    |
| #398  | `apply_add`: a duplicate copy isn't owned for an unbought add | **left open**: `apply_add` is not changed here                                                                                      |
| #366  | English editions; non-Japanese ISBNs out of NDL (`adds.py`)   | **left open**: `new` is limited to 9784 like `make`                                                                                 |
| #254  | in-person NDL priority; add passes queue (`adds.py`)          | **left open**: no new NDL client or turn                                                                                            |
| #240  | edition-marker checks (`_strip_marker`)                       | **left open**: the prefill doesn't depend on it (D5)                                                                                |
| #377  | creators from NDL                                             | **left open**: non-goal                                                                                                             |
| #379  | kept-add actions on the triage page                           | **left open**: the shop only                                                                                                        |
| #391  | sync-lock follow-ups (`sync.js`, `test_shop_stack.py`)        | **left open**: unrelated lines                                                                                                      |
| #362  | flaky `test_kept_adds_ask_for_owner` (cover box)              | **left open**: the new stack steps must not read the cover box                                                                      |
| #295  | flaky `test_cart_undo_restores_status`                        | **left open**: unrelated                                                                                                            |
| #369  | past receipts (`deploy/README`)                               | **left open**: a different README step                                                                                              |
| #350  | check on the phone: a kept add shows its found record         | **left open**: an owner check                                                                                                       |

Only #394 is fixed here: the implementation PR says `Fixes #394` and "Part of
#403".

Re-run at implementation (2026-12-21, open issues created since 2026-12-20, read
against the touched files): no new finding. #395, #397, #378, #374 and #372 are
about variants, title-only adds and make-from-book's NDL check, and touch none
of the lines this change edits.

## Risks / Trade-offs

- [The NDL record changed between the keep and the choice, for example it now
  has `dcndl:volume`] → The choice still wins, so the owner's title and 巻次
  are used, which is what the owner confirmed. If the record has gone
  (`not_found`), the add is kept `not_found`, the choice stays, and the weekly
  retry applies it.
- [The owner edits the title so that it equals an existing 著作's] → A new
  著作 is still made (that is what the owner chose), with its access point
  qualified " (2)" if the base is taken. 本から作成 with the existing 著作 is
  the right action there, and it sits in the same form.
- [The old worker runs on the new schema between `deploy:migrate` and the
  rebuild] → It ignores `shop_add_new_work`. An add chosen then would be read as
  a plain add and kept `volume unclear` again, and the choice stays. Step 27
  rebuilds the worker before the owner taps, and a 再照会 after the rebuild
  applies the choice.
- [The prefill splits a number that belongs to the title (「NO.6」)] → The owner
  sees and edits it, which is the reason the worker doesn't guess.

## Migration Plan

`deploy/README.md`:

- **Step 25.8**, third bullet, becomes: "Add 7 (9798898630676) still offers
  only 再照会 (#366): it was bought, so it can't be withdrawn."
- **Step 27, "A new 著作 from the book"**, before "## Studio":
  1. Mac: the tunnel, then a `deploy:migrate` dry run. Expected: only this
     change's file.
  2. Mac: the same without `--dry-run`.
  3. Mac: `mise run deploy:sync`.
  4. OWNER: the worker build, restart and log, as in step 25.6.
  5. Owner, on the phone: add 11's 本から作成 → 「新しい著作」 reads
     管狐のモナカ / 2. Send it. Within a few minutes the card reads 追加済み,
     and the receipt line has its copy. 別の著作 reads 著作.

Every command is one line, and the OWNER steps have no `sudo` (root shell).
Rolling back: a new migration drops the table and function and restores the four
replaced objects from 000800, plus the previous shop files and worker. A
new 著作 already made stays, as any worker-made 著作 does.

## Testing

Test-first, cheapest test per defect
(`~/.claude/rules/tests-carry-their-weight.md`):

- **pgTAP:** one new file, `supabase/tests/NNN_kept_add_new_work.test.sql`. It
  covers the offers table rows for `new`; `choose_add_new_work`'s refusals
  (P0002, 55000, 22023 for the offer, the ISBN and a blank title or 巻次) and
  its 42501 for `discovery_worker`; same-choice replay; the replacement of a
  separate-work choice, and the reverse; and `shop_add_state`'s `work_choice`
  and `offers`. The harness lists, if a check names the new table.
- **pytest** (`tests/discover/test_adds.py`, stub NDL, no live request): the
  glued record with a choice gives the owner's title, the 巻次 and 出版社 105
  through a linked variant; the access-point collision; 「第02巻」 → 「2」; the
  reading fit and its stripped number; and an unknown 出版者 kept "unknown
  publisher" and settled after the link. One Docker test runs `apply_add` end to
  end for the first case.
- **bun** (`tests/app/test_shop_adds.py`): `newWorkPrefill` rows (glued
  full-width number, a spaced number, 第3巻, 「試験 : 副題」, a decimal, no
  number, no found), `normalizeVolume` rows, and `settleProblem` for mode `new`.
- **Stack** (WebKit, `tests/deploy/test_shop_stack.py`): one flow added to the
  existing kept-add test. A kept `volume unclear` fixture add goes through
  本から作成, 「新しい著作」, the prefill read, 送信 and the server `queued`
  with the choice, and the step also asserts the 別の著作 label. It does not
  read the cover box (#362).

The scenario → test map is written at Gate 4.

## Scenario → test map

Written at implementation (task 6.1). pgTAP numbers are the assertions of
`supabase/tests/390_kept_add_new_work.test.sql`; `test_adds` is
`tests/discover/test_adds.py`, `test_shop_adds` is `tests/app/test_shop_adds.py`
(bun), and the stack test is `tests/deploy/test_shop_stack.py`.

| Scenario (delta)                                          | Test                                                                                                                                                                                           |
| --------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| volume-drafts: A glued volume number made into a new 著作 | `test_adds::test_adds_new_work_chosen_glued_volume`                                                                                                                                            |
| volume-drafts: Access points as the processor forms them  | `test_adds::test_adds_new_work_access_point_qualified` (the fixture's creator 「よしなが, ふみ, 1971-」 stands for the spec's 「作者, 一, 1980-」: same shape, dates dropped and " (2)" added) |
| volume-drafts: The owner's 巻次 is reduced to its number  | `test_adds::test_adds_new_work_access_point_qualified` (「第02巻」 → 2); 390 #12 (stored as typed)                                                                                             |
| volume-drafts: An unknown 出版者 waits for its link       | `test_adds::test_adds_new_work_unknown_publisher_waits`                                                                                                                                        |
| volume-drafts: Not offered without one record             | 390 #1, #2 (offers), #4 (not_found and 2 records refused 22023), #5 (still kept)                                                                                                               |
| volume-drafts: A blank title is refused                   | 390 #4 (blank, U+3000 and NULL title or 巻次 22023), #5                                                                                                                                        |
| volume-drafts: Choosing a new 著作 twice                  | 390 #7, #8 (same choice: no write; another 巻次 55000)                                                                                                                                         |
| volume-drafts: A new 著作 replaces a separate work        | 390 #9; the reverse and the run: #10, #11, #12                                                                                                                                                 |
| volume-drafts: The worker cannot choose a new 著作        | 390 #6, #14                                                                                                                                                                                    |
| shopping-pwa: The glued number split off                  | `test_shop_adds::test_new_work_prefill`; stack `test_kept_add_actions_offline` (prefill read, no 出版社)                                                                                       |
| shopping-pwa: No trailing number                          | `test_shop_adds::test_new_work_prefill` (「試験 : 副題」, 「試験」)                                                                                                                            |
| shopping-pwa: Chosen offline                              | stack `test_kept_add_actions_offline` (queued offline, `data-action="new"`, then the server's `work_choice`)                                                                                   |
| shopping-pwa: A blank title, no request                   | `test_shop_adds::test_new_work_form`; stack `test_kept_add_actions_offline`                                                                                                                    |
| shopping-pwa: Not offered for a not-found add             | stack `test_kept_add_actions_offline` (no `button.new-work`); 390 #2                                                                                                                           |
| shopping-pwa: Leading zeros and 第…巻 are dropped         | `test_shop_adds::test_volume_sent_as_its_number`, `test_empty_volume_blocked` (the make payload)                                                                                               |
| shopping-pwa: Other forms are kept                        | `test_shop_adds::test_volume_sent_as_its_number` (「2.5」, 「別巻」, 「上」)                                                                                                                   |
| shopping-pwa: Separate work in Japanese                   | stack `test_kept_add_actions_offline` (button text and confirm); `test_shop_adds::test_labels_say_chosaku`                                                                                     |
| shopping-pwa: English unchanged                           | `test_shop_adds::test_labels_say_chosaku`                                                                                                                                                      |
