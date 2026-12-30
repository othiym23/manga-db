# Proposal: match-scanned-isbn

Change issue: #556. It covers #553 and #554.

## Why

The owner, 2026-12-30, after entering a very large receipt from
書泉ブックタワー:

> Volumes without an ISBN set don't match during scans, so I can see that an
> ISBN matched a volume (from the covers), but have to exit scan mode and find
> the ISBN-less volume through search to put it in the cart. I should be able to
> match an ISBN to an existing volume, either by search or by directly editing
> the volume

> related, sometimes the ISBN scanned doesn't match the one on the volume
> record, and it would be nice to be able to edit them to match

A scan looks a volume up by its ISBN alone, so both cases read 「未登録」. The
only action offered is 「追加」, which asks the worker for a new add and leaves
the volume as it was. The card editor shows the ISBN as text. The database can
already put a scanned ISBN on a volume known without one, but only while the
worker settles an add from an NDL record or the owner settles a kept add.

## What Changes

- **From a scan.** A 「未登録」 or 「追加待ち」 result for an ISBN also offers
  「登録済みの巻を探す」. It searches the titles on the device, volumes with no
  ISBN first. Choosing a volume gives it the scanned ISBN, and the result
  becomes that volume's, with its card and 「カゴに入れる」.
- **From the card.** A book's editor gets an ISBN field, which can be typed in
  any form the scan view takes.
- **Correcting.** When the volume has another ISBN, the app shows both numbers
  and asks before replacing the old one. It says that a different number can
  mean a different edition, such as a 特装版, which should be added as its own
  volume.
- **An ISBN another volume holds is refused,** naming that volume. Nothing
  changes.
- **Offline.** The change goes through the write queue, and only if the volume
  still has the ISBN the app showed.
- **An add already made for that ISBN is settled on the volume,** so scanning
  first and matching later doesn't leave a second copy behind. This covers the
  adds now waiting for NDL.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: matching from a scan result, the confirmation before a
  replacement, and the editor's ISBN field. One requirement is modified: the
  editor no longer shows a book's ISBN only as text.
- `catalog/collection-model`: the owner sets or corrects a 体現形's ISBN.
- `catalog/volume-drafts`: an add of that ISBN is settled on the volume.

## Impact

- **Schema:** one migration, for a function that sets the ISBN and settles the
  adds in one transaction. No table or column changes.
- **App:** `app/shop/`: scan.js, search.js, edit.js, sync.js, app.js, adds.js,
  index.html, shop.css, i18n.js, and `sw.js`'s version.
- **Worker and loaders:** no change planned. The worker already settles an add
  whose ISBN a volume holds without asking NDL, so this works while NDL's search
  is failing. The loaders already keep edits made in Postgres.
- **Tests:** pgTAP for the function, stack tests in WebKit for the app.
- **Deploy:** `deploy:migrate`, then `deploy:sync`, from the owner's laptop.
- **ADRs and docs relied on:** ADR-001 §12 (ISBN and 書籍JAN), ADR-003 (the shop
  app), ADR-005 (migrations), ADR-007 (serializable writes), ADR-008 (names),
  `docs/domain/identifiers.md`, and `docs/domain/glossary.md` for 体現形, 巻
  and 版表示.
- **Japanese identifiers:** none new.
- **Other active changes:** `cart-before-lookup` (#548) also adds buttons to a
  「追加待ち」 result. `delete-duplicate-copies` (#552) also changes the card
  editor and write queue. None of the three modifies a requirement another does;
  whichever merges later rebases.

## Non-goals

- **Merging or deleting duplicates** (#552, change `delete-duplicate-copies`).
  When a barcode add has already made a second record with the scanned ISBN,
  this change only names it. That pair is a duplicate, and #552 resolves it.
- **Stopping the worker from making such a pair** (#560). It adds a second
  体現形 when a scanned ISBN differs from the volume's. Matching from the scan
  avoids this, but an add made with 「追加」 can still do it.
- **ガレット and other 同人誌,** whose 458 JAN has nowhere to be stored yet
  (#305), and magazine issues, which carry a 491 code.
- **Emptying an ISBN.** The field takes a new number, not a blank. So two
  volumes holding each other's ISBNs can't be swapped in the app.
- **Editing 版表示, 巻次, 出版社 or the cover.** A stored cover stays as it is.
- **An ISBN for a title-only add** (#378).

## Owner questions (Gate 1)

1. **One change for both?** Recommended: yes. Filling an empty ISBN and
   correcting a wrong one use the same picker, field and function. The other
   choice is to fill empty ones first and correct later.
2. **Ask before replacing an ISBN?** Recommended: ask only when the volume
   already has a different one, showing both numbers. Filling an empty one
   happens at once, with 「元に戻す」. The other choice is to ask every time.
3. **An add already waiting or kept for that ISBN.** Recommended: settle it on
   the volume with no new copy, unless it was bought, in which case the purchase
   keeps its line and takes a copy as it does today. The other choice is to
   leave the add for the owner to withdraw.
4. **Owned volumes.** Recommended: they can be matched from a scan, but get no
   editor, because owned volumes have no card to tap today. The other choice is
   to give them an editor here, which makes the change larger.
5. **Light path?** Recommended: no, keep the design gate. A wrong match writes
   to the catalogue, and `design.md` lists open points about discovery and the
   loaders. The other choice is one approval for the proposal, design and tasks.
