# Proposal: rename-yomi

## Why

シリーズ, 著作 and 表現形 store a katakana sort reading in a column named ヨミ.
That is JPRO's trade-data field label (【書名ヨミ】, 【著者名ヨミ】). The
cataloguing standards write 読み: NCR2018 §6.1.5 (「その読みを記録する」) and
NDL (読みの基準; the element 優先名称の読み). ADR-008 ranks a standard above a
trade standard, and the schema already uses 読み in 個人.優先名称の読み. The
owner decided the rename on 2026-12-06 (#26).

## What Changes

- One migration renames the column ヨミ to 読み on シリーズ, 著作 and 表現形. No
  view, function or comment names the columns, so nothing else is recreated.
- The glossary's 読み row lists the three columns. The ヨミ row stays, as JPRO's
  field label for reading JPRO data, with no schema column.
- `010_collection_model.test.sql` inserts use the new name.

## Non-goals

- NCR-qualified names such as 優先タイトルの読み. NCR2018's element names for
  title readings are not yet checked, and 著作's title column is still English.
  This is left on #26.
- Any change to the `katakana_text` domain or to readings' content.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. No spec names the column, so the change sets `skip_specs: true`.

## Japanese identifiers

| Identifier | Glossary row                    |
| ---------- | ------------------------------- |
| `読み`     | 読み (NDL 読みの基準), existing |

## Impact

- A new migration, `supabase/migrations/20261206001300_rename_yomi.sql`, and a
  regenerated `manga.sql`.
- `supabase/tests/010_collection_model.test.sql` and a new pgTAP file.
- `docs/domain/glossary.md` (the 読み and ヨミ rows).
- Relies on ADR-008 and ADR-005. Issue: #26 (it stays open for its other
  questions).
