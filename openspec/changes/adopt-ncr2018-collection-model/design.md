# Design: adopt-ncr2018-collection-model

Status: **stub**. Per `docs/workflow.md` §2, this file is written with the
superpowers brainstorming skill after Gate 1 (proposal and spec deltas
approved). It will replace this stub.

Decisions already made, to carry into the design:

- Names follow NCR2018 for the taxonomy of published materials, and
  publisher-trade terms only where NCR2018 has none (owner, 2026-12-04). Draft
  ADR-004 to record this.
- 巻 hangs off 表現形, numbered per edition type (proposal).
- 紙単行本 and 電子単行本 are views filtered on キャリア種別 (proposal).

Open questions for the design step:

- The full column-by-column mapping from the 2026-12-04 Airtable export to the
  new tables.
- How a discovery-created 個別資料 is marked, so that the insert-time `pending`
  rule can be enforced without blocking the owner's later edits.
- Classification: table and column names for the vocabulary, term and assignment
  tables (SKOS-derived, unless a sourced Japanese term exists), and the seed
  terms for 対象利用者. JPO ジャンルコード is still unread: the JPRO manual
  returns 403 to automated fetches, and the owner can download it.
- Leave room for later additions without building them: an advisory degree and
  note on assignments, and mappings between terms in different vocabularies.
- The test image: `supabase/postgres` (ships pgTAP; ICU unverified) versus
  `postgres:17` with `postgresql-17-pgtap` installed.
- Contents: the representation of a chapter range (a numrange column versus two
  numeric columns), how coverage and gaps are computed (`range_agg` over
  `nummultirange`), and how the loader turns Airtable's 電子単行本
  `last chapter` values into explicit ranges. The loader derives each range's
  start from the previous volume. Decimals become `unclassified` extras, and
  ambiguous starts are flagged for the owner.
