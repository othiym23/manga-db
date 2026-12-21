# Proposal: kept-add-actions

Change issue: #309 (kept adds: in-app actions for the cases left to Studio).
Follows #281 (`settle-kept-adds`, archived 2026-12-20), whose Gate 1 gave the
app three actions on a kept add (retry, withdraw, choose the 出版社) "as a
start". Related: #366 (English editions, out of scope), #254 (in-person NDL
priority).

The owner leaves for Japan around 2026-12-25. This change covers the kept adds
that will happen while shopping there, and defers the rest (see Non-goals).
Revised on 2026-12-20 to the owner's Gate 1 answers (section "Gate 1 answers
(2026-12-20)"): 出版社 name variants are now in scope, and edition markers and
`volume exists without ISBN` are handled. Revised again on 2026-12-20 to the
owner's Gate 2–3 answers (section "Gate 2–3 answers (2026-12-20)"): making from
the book reuses an ISBN-less 体現形, and #292 (a same-titled work matched by
title alone) is in scope.

## Why

The owner calls fixing data in Studio an antipattern: Studio is a bridge until
the app can do it, and nothing should rely on the owner remembering a chore.
#309 asked the owner to note, while testing the shop app, each kept add that
needed Studio. The smoke-test receipt of 2026-12-20 (purchase 153, Kinokuniya
SF, five lines) found three:

- **add 10, 9784253021210, `not_found`.** Very likely ガールズ×ヴァンパイア 2
  (秋田書店). The owner has volume 1 (copy 573); the series is followed (著作
  161, 連載中), and its monthly NDL search ran on 2026-12-14 and found nothing.
  NDL hasn't catalogued volume 2 yet. New releases bought in Japan will often
  hit this lag.
- **add 11, 9784046604439, `unknown_publisher`.** 管狐のモナカ２, a series not
  in the catalogue. NDL prints the 出版者 as `ＫＡＤＯＫＡＷＡ`, the company's
  name since 2013. The only matching house is 出版社 105 `角川書店` (KADOKAWA is
  there only as シリーズ 104, a label under 105), and 角川書店 is not contained
  in ＫＡＤＯＫＡＷＡ, so nothing matched. Creating a KADOKAWA 出版社 would make
  a duplicate: the real need is "this printed name means 出版社 105".
- **add 7, 9798898630676, `not_found`.** A Seven Seas English edition, which NDL
  will never find. That is #366, not this change.

In each case the purchase line is recorded and keeps its add, so nothing is
lost: the copy attaches when the add settles (`shop_add_purchase`, `apply_add`).
But today only a weekly retry or Studio can settle them, and until then the
bought volume is not owned in the app, so a second copy could be bought by
mistake on the same trip.

### What the code does today

- **The kept reasons** are `not_found`, `ambiguous`, `unknown_publisher`,
  `title_only` and `already_tracked`. The processor raises them while describing
  the one record it read (`scripts/discover/adds.py`):
  - `unknown_publisher`: the record's 出版者 contains no 出版社's native name
    (`_one_publisher`, `adds.py:242-258`; matching is "name contained in the
    printed 出版者", `ndl._publisher_matches`, `scripts/load/ndl.py:279-281`).
    `describe` matches the 出版社 _before_ the 著作 (`adds.py:337`), so an
    unknown 出版者 keeps the add even when its 著作 is known;
  - `ambiguous`, with a detail: `N publishers` (the case the existing choose
    action settles), `several works`, `volume exists without ISBN`,
    `edition 新装版` and the other edition markers, `spin-off: …`, `no volume`,
    `volume unclear`, `N records` and `database refused (…)`;
  - `not_found`, and `title_only` (an add with no ISBN).

  A keep raised while describing a record stores that record with the add (its
  title, creators and 出版者 as printed: `found_record`, `adds.py:229-239`).

- **The followed-series search matches the 出版社 the same way.**
  `series.classify` keeps a record only when `ndl._publisher_matches` finds the
  run's one 出版社 native name in the printed 出版者
  (`scripts/discover/series.py:142-158`); any other record is "unmatched".
- **Several matching 出版社** are handled by two side tables and one function:
  `keep_add` writes `shop_add_kept_publisher` (the 出版社 the record matched,
  deleted with the kept row), and `choose_add_publisher` accepts only one of
  those, writes `shop_add_publisher_choice` (which outlives the kept row) and
  queues the add; the processor then uses the choice without reading 出版社
  (`manga.sql:1488-1541`, `:7812-7849`).
- **Edition runs.** Editions are `巻.edition_type` under the 著作's 表現形, one
  `edition_run` per (表現形, edition_type). `describe` keeps any record whose
  title carries 新装版, 文庫版, 完全版 or 愛蔵版 before matching a 著作
  (`adds.py:339-340`). `_existing_volume` reads only `単行本` 巻
  (`adds.py:290-308`), and `apply_add` writes only the `単行本` run and 巻
  (`manga.sql:827-841`).
- **`volume exists without ISBN`**: `_existing_volume` keeps the add when the
  著作's 単行本 巻 of that number has a 体現形 of the same 版表示 with no ISBN,
  as "the owner's to link" (`adds.py:305-307`).
- **Only `not_found` is retried**, weekly without end. `apply_add` returns
  without writing for an add kept for any other reason (`manga.sql:728-736`).
- **The owner's three actions** are SECURITY DEFINER functions for
  `authenticated`: `retry_add`, `choose_add_publisher` and `withdraw_add`. The
  shop app draws them on a kept add's card (`ownerNodes`, `app/shop/adds.js`),
  each through the offline write queue as its own outbox kind.
- **Nothing in the app creates a 巻, a 体現形 or a 出版社.** Only `apply_add`
  (for `discovery_worker`) writes a volume. 出版社 has a natural key on
  `native_name`, an `english_name` that is NOT NULL, and a `country` defaulting
  to `jp`; `体現形.出版社_id` is NOT NULL.
- **The app's synced data has no list of 著作** (the snapshot,
  `app/shop/cache.js`, has 出版社 and シリーズ but no 著作).
- **Nothing fills in an existing 体現形 from NDL later.** Once a 体現形 has an
  ISBN, the monthly series search skips any record with it. No add writes
  creators (credits).

## What Changes

### 出版社 name variants (Gate 1 Q2)

- **A new variant record** holds a 出版者 name as printed. A variant is either
  **unlinked**, which puts it in front of the owner, or **linked** to one
  出版社. An unlinked variant may carry a **suggested** 出版社.
- **One name source.** A view, the union of every 出版社's native name and every
  linked variant's name, each with its 出版社_id, is what `_one_publisher`
  (adds) and `series.classify` (the followed-series search) match the printed
  出版者 against. An unlinked variant never matches.
- **Neither the add worker nor discovery creates a 出版社.** A printed 出版者
  that matches no name becomes an unlinked variant (once per name).
  - **The add's 著作 is known** (its title matches exactly one existing 著作):
    the add proceeds, with the 出版社 of that 著作's latest ja volume. The
    variant is flagged with that 出版社 as its suggested link.
  - **The add's 著作 is new**, like add 11: the add is kept as "unknown
    publisher", naming the variant. One tap on its card links the variant to a
    出版社, and every add waiting on that variant is queued again at once, not
    on the weekly retry.
  - **Discovery** (a record whose title matches a followed series): the variant
    is recorded, suggesting the series' 出版社, and nothing is created; the next
    monthly search finds the record again once the variant is linked.
- **In the app**: the owner links a variant to any 出版社 (or confirms its
  suggested one), or, as the fallback for a house that is truly new, creates a
  出版社 (native and English names) and links the variant to it in the same
  write. The app lists unlinked variants with the kept adds that need the owner.
  A linked variant is not changed in the app.
- **`体現形.出版社_id` stays NOT NULL.** 出版社 105 stays 角川書店;
  ＫＡＤＯＫＡＷＡ becomes its variant when the owner links add 11's variant in
  the app. Nothing is seeded.
- **How it fits the existing tables.** `shop_add_kept_publisher` and
  `shop_add_publisher_choice` stay as they are, for the different case of a
  printed 出版者 that matches _several_ names: `choose_add_publisher` still
  accepts only a 出版社 the add names, and its choice still belongs to that one
  add. The variant handles a printed name that matches _none_; it is global (a
  link serves every later record that prints the name), so an
  `unknown_publisher` add names its variant in a side table of its own, deleted
  with the kept row like `shop_add_kept_publisher`, and needs no per-add choice.
  The first draft's "choose any 出版社 for an unknown publisher" (widening
  `choose_add_publisher`) is dropped.

### Actions on a kept add

Each goes through the offline write queue, like the existing three (Q3).

- **Make it from the book** (for `not_found` and `ambiguous` with
  `several works`, `no volume`, `work unconfirmed` (#292), `volume unclear` or
  `N records`; add 10). The owner chooses the 著作, from their followed series
  first or by searching the titles the app holds, and types the 巻次.
  The 出版社 is the 著作's latest volume's, which the owner may change. The
  server creates the 巻 (unless it exists) and the 体現形 with the add's ISBN,
  and settles the add as `apply_add` would; the copy's status is the one
  `apply_add` gives today (Q4). When the
  巻 already has one 通常版 体現形 without an ISBN, the ISBN is written onto it
  and no second 体現形 is made (Gate 2–3 answer a). The 体現形 is marked
  **awaiting NDL** (Q1); the processor looks its ISBN up, then at most weekly,
  fills only what is empty, and ends the mark. Offered only for an ISBN
  beginning 978-4 (add 7 is #366).
- **Link the printed 出版社 name** (for `unknown_publisher`; add 11), as above.
- **A separate work** (for `ambiguous` with `several works`, `no volume`,
  `work unconfirmed` or a spin-off subtitle): the add is queued again with
  "separate work" chosen, and the processor creates a new 著作 from the record.
- **File it under an edition run** (for `ambiguous` with an edition marker, Gate
  1 Q6). The owner chooses the 著作; the card offers "add to the existing run"
  of the marker's edition type when that 著作 has one, otherwise "start a new
  run". The add is queued again with that choice; the processor files the
  record's volume under that run (creating the run when new), with the 巻次 the
  owner typed, or else the record's.
- **`title_only` gets nothing new.** It keeps 取り下げる; in Japan the owner
  scans.

### A title match must be confirmed (#292, Gate 2–3 answer c)

Today a record whose title matches exactly one 著作 is filed under it, whatever
else the record says, so the light novel of a manga (薬屋のひとりごと) would be
catalogued as a volume of the manga. The known-series 出版社 shortcut above
makes this worse: an unknown 出版者 would be filed under the manga's 出版社 too.
A title match now needs one more signal to agree, the record's label
(seriesTitle) or its 出版社, against the 著作's existing volumes, and none to
disagree; otherwise the add is kept as "ambiguous" for the owner, who can make
it from the book under the right 著作 or choose a separate work.

### `volume exists without ISBN` is settled by the processor (Gate 1 Q6)

The scanned ISBN is the same book's, so the processor writes it onto the
existing 体現形 and records it as seen, instead of keeping the add. Then:

- **the 体現形's copies are on a list** (want, queued, research, pending, out of
  print), or it has none: nothing more. An add that was not bought is `added`,
  naming the list copy (or a new copy with the add's status when there is none);
  a bought add's line takes the list copy as `apply_add` does today;
- **a copy is owned** (purchased, shelved, boxed, duplicate): a second copy,
  `duplicate`, of the same 体現形 is added, on the add's waiting purchase line
  if it was bought.

### Synced data

The app's synced data gains the 著作 the owner can choose from (id, title,
reading, whether followed, the latest volume's 巻次, 出版社 and シリーズ, and
which edition runs it has) and the 出版社 variants (name, link or suggestion),
so every form works offline.

### What happens to the smoke-test adds

- **Add 10:** the owner chooses ガールズ×ヴァンパイア (followed), types 2;
  秋田書店 is prefilled from volume 1. The 体現形 is created awaiting NDL,
  purchase 153's line gets a `purchased` copy, and the weekly lookup fills its
  release date once NDL has it.
- **Add 11:** the migration gives each add already kept as "unknown publisher"
  an unlinked variant from the 出版者 its stored record printed (data the
  database holds; no link is seeded). The owner links ＫＡＤＯＫＡＷＡ to 出版社
  105 角川書店 with one tap; the add is queued at once, and the next add pass
  creates the 著作 管狐のモナカ, its volume 2 and the line's copy. Every later
  record printed ＫＡＤＯＫＡＷＡ matches 105.
- **Add 7** stays kept for #366.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/collection-model`:
  - added "A printed 出版社 name is a variant of a 出版社".
- `catalog/volume-drafts`:
  - modified "Processing adds a found volume to the want list": 出版社 matched
    through the name view; an unknown 出版者 with a known 著作 proceeds; the
    edition run chosen by the owner;
  - modified "Adds that cannot be settled are kept": "unknown publisher" only
    for a new 著作, naming its variant; `volume exists without ISBN` no longer
    kept;
    - modified "The owner settles a kept add": link the printed name (or create
      the 出版社), make the volume from the book (reusing an ISBN-less 体現形),
      a separate work, an edition run;
  - added "A title match is confirmed by the label or the 出版社" (#292);
  - added "A volume made from the book awaits NDL";
  - added "A volume known without its ISBN takes the scanned ISBN".
- `ingestion/discovery`:
  - modified "New volumes enter as pending": the series' 出版社 matched through
    the name view;
  - added "An unknown 出版者 on a followed series' record becomes a variant".
- `client/shopping-pwa`:
  - modified "Kept adds ask for the owner": the new actions on the card;
  - added "A kept add is made from the book in the app";
  - added "Unlinked 出版社 names ask for the owner".

**No conflict with active changes.** `receipt-details` (#371) and
`discount-plan` (#380) are archived; the MODIFIED blocks here carry main's text
as of 0ec9f741 (checked after the rebase, 2026-12-20).
`purchase-transaction-number` (active) modifies `catalog/purchases`,
`ingestion/receipt-reconciliation` and three `client/shopping-pwa` requirements
about the 会計 board and plans' member numbers; this change touches none of
them. A volume made from the book, or a copy added by the processor, records the
add as its origin, as every add's does, so no `catalog/provenance` delta is
needed.

## Gate 1 answers (2026-12-20)

The owner answered all six questions on #309.

1. **A hand-made volume is marked as awaiting NDL: yes.** As proposed: a side
   table on the 体現形 (ADR-006); a found record fills only empty fields and
   ends the mark; a disagreement goes to the worker's report.
2. **出版社: name variants, not new 出版社.** The worker never creates a
   出版社; an unmatched printed 出版者 becomes an unlinked variant; a view of
   native and linked variant names is the one name source for adds and the
   series search; `体現形.出版社_id` stays NOT NULL. Known 著作: the add
   proceeds and the variant is flagged with a suggested link. New 著作: the add
   waits; one tap links the variant and re-queues the add at once. Creating a
   出版社 in the app stays as the fallback. 出版社 105 stays 角川書店, and
   ＫＡＤＯＫＡＷＡ becomes its variant through the app (add 11), not seeded.
3. **Offline: yes**, every action through the outbox.
4. **The copy's status as `apply_add` gives it today: approved.**
5. **No ISBN publisher-prefix memory for matching: agreed.** Using prefixes as
   an extra validation check on the 出版社 is a nice-to-have, deferred (#372, a
   sub-issue of #309).
6. **The ambiguous mapping is approved as proposed.** Edition markers: the card
   offers the 著作's existing run of that edition type, or a new run; the
   巻次 comes from NDL or is typed. `volume exists without ISBN`: the scanned
   ISBN is written onto the existing 体現形; nothing more if its copy is on a
   list; a `duplicate` copy, on a waiting purchase line if any, if it is owned.

**Readings of the answers, confirmed at Gate 2 (2026-12-20):**

- Edition markers re-queue the add with the chosen 著作 and run, so the
  processor reads the record again (release date, 出版者 and シリーズ come from
  NDL); they are not made from the book with no lookup.
- `volume exists without ISBN` is settled by the processor without a tap, since
  the answer names no action on the card.
- Discovery records an unknown 出版者 only for a record whose title matches a
  followed series, and creates nothing until the variant is linked (it does not
  proceed with the series' 出版社 as an add does).

## Gate 2–3 answers (2026-12-20)

The owner approved the design and plan, with these answers:

- **a.** Making from the book where the 巻 already has a 体現形 without an ISBN
  reuses that record: the ISBN is written onto it, and no second 体現形 is made.
- **b.** The series search under variant names is filed as #381 (post-trip).
- **c.** #292 is in scope: the same-title wrong-work match is fixed here, since
  the known-series 出版社 shortcut depends on it.
- The design's confirmations (a)–(d) stand as recommended.

## Open findings on the files this change touches (workflow rule 6)

To search at Gate 2: open issues naming `adds.py`, `series.py`, `apply_add`,
`choose_add_publisher`, `adds.js`, `cache.js` or `shop_add`. #292 (same-titled
work) is now fixed here. #366 touches `adds.py` too (skipping NDL for
non-Japanese ISBNs); this change leaves that to #366. #238 (シリーズ names are
spine-logo spellings) is about シリーズ, not
出版社, and is unaffected.

## Impact

- **Schema:** one migration.
  - The 出版社 variant table (printed name, unique after normalization), its
    link and suggestion side tables (ADR-006), the name view, and owner
    functions to link a variant and to create a 出版社 and link in one write;
    linking re-queues the adds waiting on the variant.
  - A side table naming an `unknown_publisher` add's variant; a backfill from
    the stored 出版者 of adds already kept for that reason.
  - An owner function that makes a kept add's volume from a 著作 id, a 巻次 and
    a 出版社 id, through `apply_add`'s steps, refusing an ISBN outside 978-4.
  - A side table marking a 体現形 as awaiting NDL, read by `shop_add_state`.
  - A work-choice side table (separate work, or a 著作 and edition run with an
    optional 巻次), read by the processor.
  - `apply_add` takes an edition type (default 単行本), and writes a scanned
    ISBN onto an existing ISBN-less 体現形 with the copy rules above.
  - Views of the choosable 著作 and of variants for the snapshot.
  - pgTAP tests and a regenerated `manga.sql`.
- **Worker:** `scripts/discover/adds.py`: names from the view; the 著作 matched
  before the 出版社 when the 出版者 is unknown; variants recorded; the work
  choice; `_existing_volume` by edition type; the awaiting-NDL lookup, in the
  add tick; a title match confirmed by the label or the 出版社 (#292).
  `scripts/discover/series.py`: names from the view; variants recorded. No new
  NDL client (ADR-012).
- **Shop app:** `adds.js` (the actions, the forms, the variant list), `cache.js`
  (著作 and variants), `sync.js` (new outbox kinds), `i18n.js`, `index.html`,
  with WebKit tests.
- **Deploy:** `deploy:migrate`, `deploy:sync`, the worker rebuild
  (`deploy/README.md` step 12): the owner's root steps on euterpe.

## Relies on / affects

- **ADR-006:** the variant's link and suggestion, the awaiting-NDL mark and the
  work choice are side tables; no nullable column is added.
- **ADR-007:** the owner functions are SERIALIZABLE; the app retries 40001.
- **ADR-008:** a variant of a 団体's name is likely NCR2018's 異形名称 (to
  verify against the NCR2018 text in `data/sources/`); if the table takes that
  name, its glossary row, with the source, is a task. New side tables are
  English, like `shop_add`'s.
- **ADR-012:** the awaiting-NDL lookups take the add tick's NDL turns.
- **`docs/domain/identifiers.md`:** the ISBN's group (4).

## Non-goals and deferred

Each is filed as a sub-issue of #309 (2026-12-20), except #366.

- **English and other non-Japanese editions** (add 7): filed, #366.
- **ISBN publisher prefixes as an extra validation check** on the 出版社 (Q5, a
  nice-to-have): #372.
- **A new 著作 typed by hand**, for a first volume NDL doesn't have yet (the
  weekly `not_found` retry settles it once NDL catalogues it): #373.
- **Showing NDL's disagreement** with a volume made from the book in the app
  (Q1; the worker's report has it): #374.
- **Editing, unlinking or merging 出版社 and linked variants** in the app: #375.
- **Using variants in the ISBN-recovery loader** (`ndl.decide`, which matches
  one row's 出版社 name, `scripts/load/ndl.py:291-317`): #376.
- **Creators (credits) from NDL**, which no add writes today: #377.
- **`title_only`**: giving an ISBN to a title-only add: #378.
- **Actions on the triage page**: #379.
- **The followed-series search under a 出版社's variant names** (NDL's
  `publisher=` filter misses a series printed under another name): #381.
- **Better signals than the 出版社 for confirming a title match** (creators,
  NDC), so a light novel and a manga of one 出版社 (スーパーカブ, both KADOKAWA)
  need no warning: #384. This change warns instead (D17).
