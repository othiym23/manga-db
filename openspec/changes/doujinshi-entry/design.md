# Design: doujinshi-entry (stub for Gate 1)

Step 2 (superpowers brainstorming) replaces this file after Gate 1.

## Decided by the proposal

- One database function records the whole entry, idempotent by operation id,
  following `record_purchase` and `choose_add_new_work` (a later call names an
  earlier write by its operation id).
- No 購入 for event purchases (owner, Gate 1 answer 1): the copy's status is set
  directly, and a `purchased` copy takes the event's date as its purchase date.
  The 会計 board and the purchase function are untouched.
- Statuses `pending`, `want`, `purchased`, `shelved`; `purchased` by default
  when the date is today.
- Cut line (answer 7): the plan orders the entry and copy first, the cover photo
  second, so the core can deploy alone.
- The cover goes to the existing private bucket `doujinshi_cover_image` and the
  `同人誌_書影` table, after the entry is recorded.

## Open for the design

- **Object paths.** The loader uses `<row id>/<sha256>.<ext>`; the device
  doesn't know the row id offline. Upload after the entry is recorded (the id is
  then known), or use `entry/<op id>/<sha256>.<ext>`? #311's loader writes the
  same table, so both should follow one rule.
- **Photo size and format** on the device (long edge, JPEG or WebP quality),
  against device storage on iOS and the PWA's image cache.
- **Where the form lives:** a sheet over the market preset, or its own view.
- **How the device shows an entry before sync:** a local row merged into the
  cached `同人誌_一覧` and `doujinshi_purchase_list`, replaced by id after sync.
- **The new circle's access point** when two entries queued offline create the
  same name: the second gets `(2)`, or reuses the first by name and reading?
- **Arguments kept stable for #305**: named JSON arguments, so a later 巻次 or
  JAN is an optional key.
- **Where a copy was bought.** With no 購入, a copy has no store. Its
  同人誌's event is where the book was _published_, so a 既刊 bought at C109 but
  published at C107 records nothing saying "bought at C109". A candidate: read
  it from the purchase date falling within C109's days (`即売会_回次_開催`),
  which needs C109's schedule entered; otherwise a link from the copy to the
  iteration it was bought at (a side table, which would need a glossary row).
- **A 既刊's publication date.** The form's date is the event's day, which is
  right for a 新刊. For a 既刊 it is the purchase date, not the publication
  date: should the form leave `publication_date` blank (or ask) when the book is
  a 既刊?
- **The time of a `purchased` copy's purchase date** (`timestamptz` from a
  date): the start of the day or noon in Asia/Tokyo, or the device's clock when
  the date is today.
- **The copy's origin** (spec catalog/provenance): no listed source fits an app
  entry, so the copy would fall to `manual`. Add a source for it (a provenance
  delta), or accept `manual`?
- **`pending` 同人誌 on the market preset.** `doujinshi_purchase_list` lists the
  statuses `purchase_list` does, which leave `pending` out, so an announced book
  is shown only in circle browsing. Is that enough at the event?
- **Does C109 have a schedule row on euterpe?** C109 runs three days (owner,
  2026-12-22). Without a `即売会_回次_開催` row the form falls back to "today",
  which still works at the event, but offers no days. Confirm before the trip
  (Claude can't reach euterpe). Event entry is deferred, so a missing row is
  added in Studio, or by this change's migration if the design says so; its
  dates need a source (Comiket's own announcement).
- **Iteration schedules on the device:** `cache.js` doesn't sync
  `即売会_回次_開催` yet; the form needs it for the event's days.
- **Open findings on the files touched** (docs/workflow.md rule 6): to be
  listed.
