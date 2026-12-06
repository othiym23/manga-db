# Design: source-glossary-identifiers (stub)

Written at the propose step. Step 2 (brainstorming) replaces this file.

## Decided

- The new terms and their sources are fixed by the owner's 2026-12-05 glossary
  review: 付属・付加 (NCR2018 #C.1.3.4), 優先名称 and 優先名称の読み (NCR2018
  #6.1, #6.1.5; NDL §3-2-2), and English `serialization_status` with values
  `ongoing`, `completed`, `cancelled`, `hiatus` (ADR-004: no source exists).
- `serialization_status` stays an enum (a stable vocabulary, per CLAUDE.md).
- 結合商標 and the 編者 row's reading ヘンシャ stay.

## Owner decisions at Gate 1 (2026-12-05)

1. **A rename migration**, not edits in place: the schema as merged in
   `adopt-ncr2018-collection-model` stays in the history.
2. **A label table** holds the Japanese display labels for
   `serialization_status`.
3. **Names are all English or all Japanese.** A table, column or other name
   doesn't mix the two languages, except for conventional suffixes such as `_id`
   and `_fk` (so `体現形_id` is fine). For this change, that decides the column
   names inside 付属・付加. Its wider reach is a design question.
