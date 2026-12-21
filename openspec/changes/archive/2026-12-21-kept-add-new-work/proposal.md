# Proposal: kept-add-new-work

Change issue: #403 (kept adds: 本から作成 can't make a new 著作, so a new series
with a glued volume number is stuck). Follows #309 (`kept-add-actions`, merged
in #401, not yet archived). Related: #373 (a new 著作 typed by hand when NDL has
no record), #394 (make's 巻次 compare), #366 (English editions).

The owner leaves for Japan around 2026-12-25. This change is kept small for
that: it is on the light path (Gates 2 and 3 together).

## Decided at Gates 1–3 (owner, 2026-12-21)

The owner accepted every recommendation:

1. **`not_found` is left out.** It offers no new 著作, and #373 stays open.
2. **All four keeps offer 「新しい著作」:** `ambiguous` with `volume unclear`,
   `several works`, `no volume` or `work unconfirmed`.
3. **The worker builds the 著作** (design D1). The add settles on the
   processor's next pass, about a minute after sync.
4. **#394 is fixed in the form only** (design D6). `make_add_from_book` is not
   changed.
5. **Every 作品 label in the settle form becomes 著作:** 「作品を検索」 and
   「作品を選んでください」 too, not only 別の作品 and its confirm.
6. **The title field** is labelled 「タイトル」, with the error
   「タイトルが必要です」 (en "Title", "A title is needed").

## Why

Add 11 (9784046604439) is kept as `ambiguous` / `volume unclear`. Its NDL title
is 「管狐のモナカ２」, with the volume number glued to the title and no
`dcndl:volume`. `_split` (`scripts/discover/adds.py`) rightly won't cut a glued
number without `dcndl:volume` (「NO.6」 must stay whole). For that keep,
`kept_add_offers` offers only `make` (本から作成), and `make_add_from_book`
needs an existing 著作. 管狐のモナカ is a new series, so there is nothing to
choose, and the add can be settled only in Studio. Every new series whose NDL
title has a glued number hits this, and Comiket and new releases will bring
more. Until the add settles, the bought volume isn't owned in the app.

## What Changes

Decided by the owner on #403 (2026-12-21):

- **「新しい著作」 in 本から作成.** For a kept add that offers it,
  the 本から作成
  form has a 「新しい著作」 choice besides the list of existing 著作. It
  prefills the 著作's title from the record's title with its trailing volume
  number split off (管狐のモナカ from 「管狐のモナカ２」), and the 巻次 from
  that number (2). Both are editable, and both are required. The owner confirms
  with 「送信」, through the offline write queue.
- **What it creates.** The 著作, its ja 表現形, the 巻, the 体現形 with the
  add's ISBN, and the copy (for a bought add, the receipt line's copy) are
  created together in one transaction. They go under the 出版社 that the
  record's 出版者 matches, which for a linked variant is the variant's 出版社
  (add 11: ＫＡＤＯＫＡＷＡ, linked to 角川書店, 出版社 105).
- **Built the way the worker builds a new 著作.** The owner's choice is queued,
  and the add processor settles it on its next pass (about a minute, through the
  add tick's existing NDL turn). It reads the record again and goes down its
  existing new-著作 path, with the owner's title and 巻次 in place of
  `_split`'s. So the access points (`<first creator>. <title>`, and `… . 日本語`
  for the
  表現形, qualified on a collision), the reading, the release date, the シリーズ
  and the 出版社 match all come from the code that already makes them. The
  design (D1) explains why this belongs in the worker and not in SQL.
- **Which kept adds offer it** (design D2): `ambiguous` with `volume unclear`,
  `several works`, `no volume` or `work unconfirmed`, and only for an ISBN
  beginning 9784, as for `make`. Those keeps come from one NDL record that the
  processor can read again. It is **not** offered for:
  - `not_found`, which has no record to build from. That is #373, which stays
    open: the weekly retry settles the add once NDL catalogues the book;
  - `N records`, because the processor cannot tell which record the owner meant;
  - edition markers and spin-off subtitles, which already have 版に追加 and
    別の著作.
- **UI wording: 著作, not 作品.** 「別の作品」 becomes 「別の著作」, and its
  confirm becomes 「別の著作として追加しますか？」. The other two 作品 labels in
  the same form follow: 「作品を検索」 becomes 「著作を検索」, and
  「作品を選んでください」 becomes 「著作を選んでください」. The English labels
  are unchanged.
- **A typed 巻次 is reduced to its number (#394, fixed here).** The 本から作成
  form sends a typed 巻次 such as 「02」, 「第2巻」 or 「(2)」 as 「2」, which
  is what the worker's `bare_volume` gives. So making a volume under an existing
  著作 no longer creates a second 巻 beside 2, and a new 著作's first 巻 reads
  as the worker's later volumes will. Other forms (「2.5」, 「上」, 「別巻」)
  are sent as typed. The fix is in the form, which #394 offers as one of its two
  fixes; `make_add_from_book`'s exact compare is not changed (design D6).
- **`deploy/README.md`.** Step 25.8 says add 7 still offers 再照会 and
  取り下げる. Add 7 was bought, and a bought add can't be withdrawn (spec
  `catalog/volume-drafts`, "A bought add cannot be withdrawn"), so it offers
  only 再照会. The line is fixed. A new step 27, "A new 著作 from the book", is
  added before "## Studio".

**Rejected (owner, 2026-12-21):** having the worker read a number glued to
Japanese text as the volume. That would be a silent guess, and `_split`'s guard
stays as it is.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

Both deltas are ADDED requirements only. `kept-add-actions` is merged but not
archived, and it MODIFIES "The owner settles a kept add" and "Kept adds ask for
the owner". Adding requirements beside them, instead of modifying them again,
keeps the two changes from conflicting whichever archives first.

- `catalog/volume-drafts`:
  - added "A kept add becomes a new 著作 the owner names".
- `client/shopping-pwa`:
  - added "A new 著作 is made from the book in the app";
  - added "A typed 巻次 is sent as its number" (#394);
  - added "The kept-add actions say 著作".

## Impact

- **Schema:** one migration, one number after main's latest at implementation
  (today `20261221000800_kept_add_actions.sql`, which is deployed, so it is not
  edited):
  - the side table `shop_add_new_work` (the owner's title and 巻次);
  - the owner function `choose_add_new_work`;
  - `kept_add_offers` gains `new`;
  - `shop_add_state` filters `new` by the ISBN, as it does `make`, and shows the
    choice in `work_choice`;
  - `choose_add_separate_work` and `file_add_under_run` delete the new-work
    choice, as each already deletes the other's;
  - pgTAP tests and a regenerated `manga.sql`.
- **Worker:** `scripts/discover/adds.py`: `due_adds` reads the choice, and
  `_describe` uses the owner's title and 巻次 on the new-著作 path. No new NDL
  client (ADR-012).
- **Shop app:** `adds.js` (the 「新しい著作」 mode, the prefill and the 巻次
  reduction), `sync.js` (the outbox kind `add_new`), `i18n.js`, `index.html` and
  `sw.js` (cache version), with bun tests and one WebKit flow.
- **Deploy:** `deploy/README.md` step 25.8 fixed, and a new step 27:
  `deploy:migrate`, `deploy:sync`, the worker rebuild (step 12), and the owner's
  check of add 11 on the phone. These are the owner's root steps on euterpe.

## Relies on / affects

- **ADR-006:** the owner's title and 巻次 are a side table, with no nullable
  column.
- **ADR-007:** `choose_add_new_work` runs SERIALIZABLE, and the app
  retries 40001.
- **ADR-008:** no new Japanese identifier. `shop_add_new_work` is English, like
  the other `shop_add` tables, and `巻次` already has its glossary row. The UI
  label 著作 is the glossary's term for the entity.
- **ADR-012:** the processor's lookup takes the add tick's existing turn.
- **`docs/domain/glossary.md`:** 著作, 巻次 (no change).

## Non-goals

- **A 著作 typed by hand with no NDL record** (`not_found`): #373, left open.
- **Choosing the 出版社 in the 「新しい著作」 form.** The record's 出版者
  decides it, through the name variants. An unknown one keeps the add as
  "unknown publisher" as today, and linking the variant settles it.
- **A reading typed by the owner.** The 読み comes from the record when it fits
  the owner's title (design D4), and is otherwise left empty.
- **Creators (credits)** on the new 体現形: #377.
- **Folding 別の著作 into 「新しい著作」.** Both stay: 別の著作 is one tap with
  the record's title, and 「新しい著作」 lets the owner edit the title.
