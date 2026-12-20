# Proposal: kept-add-actions

Change issue: #309 (kept adds: in-app actions for the cases left to Studio).
Follows #281 (`settle-kept-adds`, archived 2026-12-20), whose Gate 1 gave the
app three actions on a kept add (retry, withdraw, choose the 出版社) "as a
start". Related: #366 (English editions, out of scope), #254 (in-person NDL
priority).

The owner leaves for Japan around 2026-12-25. This change covers the kept adds
that will happen while shopping there, and defers the rest (see Non-goals).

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
- **add 11, 9784046604439, `unknown_publisher`.** KADOKAWA is not in 出版社.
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
    (`_one_publisher`, `adds.py:254-255`; matching is "name contained in the
    printed 出版者", `scripts/load/ndl.py:279-281`);
  - `ambiguous`, with a detail: `N publishers` (`adds.py:256-257`, the case the
    existing choose action settles), `several works` (`:279`),
    `volume exists without ISBN` (`:307`), `edition 新装版` and the other
    edition markers (`:339-340`), `spin-off: …` (`:342-343`), `no volume`
    (`:356`), `volume unclear` (`:363`), `N records` (`:532`) and
    `database refused (…)` (`:457-462`);
  - `not_found` (`:530`, and an unreadable reply, `:495`);
  - `title_only`, an add with no ISBN (`:485`).

  A keep raised while describing a record stores that record with the add (its
  title, creators and 出版者 as printed: `found_record`, `adds.py:229-239`), so
  an `unknown_publisher` or `ambiguous` add's card already shows what NDL said.

- **Only `not_found` is retried**, weekly without end (`_DUE`, `adds.py:84-88`).
  `apply_add` returns without writing for an add kept for any other reason
  (`manga.sql:728-736`), so those wait for the owner.
- **The owner's three actions** are SECURITY DEFINER functions for
  `authenticated`: `retry_add`, `choose_add_publisher` and `withdraw_add`
  (`manga.sql:3530`, `:1488`, `:3906`). `choose_add_publisher` accepts only a
  出版社 the kept add names, else 22023 (`manga.sql:1515-1522`), so it cannot
  settle an `unknown_publisher` add, which names none. The chosen 出版社 is used
  when the processor next reads the record (`describe`, `adds.py:337`).
- **The shop app** draws these on a kept add's card (`ownerNodes`,
  `app/shop/adds.js:234-266`): 次回照会 for `not_found`, the 出版社 under
  「出版社を選ぶ」 when several matched, then 再照会 (not for `title_only`) and
  取り下げる (not for a bought add). Each goes through the offline write queue
  as its own outbox kind (`adds.js:117-136`; `app/shop/sync.js:283-286`).
- **Nothing in the app creates a 巻, a 体現形 or a 出版社.** Only `apply_add`
  (for `discovery_worker`) writes a volume. 出版社 has a natural key on
  `native_name` (`出版社_native_name_key`), an `english_name` that is NOT NULL,
  and a `country` defaulting to `jp` (`manga.sql:5472-5481`).
- **The app's synced data has no list of 著作.** `isbn_holding` and `shop_copy`
  carry 著作の優先タイトル but no 著作 id (`manga.sql:5839-5853`), and the
  snapshot (`app/shop/cache.js:12-57`) has 出版社 and シリーズ but no 著作. A
  followed 著作 is one with a ja 表現形 that has a 体現形 and is neither 完結
  nor 打ち切り (`is_followed`, `manga.sql:2468-2479`).
- **Nothing fills in an existing 体現形 from NDL later.** `apply_add` writes the
  record's release date and 出版者 when it creates a 体現形, and records the
  ISBN as seen (`manga.sql:917-920`). Once a 体現形 has an ISBN, the monthly
  series search skips any record with it (`load_known_isbns`,
  `scripts/discover/series.py:124-135`). No add writes creators (credits):
  `apply_add` never has.

## What Changes

Three new actions on a kept add, each through the offline write queue like the
existing three.

- **Make it from the book in hand** (for `not_found` and `ambiguous`; add 10).
  The owner chooses the 著作, from their followed series first or by searching
  the titles the app holds, and types the 巻次. The 出版社 is the 著作's latest
  volume's, which the owner may change. The ISBN is the add's. The server
  creates the 巻 (unless it exists) and 体現形 under the 著作's ja 表現形, as
  `apply_add` would, and settles the add: a bought add's purchase line gets its
  copy (`purchased`, or `duplicate` by the existing rules); any other add's copy
  gets the add's status.
  - The 体現形 is marked **awaiting NDL** (question 1). The processor looks its
    ISBN up on its next pass, then at most weekly while the mark stays, through
    the add tick's NDL turns. When exactly one record holds the ISBN, it fills
    only what is empty (release date, 出版者 as printed, a シリーズ left
    unconfirmed) and ends the mark. It never changes
    the 著作, 巻次 or 出版社 the owner gave.
  - Offered only for an ISBN beginning 978-4. Other ISBNs (add 7) are #366.
  - This one form covers "choose the 著作" and "give the 巻次" for the
    `ambiguous` details `several works`, `no volume`, `volume unclear` and
    `N records`, as well as `not_found`.
- **Choose or create the 出版社** (for `unknown_publisher`; add 11). The owner
  chooses any 出版社, or creates one with its native name (prefilled with the
  record's 出版者 as printed) and English name (question 2). Creating and
  choosing are one queued write, so they replay together offline; a native name
  that already exists is chosen rather than duplicated. The add is queued again
  with that choice, and the processor uses it when it next reads the record, as
  the existing choose action does. The ISBN's publisher prefix is not remembered
  (question 5).
- **A separate work** (for `ambiguous` with `several works`, `no volume` or a
  spin-off subtitle). The add is queued again with "separate work" chosen, and
  the processor creates a new 著作 from the record, as it does when no 著作
  matches. For a spin-off subtitle, the new 著作's title is the record's title
  with its subtitle.
- **`title_only` gets nothing new.** It keeps 取り下げる; the owner scans the
  book to make an ISBN add instead. In Japan the owner scans.

The app's synced data gains the 著作 the owner can choose from (id, title,
reading, whether followed, and the latest volume's 巻次, 出版社 and シリーズ),
so the form works offline (question 3).

**What happens to the smoke-test adds.** Add 10: the owner chooses
ガールズ×ヴァンパイア (followed), types 2; 秋田書店 is prefilled from volume 1.
The 体現形 is created awaiting NDL, purchase 153's line gets a `purchased` copy,
and the weekly lookup fills its release date once NDL has it. Add 11: the owner
creates KADOKAWA (the record's 出版者 prefilled) and the next add pass settles
it from the record; the line gets its copy. Add 7 stays kept for #366.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/volume-drafts`:
  - modified "The owner settles a kept add": choose any 出版社, or create one,
    for an `unknown_publisher` add; make the volume from the book; choose a
    separate work;
  - added "A volume made from the book awaits NDL".
- `client/shopping-pwa`:
  - modified "Kept adds ask for the owner": the three new actions on the card;
  - added "A kept add is made from the book in the app".

**No conflict with active changes.** `receipt-details` (active, unarchived)
modifies `catalog/volume-drafts` "Processing adds a found volume to the want
list" and "A bought add keeps its purchase", and `client/shopping-pwa` "Checkout
records the purchase", "Scan a barcode" and "An owned volume can be put in the
cart again"; `discount-plan` modifies `client/shopping-pwa` "Checkout records
the purchase" and adds "Discount plans are managed in the app". This change
modifies none of those: the processor's behaviour with a "separate work" choice
is stated in "The owner settles a kept add", as the chosen 出版社's already is.
`receipt-details` also adds the capability `catalog/provenance`, not yet in
`openspec/specs`; a volume made from the book records the add as its origin, as
every add's volume does, so no provenance delta is needed.

## Open questions for the owner (Gate 1)

1. **Is a volume made from the book marked as awaiting NDL until a lookup
   confirms it?** Recommended: **yes**, as a side table on the 体現形 (ADR-006),
   shown on the add as 「NDL未確認」 or similar (words at Gate 2). The processor
   looks it up on its next pass and then weekly, with no end, as a `not_found`
   add is (your Gate 1 answer 2 on #281: no remembered chores). A found record
   fills only empty fields and ends the mark; the owner's 著作, 巻次 and 出版社
   always stand. A record that disagrees with them (another 巻次 or 出版社) is
   written to the worker's report and still ends the mark; showing that
   disagreement in the app is deferred. Alternative: no mark, and no later fill
   (release date stays empty until edited).
2. **May the app create a 出版社?** Recommended: **yes, from a kept
   `unknown_publisher` add only**, with a native name (prefilled from the
   record's 出版者) and an English name, both required, and country `jp`. A
   native name that exists is chosen, not duplicated. Editing or merging 出版社
   stays out of the app. Alternative: choose only from existing 出版社, which
   would not settle add 11, since KADOKAWA isn't there.
3. **What works offline?** Recommended: **all three actions go through the
   offline write queue**, like retry, withdraw and choose (your Gate 1 answer 7
   on #281). The 著作 list is synced, so the form works with no network; the
   server makes the volume when the queue is sent. A refusal (a 巻次 the 著作
   already has with this ISBN elsewhere, an ISBN outside 978-4) goes to the
   needs-attention list with its reason. Alternative: online only, which would
   fail in a shop with poor signal.
4. **What status does the copy of a volume made from the book get?**
   Recommended: **as `apply_add` gives today**: a bought add's copy is
   `purchased` on its waiting purchase line (or `duplicate` by the existing
   rules); any other add's copy gets the add's status (`want` unless the owner
   chose `queued` or `research`).
5. **Remember the ISBN's publisher prefix?** Recommended: **no, deferred.** The
   processor matches a record's 出版者 by name, not by ISBN, so a 出版社 created
   under the name NDL prints makes the next record from that publisher match
   anyway. For a volume made from the book, the 著作's latest volume gives the
   出版社. A prefix table would need the JPO's registrations, since publisher
   prefixes run from 1 to 7 digits (`docs/domain/identifiers.md`), and
   KADOKAWA's imprints hold several.
6. **Which `ambiguous` cases get which action?** Recommended: "make it from the
   book" for `several works`, `no volume`, `volume unclear` and `N records`;
   "separate work" for `several works`, `no volume` and a spin-off subtitle;
   choose the 出版社 for `N publishers` (as today). Edition markers and
   `volume exists without ISBN` keep retry and withdraw only (Non-goals).

## Open findings on the files this change touches (workflow rule 6)

To search at Gate 2: open issues naming `adds.py`, `apply_add`,
`choose_add_publisher`, `adds.js`, `cache.js` or `shop_add`. #366 touches
`adds.py` too (skipping NDL for non-Japanese ISBNs); this change leaves that to
#366.

## Impact

- **Schema:** one migration.
  - An owner function that makes a kept add's volume from a 著作 id, a 巻次 and
    a 出版社 id, and settles the add through the same steps as `apply_add`
    (bought line, copy status, origin), refusing an ISBN outside 978-4 and an
    add that is queued, added or withdrawn.
  - A side table marking a 体現形 as awaiting NDL, read by `shop_add_state`.
  - `choose_add_publisher` (or a new function) accepting any 出版社 for an
    `unknown_publisher` add, and creating one by native and English name.
  - A "separate work" choice, its own side table like
    `shop_add_publisher_choice`, read by the processor.
  - A view of the 著作 the app may choose from, for the snapshot.
  - pgTAP tests and a regenerated `manga.sql`.
- **Worker:** `scripts/discover/adds.py`: `describe` honours a separate-work
  choice; a lookup of 体現形 awaiting NDL, in the add tick, filling only empty
  fields. No new NDL client (ADR-012).
- **Shop app:** `adds.js` (the three actions and the form), `cache.js` (the 著作
  source), `sync.js` (new outbox kinds), `i18n.js`, `index.html`, with WebKit
  tests.
- **Deploy:** `deploy:migrate`, `deploy:sync`, the worker rebuild
  (`deploy/README.md` step 12): the owner's root steps on euterpe.

## Relies on / affects

- **ADR-006:** the awaiting-NDL mark and the separate-work choice are side
  tables; no nullable column is added.
- **ADR-007:** the owner functions are SERIALIZABLE; the app retries 40001.
- **ADR-008:** no new Japanese identifier is expected; new tables and columns
  are English, like `shop_add`'s. If one is needed, its glossary row (with a
  source) is a task.
- **ADR-012:** the awaiting-NDL lookups take the add tick's NDL turns.
- **`docs/domain/identifiers.md`:** the ISBN's group (4) and publisher prefix
  lengths (question 5).

## Non-goals

- **English and other non-Japanese editions** (add 7): #366.
- **A new 著作 typed by hand**, for a first volume NDL doesn't have yet. The
  weekly `not_found` retry settles it once NDL catalogues it, and its purchase
  line waits; the form chooses an existing 著作 only.
- **Edition markers** (新装版, 文庫版, 完全版, 愛蔵版): `apply_add`
  writes 単行本
  only, and a new edition run is a bigger change.
- **`volume exists without ISBN`**: linking the ISBN to that 体現形 is rare on a
  trip.
- **`title_only`**: giving an ISBN to a title-only add.
- **Remembering the ISBN publisher prefix** (question 5), and 出版社 name
  variants (a 出版社 chosen for a record whose 出版者 doesn't contain its name
  will not match the next such record).
- **Showing NDL's disagreement** with a volume made from the book (question 1).
- **Creators (credits) from NDL**, which no add writes today.
- **Editing or merging 出版社** in the app.
- **Actions on the triage page.**

These are to be filed as issues, sub-issues of #309, once Gate 1 settles which
stay deferred.
