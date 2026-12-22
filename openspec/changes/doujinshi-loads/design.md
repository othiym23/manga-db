# Design: doujinshi-loads (stub for Gate 1)

Step 2 (superpowers brainstorming) replaces this file. Gate 1 was approved on
2026-12-22.

## Decided by the proposal

- The 同人誌 step joins `IMAGE_STEPS` and stores covers through
  `storage.Images`, into `doujinshi_cover_image`, as the volume step stores
  書影 (`is_main` written only at insert).
- 作家 load as credits in the existing `同人誌_関連`, resolved through the
  ledger's 著者 → 個人 keys; no 個人 is created or matched by name. A 作家
  outside the 同人誌's circles is credited and reported.
- No purchase half: 同人誌 purchases are recorded in the app
  (`doujinshi-entry`).
- #223 is fixed here: a position taken by an owner-added circle link sends the
  loaded circle after the last position in use, reported.

## Open for the design

- **The credit table's shape.** `同人誌_関連` has `(同人誌_id, 個人_id)` as its
  key and `credited_name`. Add `display_order` (distinct per 同人誌, as on
  `同人誌_サークル`, deferred for reordering), a table comment and its `FD:`
  line. Is `credited_name` loaded from anything (Airtable has no such field)?
- **Role vocabulary.** Airtable gives no role. Options: no role column (a
  同人誌 credit means "made it"); a `関連指示子` column limited to 著作-level
  designators (著者, 美術制作者) with `unknown` for loaded rows; or a separate
  small vocabulary. A new designator value needs a sourced glossary row. Should
  credits move into `関連` if #305 makes a 同人誌 a volume of a 著作?
- **Person matching.** Only through the ledger
  (`ledger.target_keys(conn, "著者", "個人")`), as circle links resolve circles.
  A 著者 record the 著者
  step skipped (no name, no reading) leaves the credit unresolved. The order of
  steps (`著者` before `同人誌`) is already in `config.AIRTABLE_TABLES`; to
  confirm.
- **Search by artist.** Should the doujinshi lookup and `同人誌_一覧` match and
  show credited 作家? Not required by Gate 1; useful at the event.
- **#223's position rule** for credits too: an owner-added credit at a position
  the loader wants (same fix, same report).
- **What a re-run does with a cover removed in Airtable**, confirmed against the
  volume step's ledger behaviour.
- **Object paths** shared with #312 (`doujinshi-entry`), whose app uploads can't
  know the row id offline.
- **Open findings on `doujinshi.py`** (docs/workflow.md rule 6): to be listed.
