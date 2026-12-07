# Design: rename-yomi

## Intent

Use the standard's word for the reading column (owner decision 2026-12-06, #26).

## Decisions

1. **One migration, three `ALTER TABLE … RENAME COLUMN ヨミ TO 読み`.** Nothing
   else depends on the columns by name. `manga.sql` has no view, function body
   or comment that names them, so no other object is recreated. Constraints on
   the columns come from the `katakana_text` domain, which has no column name.
2. **Glossary:** the 読み row's Schema cell lists `シリーズ.読み`, `著作.読み`
   and `表現形.読み`. The ヨミ row keeps its JPRO definition, gets an empty
   Schema cell, and gains a note: "JPRO field label; the schema
   uses 読み (ADR-008)."
3. **Test:** a new pgTAP file, `130_rename_yomi.test.sql`, with `hasnt_column`
   on ヨミ and `has_column` on 読み for each table (6 assertions), plus a
   `col_type_is` check that each 読み is still `katakana_text`.

## Approaches considered

- **Leave ヨミ** and record JPRO as its authority: this contradicts ADR-008's
  ranking and 優先名称の読み. Rejected.
- **NCR-qualified names now** (優先タイトルの読み): these need sources not yet
  checked. Deferred on #26.

## Left to the builder

The test's description wording.
