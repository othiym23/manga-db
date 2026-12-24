# Proposal: shop-doujinshi-covers

Change issue: #521, with #449 (owner, 2026-12-24: one change for both, right
after shop-checkout-polish).

**Light path recommended** (docs/workflow.md § The light path): the proposal,
the spec delta, a short `design.md` and `tasks.md` are approved together at one
gate. No `plan.md`. **No migration** (design D1). No NDL request.

## Why

The owner entered 同人誌 covers during doujinshi-entry part two's Gate 4, and
asked on 2026-12-24 to see them in the shop (#521). The shop shows no 同人誌
cover anywhere today: the market's 同人誌 cards (`renderDoujinshiCard`,
app/shop/lists.js:352-377), the 同人誌 matches in 検索 and circle browsing's
rows (app/shop/search.js:157-170, 340-365) draw text only. At a 即売会 the cover
is what the owner recognizes on a table, more than the title.

#449 is the rest of the UI audit's 検索 finding. Matches with a copy row already
draw the full list card (search.js:153-156). The `owned` and `add` matches are
still plain rows with a title, ISBN and status (search.js:157-170).

Both issues ask for one helper that chooses and draws a row's cover and mark,
building on lists.js's `addImage` (lists.js:383-412), which shop-checkout-polish
exported for the 会計 board (its design D4).

## What Changes

- **同人誌 covers, wherever a 同人誌 is shown:**
  - the market's 同人誌 cards;
  - 検索's 同人誌 matches;
  - circle browsing's rows;
  - the 会計 board's 同人誌 lines (owner question 3).

  The cover is the 同人誌's main `同人誌_書影`. With none, there is no image and
  no placeholder. Tapping a clear cover shows it full size, as a book's does.

- **Adult covers blurred:** a cover whose 成人指定 has JPRO code 03 or 04
  (成人向け（性）, 成人向け（暴力）) is blurred until tapped, as in the entry
  form (doujinshi-entry D22). How long it stays clear is owner question 2.
- **Offline:** the device saves 同人誌 covers with the list's images at sync, so
  they show with no network (owner question 1). A cover just entered on the
  device shows from the photo waiting there until it is uploaded, including
  after its entry is sent and before the upload succeeds (D4).
- **検索's `owned` matches:** the volume's main 書影 (else Amazon's image for a
  978 ISBN) and its 結合商標. They are read from the device when saved there,
  else from the network, as the scan's owned result does.
- **検索's `add` matches:** Amazon's image by the ISBN, online only and never
  stored, as the adds list and the board's ISBN-only lines show it.
- **One helper** (D2) chooses each row's cover, mark and blur, and draws them,
  for the list cards, the board lines and the 検索 and circle rows.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: ADDED "A 同人誌's cover is shown with it", "同人誌
  covers are kept on the device", "An adult 同人誌 cover is blurred until
  tapped" and "検索's owned and add matches show a cover".

ADDED, not MODIFIED. "Search by title", "Browse circles" and "Shopping presets,
the market for 同人誌" say what is listed, not how it looks, and nothing here
contradicts them. "An adult cover photo is blurred in the form" is left alone:
the active change doujinshi-photo-fixes modifies it, and two changes modifying
one requirement would drop one's text at archive (docs/workflow.md).

## Impact

- `app/shop/cache.js`: a new snapshot source for the main 同人誌 covers; their
  images join the list's in the saving pass and in what pruning keeps.
- `app/shop/lists.js`: the shared helper; the 同人誌 card's cover.
- `app/shop/search.js`: covers on the `owned`, `add` and 同人誌 rows, and on
  circle browsing's rows.
- `app/shop/cart.js`: the board's 同人誌 lines draw through the helper.
- `app/shop/sync.js`: a cover's waiting photo learns its 同人誌's server id
  (D4).
- `app/shop/app.js`: the saving pass, and a tap shows the new rows' covers full
  size.
- `app/shop/index.html`, `app/shop/shop.css`: the row layouts and the blur.
- `app/shop/i18n.js`: one label, 「表紙を表示」, for the #423 label pass.
- Tests: `tests/app/test_shop_cache.py`, and stack tests in
  `tests/deploy/test_shop_stack.py` and `test_shop_doujinshi_entry.py`.
- `deploy:sync` only. No migration, no Storage policy change, no IndexedDB
  version change (the `photos` store exists: idb.js:12, 50).

**Relies on:** ADR-003 (Storage behind aal2: supabase/storage/setup.sql:20-34),
ADR-010 (同人誌 and their circles), docs/domain/doujinshi.md "Adult designation"
(the JPRO codes). No new Japanese identifier and no glossary row.

## Non-goals

- Editing or replacing a 同人誌's cover in the app (owner, 2026-12-24: crop and
  rotate in Photos, then pick the result).
- Covers in 購入履歴: its lines show no book covers either.
- Covers that are not the main one.
- #512 (an object left in Storage when its attach is refused).

## Owner questions

Answered 2026-12-24: the owner approved the gate, taking the recommendation on
each question below.

Recommendation first in each.

1. **Which 同人誌 covers the device saves.**
   - **(a, recommended)** Every 同人誌's main cover, at every sync, with the
     list's images, counted in the image line. There are few of them: the 47
     loaded from Airtable (doujinshi-loads' census), plus those entered since.
     Saved at 600 px, they come to a few MB (the size isn't measured yet; D3).
   - (b) Only the wanted ones (the market list) at every sync. The rest would be
     saved only after 「表紙を保存」, as owned book covers are, and otherwise
     shown online only.
   - (c) None saved: shown only online. Circle browsing and 検索 at the venue
     would then show no covers when the network is down.
2. **How a blurred cover behaves on a list.**
   - **(a, recommended)** A tap shows that 同人誌's cover clear everywhere it
     appears, until the app is next opened. A tap on a clear cover shows it full
     size, as on any card.
   - (b) As in the form: each tap toggles the blur, and an adult cover is never
     shown full size.
   - (c) (a), plus a ☰ switch 「成人向けの表紙をぼかす」, on by default, to
     show every cover clear for a while at the market.
3. **The 会計 board's 同人誌 lines.** Should they show the cover too? The issues
   don't name them, but book lines on the board already show theirs.
   - **(a, recommended)** Yes, through the same helper (D8).
   - (b) No.
