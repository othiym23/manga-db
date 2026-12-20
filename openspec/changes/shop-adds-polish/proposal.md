# Proposal: shop-adds-polish

Light path: one owner approval covers this proposal, the spec deltas,
`design.md` and `tasks.md`. There is no `plan.md`; `tasks.md` is the plan.

Issues: #331 (a kept add shows only its ISBN; the main part), #330, #325, #326,
#327, #328, #329, #332 and #333. All are the owner's findings from the phone on
2026-12-19, after #320 (`settle-kept-adds`) was deployed. Related: #74 (the
cover-image source), #281 and #309 (`settle-kept-adds`), #314 (a busy sync pass
is not retried).

## Why

The owner, 2026-12-19: "the biggest problem with the current adds view is that
without a title, an image, or an author, it's impossible to tell which publisher
to choose. given the lag between adding something to the queue and getting the
result back from the worker, I'd either have to stand around and wait ... or
take a picture of the book in question, because I can't decide the publisher
from the ISBN alone."

The worker already has NDL's record when it keeps an add. It reads the title,
creators and publisher as printed (`scripts/discover/adds.py`, `describe` and
`_one_publisher`). But `keep_add` stores only the reason, the detail and the
matching 出版社, so the card shows the bare ISBN. Around that, the add list has
smaller faults the owner hit on the same evening:

- a sent add reads 処理待ち until the owner taps 同期 (#330);
- there is no pull to sync (#325);
- an English detail, "2 publishers", shows in the Japanese UI (#326);
- 再照会 looks like a third 出版社 (#327);
- 同期 wraps to two lines at phone width (#328);
- English "Queued" means two things on one card (#329);
- the camera light stays on after leaving the scan view, a regression from #287
  (#332);
- buttons are different sizes, and the status label looks like a small button
  (#333).

The trip leaves around 2026-12-25, and the shop app is what the owner will use
there.

## What Changes

- **A kept add carries what its record said (#331).** When the worker keeps an
  add after reading one NDL record, it stores the record's title with its 巻,
  its creators and its 出版者 as printed, and `shop_add_state` exposes them.
  This needs one new migration (table `shop_add_found`, a new optional argument
  on `keep_add`, a new view column), a worker change and pgTAP tests.
- **The add card shows it.** The card shows the record's title, creators and
  出版者 under the add's own ISBN, title and note. The owner's own title is
  kept, because it is their words; the record's facts are evidence for the
  choice.
- **The worker's "N publishers" detail is not shown (#326).** The record's
  出版者 line and the 出版社 buttons already say it.
- **The 出版社 choices get a row of their own (#327),** under 「出版社を選ぶ」.
  再照会 and 取り下げる go in a separate row, and 再照会 is a plain button, not
  pastel.
- **The app syncs again by itself while an add waits (#330).** While the app is
  visible and any sent add reads 処理待ち, it syncs every 30 s, and it stops
  when no add waits.
- **Pull down to sync (#325).** Pulling the page down from the top runs the same
  sync as 同期, with an indicator. It is off while the scan view, with its
  camera, is shown.
- **The outbox row fits a phone (#328).** Each label stays on one line with its
  count, and 同期 is never broken.
- **A distinct English label for an add waiting on the worker (#329):** "Waiting
  for lookup", which no longer clashes with the status "Queued".
- **The camera is released as soon as the owner leaves the scan view (#332),**
  and the scan view asks for it again on return (iOS may prompt each time). This
  replaces the main spec's "turn the camera off without giving it up" (#277),
  which iOS can't do: it keeps the light on while the stream is held. The owner
  chose battery and the light over the prompt (2026-12-19).
- **No duplicated values on the cards touched:** the scan result drops its own
  ISBN line when a card follows, and an add card drops a record title that
  repeats the owner's (owner, 2026-12-19: "eschew duplication when possible").
- **Optional, if time allows: an Amazon cover on add cards,** loaded by the
  phone straight from Amazon's image host by ISBN-10, online only, never stored
  by the app. Its URL pattern was checked live on 2026-12-20 (design D13): it
  serves covers by ISBN-10, and a 1 × 1 placeholder when it has none.
- **One button size, and statuses as labels (#333).** A shared button rule in
  `shop.css` gives every button in a row the same height, padding and radius. A
  copy's status on a card is plain text, not an outlined pill.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`:
  - modified: "Kept adds ask for the owner" (from `settle-kept-adds`), "Scan a
    barcode" (as `receipt-details` left it) and "Japanese first";
  - added: sync repeats while an add waits, pull down to sync, the outbox row at
    phone width, and button sizes and status labels.
- `catalog/volume-drafts`: added: "A kept add carries what its record said".

**Archive order.** `settle-kept-adds` and `receipt-details` are merged, but
their spec deltas are not archived yet. This change modifies requirements that
they add or change, so it is archived after both.

## Non-goals

- **A required cover image.** Title, creators and 出版者 are the requirement;
  the Amazon cover is optional (`design.md` D13). The wider cover-source
  question stays in #74.
- **The worker choosing the 出版社 itself** when NDL marks one name as 発売
  (distributor). Deferred by the owner, who wants the 出版社 that publishes the
  シリーズ (レーベル); see `design.md`, Owner's answers, for the follow-up.
- **Translating the worker's other details** ("several works", "volume unclear",
  "N records" and so on), and the wider wrapping and label-length polish. The
  owner wants a separate polish pass for both.
- **Retrying a sync pass skipped because another tab holds the lock (#314).**
  The repeat in #330 re-tries one while an add waits. The general fix stays in
  #314.

## Impact

- `supabase/migrations/<new>_shop_add_found.sql` (after `20261220000200`),
  `supabase/tests/310_add_processing.test.sql`, `manga.sql` (regenerated).
- `scripts/discover/adds.py` and `tests/discover/test_adds.py`.
- `app/shop/adds.js`, `app.js`, `scan.js`, `i18n.js`, `shop.css` and
  `index.html`; `tests/deploy/test_shop_stack.py`.
- `deploy/README.md`: a new step. `deploy:migrate` goes before `deploy:sync` and
  the worker rebuild, because the new worker calls `keep_add` with five
  arguments. The old worker runs on the new schema.
- **ADRs:** ADR-006 (the new table has no nullable column; rule 3), ADR-005 (a
  new migration), ADR-007 (the worker's write stays in its serializable
  transaction), ADR-012 (no new NDL client or request). No ADR changes.
- **Domain docs:** `docs/domain/glossary.md`, 出版者 (publisher as printed),
  already sourced. No new Japanese identifiers besides `出版者`, which `体現形`
  already uses.
- **Overlap:** #272 (`private-app-icons`) also edits `app/shop/index.html`, in
  `<head>`. Whichever merges second rebases.
