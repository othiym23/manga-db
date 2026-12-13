# Proposal: doujinshi

## Why

The trip's main purpose is Comiket 109 (ADR-003 roadmap, amended 2026-12-12),
yet no 同人誌 reaches Postgres. The loaders skip the Airtable 同人誌 table, and
the Postgres `同人誌` table is a placeholder from the early schema. It has free
text where a circle and an event belong, and no natural key (#18; exempted in
`000_harness.test.sql` until this change). The #66 checkpoint is met: the
loaders run on euterpe and the discovery worker runs daily. The shopping PWA
(#83), the main pre-trip deliverable, comes after this change, and everything
must be done by 2026-12-24. So this change must be small. It should do what
Comiket shopping needs and leave the rest for after the trip.

The owner answered the first round of Gate 1 questions on 2026-12-13 (comments
on #66). This revision follows those answers.

## What Changes

### Core: must land before the PWA

1. **The 同人誌 schema** _(M, about a day with pgTAP tests and `manga.sql`)_:
   - **Natural key (#18): title, サークル and event** (owner, Q2). The key is a
     stored, unique 典拠形アクセス・ポイント built from those three, the pattern
     ADR-006 §2 sets for bibliographic entities. The harness exemption
     for 同人誌 is removed. See "The key and 合同誌" below.
   - **サークル link:** a join table, so a 合同誌 can name several circles
     (owner, Q3). `circle_name` is dropped.
   - **Event relation (#65):** a 即売会 (COMIKET, COMITIA, …) and its numbered
     holdings: 回次, with 開催地 and 開催年 as NCR2018 §8 records them, and the
     days as dates. A 同人誌 links at most one holding, in a side table: a book
     sold only online or through shops has no row there, never a NULL (ADR-006
     §3). They replace today's `events` table and `同人誌.event_name`. The table
     names come from the new glossary rows and are settled at design.
   - **Adult designation:** JPRO's 成人指定 values replace the free-text
     `content_rating` (owner, Q8; see "Content rating" below). The owner filters
     doujinshi covers by it.
2. **Airtable 同人誌 loads** _(M–L, about a day)_. A new loader step, after
   サークル, loads each record as one 同人誌 with one `shelved` 個別資料 (owner,
   Q1: everything loaded before the trip is owned). The 個別資料 uses the
   exclusive FK (ADR-001 §4). The step also loads:
   - the サークル links;
   - the title, publication date, purchase link and notes;
   - the content rating, mapped to 成人指定;
   - the `Event` text, parsed into 即売会 and 回次 (`C107` → コミックマーケット
     107, `コミティア150` → COMITIA 150). What it cannot parse is reported,
     never dropped.

   Re-runs follow the existing ledger rules. Before the step is written,
   `airtable_schema.json` is re-exported and diffed (CLAUDE.md).

3. **The four records the owner moved from 紙単行本** _(S, about 2 hours)_.
   These are YORITA Miyuki's 彼女のくちづけ 感染するリビドー ①–③ and
   あのこがわたしを女にする. They load as 同人誌. The change also deletes their
   old 個別資料, 体現形 and 巻 on euterpe (owner, Q6), plus the 著作 and 表現形
   when nothing else uses them. It runs as one SERIALIZABLE transaction, with a
   dry-run report first. The loader keeps them today ("gone from Airtable; kept
   in Postgres").
4. **A doujinshi read surface for the PWA** _(S–M, half a day)_. The owner at
   `aal2` can do two things:
   - list wanted doujinshi, in a list separate from `purchase_list` (owner, Q4);
   - look up a doujinshi or circle by title or circle name (doujinshi have no
     ISBN), and see whether it is owned.

   The wanted list starts empty, because everything loads as owned. The owner
   adds wanted copies. The lookup is what prevents a duplicate purchase in a
   shop.

**Core total:** about 3 working days, plus the gates. To leave the PWA a week,
it has to be implemented by about 2026-12-17.

### Cut line A: take only if the core passes Gate 4 by about 2026-12-17, in this order

5. **Circle placements at an event** _(S, 2–3 hours)_. Each circle at a 即売会
   holding gets a 参加日 and a 配置場所 (`め-01a`), Comiket's own terms, so the
   PWA can sort the circles to visit. This comes first because it is the only
   extra that helps at C109 itself. It stays out of the core for two reasons:
   the owner calls it nice to have (Q5), and no Airtable field holds it. The
   owner would enter it by hand, and already has Comiket's web catalogue for
   placements.
6. **The Series link** _(S, about 2 hours)_. Airtable `Series` (→ 作品) fills
   `同人誌.著作_id` from the 作品 → 著作 ledger. Records with more than one
   Series are reported. Shopping doesn't need it.

### Cut line B: after the trip (filed as sub-issues of #66 at Gate 1)

7. **Credits through 作家** _(M)_. Airtable `作家` (→ 著者) becomes
   `同人誌_関連` rows. Function terms and pen names need their own design under
   ADR-009.
8. **Covers** _(M)_. Airtable `Cover` attachments go to `doujinshi_cover_image`
   as `同人誌_書影`, and the Storage check covers them. #74 doesn't block
   loading them, since they are Airtable attachments, but it decides how the PWA
   shows covers.
9. **Event detail:** the C109 catalogue as a 雑誌, and links to the organisers'
   NDL authority records (#65).
10. **Doujinshi in one shopping list with books** (#21). The durable, integrated
    design and its migration come after the trip (owner, Q4).

**Recommendation:** commit to the core (1–4). Take cut line A in order only if
the core passes Gate 4 by 2026-12-17. File cut line B at Gate 1.

### The key and 合同誌 (Q3)

ADR-006 rules out the obvious key. A row key on (title, サークル_id, event_id)
needs nullable FKs, and §3 forbids a NULL for a missing relationship. It also
holds only one circle. Three ways out:

- **Recommended: a stored 典拠形アクセス・ポイント as the key, with circles and
  the event in side tables.** It follows NCR2018: a creator's access point, then
  the title, then the event as a qualifier, with the first circle named as
  NCR2018 names the first creator. It is the same pattern as
  `サークル.典拠形アクセス・ポイント`. It allows 合同誌 now, has no NULLs, and
  passes the harness's key check. **Cost:** about 2 hours over a single circle,
  for the join table and its loader loop. The string can drift from the links:
  the loader builds it, and a check reports any 同人誌 whose stored access point
  differs from the one its links give.
- **One circle now, migrated later.** It saves the join table, but needs a
  nullable or sentinel event to stay in a row key, and a migration with data
  after the trip.
- **A primary circle in the row key, plus a join table for the others.** It has
  the same nullable-event problem, a "primary" Airtable doesn't record, and two
  places that name circles.

## Content rating (Q8)

The research is in `docs/domain/doujinshi.md`. In brief:

- Japan has no statutory age scale for books. Tokyo's ordinance knows only "not
  for under-18s": 指定図書類, designated by Tokyo, and 表示図書類, labelled by
  the publisher.
- COMIKET's rule is binary. Circles mark adult works 成年向け themselves, under
  the ordinance's 自主規制.
- Publishers print 出版倫理協議会's 成年コミック mark, which the schema already
  records on 体現形.
- JPRO's 【成人指定】 (B0610) is the one standard value list: 指定なし,
  成人指定（理由明記なし）, 成人向け, and 成人向け（性・暴力・薬物・言語）.
  - **R-15 is in none of these.** It is shop and platform usage.

Proposed: a `成人指定` column on 同人誌, using JPRO's seven values.

| Airtable   | 成人指定                                  |
| ---------- | ----------------------------------------- |
| `All ages` | 指定なし                                  |
| `R-18`     | 成人向け (no reason guessed)              |
| `R-15`     | no standard value: owner question 2 below |

## Japanese identifiers (Q7)

Neither NDL nor JPRO has the event terms. Proposed controlling authorities, in
ADR-008's order (details in `docs/domain/doujinshi.md`):

1. **NCR2018 第8章 for the event.** It treats a 会議、大会、集会等 (exhibitions
   and festivals included) as a 団体. Its elements are 回次 (§8.6), 開催地
   (§8.3.3.1) and 開催年 (§8.5.3.4).
2. **JPRO for 成人指定.**
3. **コミックマーケット準備会's published documents for doujinshi trade usage.**
   These are its 申込書セット, アピール and マニュアル: 即売会, 頒布物,
   配置場所, 参加日 and 成年向け.

This change adds eleven `unverified` glossary rows, with sources, in a new
section, "Doujinshi, events and adult
designation": 即売会, 回次, 開催地, 開催年,
頒布物, 配置場所, 参加日, 成年向け, 成人指定, 表示図書類 and 指定図書類. The
owner verifies them before the migration that uses them merges. Nothing found
names an event's days (Comiket writes 日時), so those columns stay English.
Since this authority order outlives the change, the design drafts it as an ADR
(or an ADR-008 amendment).

Japanese identifiers the core would use:

- **Existing rows:** 同人誌, サークル, 典拠形アクセス・ポイント, 個別資料.
- **New rows:** 即売会, 回次, 開催地, 開催年, 成人指定.
- **Cut line A only:** 参加日, 配置場所.

## Capabilities

### New Capabilities

- `catalog/doujinshi`: the 同人誌 entity. It covers:
  - the access-point key;
  - サークル links, 合同誌 included;
  - the 即売会 and holding relations, and the event link;
  - 成人指定;
  - the 同人誌 ↔ 個別資料 rule;
  - the read surface, with its separate wanted list.

### Modified Capabilities

- `ingestion/airtable-loaders`: these requirements change:
  - "Each source record has one defined target" gains 同人誌, as one `shelved`
    copy.
  - A new requirement covers parsing `Event`, with unparseable values reported.
  - Another new requirement maps content ratings to 成人指定.
  - "Pen names and circles load as links" gains the 同人誌 → サークル links.
  - A new requirement covers removing the four moved records' old rows.
- `platform/api-access`: the owner at `aal2` reads the doujinshi surface, and
  other roles cannot.

`catalog/collection-model` no longer changes: `purchase_list` stays books-only
(Q4). `openspec validate doujinshi --strict` cannot pass until the spec deltas
are written, which follows Gate 1.

## Impact

- **Schema:** one or two migrations. They:
  - reshape `同人誌` (key, 成人指定; `circle_name`, `event_name` and
    `content_rating` dropped);
  - add the サークル join table, the 即売会 and holding tables and the event
    link, replacing `events`;
  - add the read surface and its grants.

  pgTAP tests, the harness change and a regenerated `manga.sql` come with them.
  `同人誌` is empty on euterpe, so the reshape moves no data.

- **Loaders:** a new step in `scripts/load/` after サークル in `STEPS`, and the
  one-off removal of the four moved records.
- **Deploy:** `deploy:migrate`, the removal (dry run, then for real), then
  `mise run load -- --only 同人誌` on euterpe.
- **Docs:** new `docs/domain/doujinshi.md` (draft), the glossary rows, and an
  ADR draft at design.
- **PWA (#83):** builds on item 4.

## Relies on / affects

- **ADR-001 §4:** 同人誌 is a separate entity, with the exclusive FK.
- **ADR-003:** the roadmap and its 2026-12-12 amendment.
- **ADR-005:** a new migration; `manga.sql` regenerated.
- **ADR-006 §2–§3:** the access-point key, and no NULL for a missing link.
- **ADR-007:** SERIALIZABLE writes.
- **ADR-008:** the glossary rows and the authority order.
- **ADR-009 §5:** circles are records with members, and may exist without
  同人誌.
- **Domain docs:**
  - `docs/domain/doujinshi.md` (new);
  - `glossary.md`;
  - `classification.md` (成年コミック, 区分陳列);
  - `source-access.md` (メロンブックス blocks non-JP IPs; nothing here fetches
    it).
- **Issues:** #66 (change issue), #65, #18, #21, #83, #74, #54.

## Non-goals

- Fetching doujinshi data from Comiket's web
  catalogue, メロンブックス, とらのあな
  or BOOTH. The owner picks circles from the catalogue by hand.
- Discovery for doujinshi.
- Editing doujinshi from the app. That is #83's design.
- Changing `体現形.成年コミック`, or giving 体現形 a 成人指定.
- Cut line B, and cut line A unless the core lands early.
- 団体 as creators (ADR-009).

## Open questions (blocking design, most important first)

1. **合同誌 and the key:** do you accept the recommended access-point key with a
   サークル join table, about 2 hours more than one circle? Or should the change
   restrict a 同人誌 to one circle for now?
2. **R-15:** no standard has it. Should it load as 指定なし, or should the
   schema keep a non-standard `R-15` value beside JPRO's seven so covers can
   still be filtered by it?
3. **A 同人誌 with no サークル:** is that allowed (a book credited to a person,
   or an unknown circle)? If it is, its key is the title and event alone.
4. **R-18:** should it load as plain 成人向け, or as 成人向け（性）, since
   Comiket's 成年向け rule concerns sexual content?
5. **Authorities and glossary:** do you approve the authority order (NCR2018 §8,
   then JPRO, then コミックマーケット準備会's documents)? Will you verify the
   eleven new rows before the migration merges?
