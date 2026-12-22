# Design: doujinshi-entry (stub for Gate 1)

Step 2 (superpowers brainstorming) replaces this file after Gate 1.

## Decided by the proposal

- One database function records the whole entry, idempotent by operation id,
  following `record_purchase` and `choose_add_new_work` (a later call names an
  earlier write by its operation id).
- A copy created offline is named on a purchase line by its entry's operation
  id.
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
- **Open findings on the files touched** (docs/workflow.md rule 6): to be
  listed.
