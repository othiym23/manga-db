# Doujinshi: events, circles and adult designation

Status: draft

Last verified: 2026-12-13

This file covers the terms for 同人誌即売会 and their circles, and the
categories Japan uses to mark adult publications. It was researched for the
`doujinshi` change (#66), at the owner's request (Gate 1 answers Q7 and Q8,
2026-12-13). Glossary rows are in `glossary.md`, section "Doujinshi, events and
adult designation". Distribution through 同人ショップ is not covered yet.

## Controlling authorities

No standards body governs doujinshi terminology. Neither NDL nor JPRO has terms
for events or circle placements, though NDL catalogues events as 団体. The
sources rank as ADR-008 orders them:

1. **NCR2018 第8章 (団体), for an event's attributes.** NCR2018 treats a
   「会議、大会、集会等（展示会、博覧会、祝祭等を含む）」 as a 団体 (§8.1.3.1E).
   It records the name without the number, place or year (§8.1.4.1D). Those are
   separate elements: **回次**, 「一連の会議、大会、集会等の番号付け」
   (§8.6), **開催地** (§8.3.3.1) and **開催年** (§8.5.3.4), with a specific date
   when two events of one name fall in one year. COMIKET 109 is then the
   団体 コミックマーケット with 回次 109. NDL already holds authority records
   for its organisers: コミックマーケット準備会 00542776 and コミケット 00288767
   (#65).
2. **JPRO, for the adult designation.** The 【成人指定】 field (B0610) is the
   trade's registry standard (see "Adult designation" below).
3. **コミックマーケット準備会's published documents, for doujinshi trade
   usage:** its サークル参加申込書セット, コミケットアピール and マニュアル.
   COMIKET is the largest event, and its documents are dated, public and
   consistent from one edition to the next. They supply 即売会, 頒布物,
   配置場所, 参加日 and 成年向け. Other events' usage (COMITIA, for example) is
   checked against them when it differs.

NCR2018 has no word for an event's exact days: 開催年 is a year, with a date
added only to tell two events apart. Comiket's own documents say 日時 and 場所
(C108申込書セット, 参加のご案内: 「日時：2026年8月15日(土)～16日(日)」,
「場所：東京国際展示場（東京ビッグサイト…）」). A column for the days stays
English unless a sourced term is found.

## Events and circles at COMIKET

From コミックマーケット準備会's documents (retrieved 2026-12-13):

- COMIKET calls itself 「アマチュアの為の展示即売会」, and its organiser speaks
  of 「主催する即売会・イベント等」 (C108申込書セット).
- An edition is numbered: 「コミックマーケット108」, held 2026-08-15 to 16 at
  東京ビッグサイト (C108申込書セット). COMIKET 109 is the winter 2026 edition.
- A circle's table has a **配置場所** code and a **参加日**:
  「配置場所: め-01a」, 「2日目(17日)」 (C106アピール p. 8). Genres are assigned
  to days, and the 配置日 may change (C108申込書セット).
- What a circle sells is its **頒布物**. Anything not submitted at an earlier
  COMIKET counts as COMIKET's 「新刊」 for the sample-copy rule (C106アピール
  p. 7).

## Adult designation

Japan has no statutory age-rating scale for books. What exists:

- **Law:** 刑法175条 forbids distributing obscene material outright. Tokyo's
  青少年の健全な育成に関する条例 has two categories, and both mean "not for
  under-18s":
  - **指定図書類** (第8条, 第9条): titles that Tokyo designates as 不健全, one
    by one, on its 審議会's advice. They may not be sold to minors.
  - **表示図書類** (第9条の2): titles that the publisher has itself labelled
    unsuitable for minors. Stores must display them apart (区分陳列).

  Source: 文京区, 不健全な図書類の規制(都条例),
  <https://www.city.bunkyo.lg.jp/b022/p002365.html> (retrieved 2026-12-13).
  `classification.md` covers 区分陳列.

- **Trade, printed mark:** 出版倫理協議会's 「成年コミック」 mark (since 1991;
  `classification.md`, glossary 成年コミック). The schema already records it as
  `体現形.成年コミック`.
- **Trade, registry:** JPRO's 【成人指定】 (B0610) records whether a title is
  adults-only, and optionally why: 00 指定なし, 01 成人指定（理由明記なし）,
  02 成人向け, 03 成人向け（性）, 04 成人向け（暴力）, 05 成人向け（薬物）,
  06 成人向け（言語）. The default is 指定なし (JPROマニュアル p. 35 and pp.
  53–54). JPRO registers 小口止め (sealed fore-edge) as a separate field,
  usually alongside 成人指定.
- **COMIKET:** COMIKET's rule is binary. A circle marks a work 成年向け itself,
  for 「「青少年条例」が自主規制の対象とする図書類」, which are
  the 表示図書類 above. It checks ages and sells such works to no one under 18.
  Circles declare whether they have 成年向け頒布物 at check-in (C106アピール pp.
  7, 17).
- **Cataloguing:** NCR2018 records a rating under 対象利用者 (§4.21), with
  examples such as 「映倫: R18+」 (`classification.md`).

**R-15 has no basis in any of these.** No law, JPRO code or COMIKET rule has a
15+ category for books. "R-15" is shop and platform usage for mild sexual
content. pixiv百科事典 notes that manga has no legal R-15 restriction
(<https://dic.pixiv.net/a/R-15>, a secondary source, retrieved 2026-12-13). Film
is different: 映倫 does rate R15+, and NCR2018 cites its ratings.

**What the schema does** (owner decisions, Gate 1 of the `doujinshi` change,
2026-12-13): a 同人誌's designation is one of a small vocabulary. Each value
carries its JPRO B0610 code, which is what a JPRO export sends, and an informal
name, the label the owner filters covers by. There is one row per value the
owner filters on:

| Value            | B0610 | Informal name | Note                                                          |
| ---------------- | ----- | ------------- | ------------------------------------------------------------- |
| 指定なし         | 00    | All ages      | JPRO's value                                                  |
| 指定なし（R-15） | 00    | R-15          | A local value, not JPRO's: exported as 00                     |
| 成人向け（性）   | 03    | R-18          | JPRO's value; COMIKET's 成年向け rule concerns sexual content |
| 成人向け（暴力） | 04    | R-18G         | JPRO's value, the nearest to R-18G; for future use            |

Airtable's `All ages`, `R-15` and `R-18` load as the first three rows. Airtable
has no R-18G value, so nothing loads as 成人向け（暴力） yet: the row is there
for future use. Like R-15, R-18G is shop and platform usage, not a legal or JPRO
category, so JPRO's 04 成人向け（暴力） is only its nearest value. JPRO's other
values (01, 02, 05, 06) can be added as rows when needed.
