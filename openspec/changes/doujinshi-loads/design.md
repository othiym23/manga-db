# Design: doujinshi-loads (stub for Gate 1)

Replaced after Gate 1: by a short design on the light path, or by superpowers
brainstorming on the full one.

## Decided by the proposal

- The 同人誌 step joins `IMAGE_STEPS` and stores covers through
  `storage.Images`, into `doujinshi_cover_image`, as the volume step stores
  書影 (`is_main` written only at insert).
- 作家 is not loaded; a 作家 outside the 同人誌's circles is reported.

## Open for the design

- **Object paths** shared with #312 (`doujinshi-entry`), whose app uploads can't
  know the row id offline.
- **What a re-run does with a cover removed in Airtable**, confirmed against the
  volume step's ledger behaviour.
- **The 購入 → 同人誌 link field** (name and shape), once the owner adds it and
  the schema is exported again (owner question 1).
- **#223**, if the owner takes it into this change (owner question 4).
- **Open findings on `doujinshi.py` and `purchases.py`** (docs/workflow.md rule
  6): to be listed.
