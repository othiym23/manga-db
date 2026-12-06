# Proposal: source-glossary-identifiers

## Why

The owner's glossary review on 2026-12-05 (the verification gate of
`adopt-ncr2018-collection-model`) found three schema identifiers whose terms the
cited sources do not support:

- **付録.** NCR2018 defines 付録 as a relationship designator only between 著作
  (#C.1.1.4) and between 表現形 (#C.1.2.4). At the 体現形 level, #C.1.3.4 lists
  only 付属・付加 (体現形), "accompanied
  by": 「記述対象とともに刊行された体現形。
  その内容に関する関連を伴わない。」 The table links a bonus 体現形 to the
  体現形 it was issued with, which is the 付属・付加 relationship.
- **個人.名前 and 個人.名前カナ.** Neither term has a source. NCR2018 calls a
  person's chosen name the 優先名称 (#6.1), records its reading with it
  (#6.1.5), and NDL's 個人に対する典拠形アクセス・ポイントの選択・形式基準 names
  that element
  優先名称の読み (§3-2-2).
- **連載状況 and its values 連載中, 完結, 打ち切り, 休載.** No standard covers
  serialization status. NCR2018 has only 刊行頻度 (#2.13), ONIX's publishing
  status list has no ongoing/completed values, and no authoritative source
  defines 打ち切り. ADR-004 says an identifier stays English until a sourced row
  exists.

Nothing is deployed yet. After the deploy change, every rename needs a migration
and touches live data, so this is the cheapest moment.

## What Changes

- Rename the table **付録** to **付属・付加**, with its constraint, index,
  trigger and comment names.
- Rename **個人.名前** to **優先名称** and **個人.名前カナ** to
  **優先名称の読み** everywhere they are used (views such as `unknown_関連`,
  tests, fixtures).
- Replace the enum type **連載状況** and the column **著作.連載状況** with
  **`serialization_status`**, values `ongoing`, `completed`, `cancelled`,
  `hiatus`, default `ongoing`. The Japanese
  words 連載中, 完結, 打ち切り and 休載
  remain UI labels only; they are no longer identifiers.
- Update the routine-discovery source list (`discovery_sources`) to exclude
  `completed` and `cancelled`.
- Glossary: add rows for 付属・付加, 優先名称 and 優先名称の読み with sources;
  move the Schema column off 付録, 名前, 名前カナ and 連載状況; mark the
  連載状況 rows as unsourced UI labels. Record ヘンジャ as an alternative
  reading of 編者 (ヘンシャ stays, citing 精選版日本国語大辞典).
- Regenerate `manga.sql`. Amend ADR-001 §10 (it names the 名前カナ field).
- 結合商標 stays: the review sourced it to 商標法 §2(1) and the 特許庁
  商標審査基準〔改訂第17版〕.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/classification`: the serialization-status requirement uses
  `serialization_status` and its English values.
- `catalog/contents`: the bonus-item requirement becomes 付属・付加.
- `catalog/discovery-bookkeeping`: routine discovery excludes `completed` and
  `cancelled` works.
- `catalog/collection-model`: adds a requirement that each 個人 has a 優先名称
  and a katakana 優先名称の読み (today unstated in the specs, enforced only by
  the column types).

## Japanese identifiers introduced

| Identifier     | Glossary row (to add) | Source                                                                                            |
| -------------- | --------------------- | ------------------------------------------------------------------------------------------------- |
| 付属・付加     | 付属・付加            | NCR2018 付録C.1 #C.1.3.4 (JLA PDF 2025-05, PDF page 11)                                           |
| 優先名称       | 優先名称              | NCR2018 §6.1, §6.1.1                                                                              |
| 優先名称の読み | 優先名称の読み        | NCR2018 §6.1.5 (「あわせてその読みを記録する」); NDL 個人に対する典拠形アクセス・ポイント… §3-2-2 |

Identifiers removed: 付録 (table), 名前, 名前カナ, 連載状況 (type and column),
and the enum labels 連載中, 完結, 打ち切り, 休載.

ADRs relied on: ADR-004 (naming authority; English until sourced), ADR-005
(migrations and snapshot), ADR-006 (natural keys; the 個人 key is unaffected).
Domain docs: `docs/domain/glossary.md`, `docs/domain/bibliographic-data.md`
(readings).

## Non-goals

- 合冊刊行 ("issued with", two 体現形 in one carrier) or any other new
  relationship.
- 異形名称 (variant names) for 個人. Pen names stay as they are (credit-level
  names in 関連).
- An app or UI. Where the Japanese labels for `serialization_status` live is a
  design question; no screens are built here.
- Renaming other English identifiers, or anything the review left `verified`.
- Data loading: the 個人 and 著作 loaders don't exist yet.

## Impact

- Migrations: `20261206000100_collection_model` (連載状況, 個人),
  `0300_contents` (付録), `0400_credits` (views using 名前), `0600_discovery`
  (`discovery_sources`), and the generated `manga.sql`. Whether to edit them in
  place (nothing is deployed) or add one rename migration is a design decision.
- pgTAP tests 020, 030, 035, 040, 060, 090 and
  `tests/tooling/test_repo_tasks.py` (a fixture names 個人.名前).
- `docs/domain/glossary.md`, ADR-001 §10. Main specs change only through the
  archive.
- Loaders: none affected (the publisher and store loaders don't touch these
  tables).
- Issue #26: settles its 付録, 連載状況 and 編者 items.
