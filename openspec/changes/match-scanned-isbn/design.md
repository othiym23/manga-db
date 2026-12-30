# Design: match-scanned-isbn

Stub for Gate 1. The brainstormed design replaces it before Gate 2.

## Decided so far

- **One server function does the write,** rather than the app updating 体現形
  directly. Setting the ISBN and settling its adds have to succeed or fail
  together.
- **It is a compare-and-set:** the write names the ISBN the app showed, and is
  refused if the volume now has another. The status and メモ writes work the
  same way.

## Open for Gate 2

- **Where the picker sits:** inside the scan result or in a sheet, and what a
  row shows so that a 通常版 and a 特装版 can't be confused.
- **The search text:** empty, or the last title searched.
- **Copies when an add is settled.** `apply_add` gives an owned volume a new
  `duplicate` copy when an unbought add meets it. Here the owner is naming the
  book, not adding one, so the add should take an existing copy.
- **An add not yet sent** from this device, or sent from another one after the
  match.
- **The old number after a correction.** Discovery skips an ISBN recorded as
  seen. If the old number belongs to a volume not yet catalogued, leaving it
  recorded hides that volume.
- **The Airtable loaders.** An ISBN set here counts as an edit in Postgres, so
  later Airtable changes to that 体現形 are reported and not applied.
  `ingest.note_isbn_set` avoids this for the worker's writes. #126 (a new
  Airtable copy of a volume whose ISBN was set later makes a parallel 体現形)
  becomes more likely, and may need to go first.
- **Paper only.** A printed barcode is never a digital volume's, but the
  device's `isbn_holding` rows don't say which volumes are digital.
- **What 「元に戻す」 does** to an add the match settled.
