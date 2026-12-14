# Proposal: related-works

Change issue: #200. Takes in #56. Gate 1 draft, 2026-12-13, revised the same day
with the owner's Gate 1 answers (#200, comment of 2026-12-14 01:21 UTC).

## Why

Guest artists of an anthology volume are credited on every volume of its series.
A 紙単行本's 著者 links become one 著作-level `unknown` credit
(`volumes.plan_credits`), and the `体現形_関連` view hands 著作 credits to every
体現形 of the 著作. An anthology filed as 巻次 0 or 0.1 of its parent therefore
credits its guests on the whole parent series. The euterpe read of 2026-12-13
(analysis summarized in #200) found:

- **845 wrong `体現形_関連` rows.** 707 come from 63 guest credits on 5
  anthology records under 4 parent series. 138 come from 82 guest credits inside
  4 standalone multi-volume anthologies, where one volume's guests reach the
  others.
- **3 wrong credits from companions by other creators**, and 安達としまむらLN's
  per-volume 挿絵者 shown on all 17 volumes.
- **A wrong sticky access point,** 「伊藤, ハチ. 私の百合はお仕事です！」, taken
  from the first guest of the 巻次 0 anthology. It was corrected by hand on
  euterpe on 2026-12-13 (#200).
- **About 845 person–ISBN pairs in `load:authority`** that should never be
  looked up, which costs hours of the #75 backfill.

The schema also has no relation between 著作 (#56). So an anthology, spin-off,
novelization or fan book moved to its own 著作 loses its link to the parent.
That is why such books were filed as volume 0 or 0.x of the parent. The owner
decided on 2026-12-13 to fix both now, before the 2026-12-24 trip, alongside
`doujinshi` (#66).

## Owner decisions this proposal follows (binding)

From 2026-12-13, before Gate 1:

1. Every companion or anthology filed as 巻次 0 or 0.x becomes its own 作品,
   which the owner does in Airtable from the move list in #200. Anthology
   series, of one volume or several, become their own works.
2. ささやくように恋を唄う gets a `want` vol 1 linked to 竹嶋えく.
3. In an anthology, each volume's contributors are credited on that volume's
   体現形 only.
4. A 著作-to-著作 relation with a category vocabulary, from NCR2018 designators
   where they exist, replaces the umbrella approach, and #56's relation is built
   now.
5. The first-creator rule must not take a creator from an anthology or companion
   volume.
6. Anthology works' access points follow NCR2018. Rewriting values the loader
   treats as sticky is a one-off data step.

Gate 1 answers, 2026-12-13:

7. **Airtable fields** `アンソロジー` (checkbox), `関連作品` (link to one
   parent) and `関連の種類` (single select) exist on 作品, and the select is
   populated with the vocabulary below.
8. **The vocabulary is accepted as a start, with 増補 added.** Every vocabulary
   row carries an English label for the UI.
9. **Every light-novel illustrator is credited per volume,** on the 体現形.
10. **Decimal 巻次 stay.** Some are printed and ordered as published (NANA 7.8,
    深夜食堂 8.5). Only **巻次 0 is rejected**, and the run fails until it is
    fixed. _Superseded 2026-12-13 (fix round 2, after the Task 14 rehearsal): no
    decimal 巻次. An Airtable 紙単行本 or 書籍 whose 巻次 / 巻数 is not a whole
    number from 1 is skipped, and the run fails until it is fixed._
11. **A `関連作品` link with no category** loads as `unknown` and goes to a
    review list. _Superseded 2026-12-13 (Gate 3): a link without a type fails
    the run._
12. **The 小説化 relation for the novelization split is created automatically.**
13. **生徒会にも穴はある! 1.1 and 1.2 become their own series** (new strips in
    the same setting, not a new edition), which the owner links to the main
    story as a side story.
14. **No placeholder originals** for edition-in-name 作品 (#56 item 3).
15. 安達としまむら and スーパーカブ were light novels first, so their manga 作品
    link to the LN 作品 as 漫画化. The SS volumes and スーパーカブreserve are
    付属 of the LN 作品.

## What Changes

### 0. Data correction under existing rules (no code; can run first)

The owner moves the records in Airtable. Claude then rehearses a full load from
a fresh Airtable fetch on the local stack. The rehearsal includes a test of a
record changing 作品, a case the ledger has never been tested on (analysis
§1.1). After that, the current loader is run on euterpe over `deploy:tunnel`,
outside the worker's 03:30 JST window and before the next #75 chunk. This alone
removes the 707 rows on parent series. The new anthology 著作 get guest-prefixed
access points for now, and item 5 corrects them. The current loader ignores the
three new 作品 fields. _(owner about 1 hour; Claude about 1.5 hours)_

### Core

1. **Schema** _(about 3 hours with pgTAP, glossary rows and `manga.sql`)_:
   - **Work-to-work relation** (decision 4). One table records a relation
     between two 著作 (記述対象 and 関連先, NCR2018 §43.1, §43.0.4), one row per
     pair. Its designator comes from a seeded vocabulary. Each vocabulary row
     holds the term, its inverse, an English label for each, its NCR2018 source,
     and for a local term its broader NCR2018 term. A view lists each
     著作's related works in both directions, the `個人_別名` pattern (ADR-009
     §4). FKs are RESTRICT and the table has a natural key (ADR-006). An
     `unknown` designator exists for links without a category (decision 11), and
     a review view lists them.
   - **Anthology flag on 著作.** The loader keys the volume-level credit rule
     and the access-point rule on it, and the PWA shows it. It lives in Postgres
     because Airtable is being retired.
   - **挿絵者 seeded at 体現形 level** (decision 9). NCR2018 places 挿絵者 at
     the 表現形 (付録C.2 #C.2.2A, checked 2026-12-13) and has no 体現形-level
     illustrator. The seed row records the source "owner" and cites ADR-011. The
     `関連指示子` key is (name, level), so it is one row.
   - **`関連_不明` shows the 体現形 and its 著作** for 体現形-level `unknown`
     credits. Today it joins only `関連.著作_id`.
2. **Volume-level credits in the loader** (decisions 3 and 9) _(about 2.5
   hours)_. The rule is fixed, with no thresholds (analysis §3 rejected B-hybrid
   because a threshold flips credits between levels as volumes arrive):
   - in a 作品 with `アンソロジー` ticked, each 紙単行本 著者 link becomes an
     `unknown` credit on that record's 体現形, and each 書籍 作家 link a 著者
     credit on it (a 書籍's 作家 is its writer; owner decision after the Task 14
     rehearsal, 2026-12-13);
   - every 書籍 挿絵画家 link becomes a 挿絵者 credit on its 体現形;
   - everything else stays on the 著作 as today. Discovered 巻, which have no
     Airtable record, still inherit 著作 credits, which is correct for the 27
     found.

   The ledger part stays `<著者 id>:<role>`, so a credit that only one record
   gives is re-pointed in place rather than duplicated. A 表現形 挿絵者 credit
   that several 書籍 give is split, one row per 体現形. The rehearsal checks
   both cases.

3. **Access points, the first-creator rule and 巻次 0** (decisions 5, 6 and 10)
   _(about 1 hour)_:
   - an anthology 著作's access point is its title alone, plus the existing
     `(2)` qualifier on a collision. This is NCR2018 #22.1.8.3, a compilation of
     works by different creators, checked 2026-12-13;
   - a companion keeps the combined form with its own first creator (#22.1.3, a
     new work by a different creator);
   - **a 紙単行本 or 書籍 whose 巻次 is not a whole number from 1 (0, 0.5, 8.5)
     is skipped and reported,** so the run fails until the record is fixed (or
     runs with `--allow-skips`). As first proposed only 巻次 0 was rejected;
     decimals were added by the owner after the rehearsal (decision 10,
     superseded);
   - **the first creator is now taken from the lowest-numbered volume with a
     whole-number 巻次 that has any creator.** 0 and decimal volumes never give
     it. Ties are still broken by record id. With the companions moved out, no
     companion or anthology volume is left under a parent 作品, and 巻次 0 never
     loads. The whole-number preference also covers a decimal volume left under
     a parent, such as
     ふたりエスケープ 4.1 was. Today the rule takes the lowest 巻次 of all,
     treating "none" as 1.
4. **Relation load** (decisions 4, 11 and 12) _(about 1.5 hours)_. A new step
   after 作品 loads each 作品's `関連作品` and `関連の種類` as one relation row.
   The derived 作品 is the row's ledger source, so a changed category is updated
   in place. A link with no category loads as `unknown` and is listed for
   review. A category the vocabulary lacks is reported and its row is not
   loaded. A 作品 linking more than one parent is reported, and its relation is
   skipped.

   **Automatic 小説化:** when the novelization split in `works.plan` makes a
   novel 著作 from the 書籍 of a 作品 that also has 紙単行本, the loader also
   writes a 小説化 relation from the novel to the manga. Today only
   とんがり帽子のアトリエ is split.
   - **The split assumes the manga came first.** That holds only where the owner
     files both formats under one 作品. 安達としまむら and スーパーカブ
     were light novels first. They are separate 作品 in Airtable, so no split
     happens, and the owner links the manga to the LN as 漫画化 (decision 15).
     If a novel-first work ever shares a 作品 with its manga, the owner gives
     the
     書籍 their own 作品, which ends the split.
   - **An owner-set link wins.** If an owner-set row and an automatic row relate
     the same two 著作, the owner's row is kept and the automatic one is
     reported.

5. **One-off data repair on euterpe** _(about 1 hour)_. No deployed migration is
   edited. The new migrations go out through `deploy:migrate`, followed by a
   loader run. Then one script runs in a single SERIALIZABLE transaction, with a
   dry-run report first. It sets each anthology 著作's access point, and those
   of its 表現形, to the title-only form. It also checks the access point of
   every parent 著作 that lost a volume. Access points are sticky columns, so
   the ledger does not treat these edits as owner edits (#200, 2026-12-13).
   Verification repeats the analysis count: 0 wrong rows, and 未幡 drops from 41
   ISBNs to 16.

**Core total: about 13 hours of Claude work.** That includes about 2.5 hours for
ADR-011, the deltas, the design and the plan. Step 0 and the three gates come on
top. Dropping the decimal guard and フルカラー版 removed about an hour, and the
0 check, the whole-number preference and the owner-wins rule add about as much.
It fits beside `doujinshi`, whose core is due about 2026-12-17.

### Cut line A: if the core reaches Gate 4 by about 2026-12-18

6. **Re-check the 20 `review` outcomes of `load:authority`** with `--all` for
   the affected guests, since their reviews may cite parent-series ISBNs.

### Cut line B: after the trip (filed as sub-issues of #200 at Gate 1)

7. 内容細目 contribution 著作 for each guest piece. These are the NCR2018 end
   state, and the 体現形 `unknown` credits become their worklist. Airtable has
   no contribution titles, so the owner enters them in the app.
8. **A genuine printed volume 0** (see "Volume 0" below).
9. More than one parent per 作品, if the owner needs it. Postgres allows it, and
   the app can add rows.
10. 電子単行本: there is no loader, so its credits and relations wait for one.

## Volume 0

The rejection of 巻次 0 catches the old habit of filing companions as volume 0.
But some books print 0 as a real volume number. What the standards say:

- **NCR2018 records a number as it appears.** A 巻次 within a series
  (シリーズ内番号) is recorded "as shown on the source" (#2.10.8.2), as
  #1.10–#1.10.11 direct. #2.10.8.1.1 gives forms such as 「7」, 「中」 and
  「第2巻」. For a part that has no title of its own, the numbering goes into
  the title after the common title, as in 「ファウスト. 第1部」 (#2.1.1.2.8C). A
  number shown in figures is recorded in Arabic figures (#1.10.10.1), and
  nothing in these rules excludes 0. Checked in the chapter PDFs (ch. 1,
  2018-12; §2.0–2.2, 2024-05; §2.10–2.13, 2018-12) on 2026-12-14.
- **NDL records a printed 0 as the volume number.** NDL's own record for
  呪術廻戦 0 (R100000002-I029355613) has the title 「呪術廻戦
  東京都立呪術高等専門学校」 and `dcndl:volume` 「0」, in ジャンプコミックス.
  The 0.5 bonus volume (R100000002-I032630158) has `dcndl:volume` 「0.5」 under
  the title 呪術廻戦. These come from one read-only NDL Search OpenSearch query
  on 2026-12-14. No written NDL rule for 0 was found, so this is observed
  practice, not a cited rule.
- **Recommendation for later (cut line B).** Where the publisher prints 0 and
  the book belongs to the series' own numbered run, as 呪術廻戦 0 does, record
  巻次 `0` on that 著作, as NDL does. The `natural_sort` collation already sorts
  `0` first. The loader would accept a 0 only when the owner marks the record,
  for example through a 紙単行本 checkbox or a list of record ids. An unmarked 0
  stays rejected, so the old filing habit cannot return. Nothing in the
  collection needs this today: every current 0 is a companion that moves out.

## Relation vocabulary (proposed)

The terms are from NCR2018 付録C.1 §C.1.1 (著作間の関連), checked 2026-12-13
against the PDF updated 2025-05-01. #C.1.0 allows a cataloguing agency to set a
brief term where none fits. The three local terms below use that allowance, each
under a broader NCR2018 term. The Airtable choice is what the derived
作品 is to its parent. English labels are drafts for the owner's review at
design. The NCR2018 PDF prints English equivalents (adapted as novel, guide,
expanded as, and so on), but those read poorly in a UI.

| Airtable choice | Stored designator (inverse)     | English label (inverse)          | Source                          | For                                                            |
| --------------- | ------------------------------- | -------------------------------- | ------------------------------- | -------------------------------------------------------------- |
| アンソロジー    | アンソロジー (原作), under 派生 | anthology (based on)             | local, #C.1.0; broader #C.1.1.1 | official anthologies                                           |
| スピンオフ      | スピンオフ (原作), under 派生   | spin-off (based on)              | local, #C.1.0; broader #C.1.1.1 | もっと!天幕のジャードゥーガル                                  |
| 外伝            | 外伝 (本編), under 派生         | side story (main story)          | local, #C.1.0; broader #C.1.1.1 | 生徒会にも穴はある! 1.1/1.2 (decision 13)                      |
| 小説化          | 小説化 (小説化の原作)           | novelization (novelized from)    | #C.1.1.1                        | 小説 とんがり帽子, チェンソーマン バディ                       |
| 漫画化          | 漫画化 (漫画化の原作)           | manga adaptation (adapted from)  | #C.1.1.1                        | 安達としまむら and スーパーカブ manga (decision 15)            |
| 増補            | 増補 (増補の対象)               | expanded version (expanded from) | #C.1.1.1                        | a substantially expanded new 著作 (#22.1.3)                    |
| ガイド          | ガイド (ガイドの対象)           | guide (guide to)                 | #C.1.1.4                        | 図鑑, 名鑑, ダイズカン, fan books                              |
| 図版            | 図版 (図版の対象)               | art book (art from)              | #C.1.1.4                        | art and illustration books                                     |
| 付属            | 付属 (本体)                     | companion (main work)            | #C.1.1.4                        | SS volumes, スーパーカブreserve, omake (decision 15)           |
| 続編, 過去編    | 続編 (前編), 過去編 (正編)      | sequel (sequel to), prequel (…)  | #C.1.1.5                        | sequels and prequels filed as other 作品                       |
| (none set)      | `unknown`                       | unknown                          | owner                           | a link without a category (decision 11; superseded, see below) |

_Superseded:_ owner decision 4 (Gate 3, 2026-12-13) replaces the `unknown`
behaviour described under What Changes, Core item 1 (the `unknown` designator
and its review view) and item 4 (a link with no category loads as `unknown`),
and in the `(none set)` row above. A `関連作品` without a `関連の種類` now fails
the run, and no `unknown` work-relation designator is seeded.

- **増補** is 「増補 (著作)」, defined as 「記述対象の内容を拡充した著作」, with
  the inverse 増補の対象 (著作). It is in the 派生 group (#C.1.1.1), not
  付属.
- **外伝 is not an NCR2018 term.** 付録C.1 has no side-story designator. The
  continuation group (#C.1.1.5) holds 続編 and 過去編 (with their inverses 前編
  and 正編), and those describe a work that carries the story on in time or plot
  (「時系列や話の筋において」). A side story runs alongside the main story
  instead, so it goes under 派生 (「記述対象を改変した著作」) as a local term,
  like スピンオフ. The difference between the two: 外伝 is the original's own
  side story, while スピンオフ centres on other characters or comes from another
  artist.
- **The inverse 本編** is also a local term. The broader inverse 原作 would do,
  but a side story's "原作" reads oddly.
- **_Unverified:_** usage sources for 外伝, 本編 and スピンオフ (a dictionary
  such as 大辞林 or デジタル大辞泉, per ADR-008 §3), the glossary status of
  アンソロジー (JPO-ONIX row, `unverified`), and whether ガイド (defined around
  注釈・学習補助) or 付属 fits fan books better. All are settled at design, with
  glossary rows.

## Japanese identifiers

Each needs a sourced glossary row before its migration (ADR-008 §6). Adding the
rows is a design and plan task.

- **The relation table:** 著作間の関連, the NCR2018 heading §43.1 and #C.1.1. It
  is not in the glossary yet.
- **The vocabulary table, its English-label column and the views:** names are
  chosen at design from glossary terms. No compound is coined. A column holding
  English text may still have a Japanese name (ADR-008 §5 governs names, not
  contents).
- **Designator values:** the terms in the table above. 付属 (著作) is not the
  table `付属・付加`, which is the 体現形 relation #C.1.3.4.
- **The anthology flag on 著作:** アンソロジー (a glossary row exists as an
  `edition_type` value, `unverified`).

## Capabilities

### New Capabilities

- `catalog/work-relations`: 著作 relate to 著作 under a designator from a seeded
  vocabulary (NCR2018 付録C.1 plus local terms), with English labels, readable
  in both directions.

### Modified Capabilities

- `catalog/credits`: 挿絵者 is also valid at 体現形 level. `unknown` credits may
  sit on a 体現形 (anthology contributors), and the review queue lists them.
- `catalog/collection-model`: a 著作 can be marked as an anthology.
- `ingestion/airtable-loaders`: the volume-level credit rule, title-only access
  points for anthologies, the first-creator rule's whole-number preference, the
  rejection of 巻次 0, the relation load, and the automatic 小説化 relation.

`openspec validate related-works --strict` fails until the deltas exist: the
change has none yet. The deltas, ADR-011 and the design follow Gate 1, as
`doujinshi` did.

## Impact

- **Schema:** about three migrations (the relation and its vocabulary, the
  anthology flag, the 挿絵者 seed and the `関連_不明` change), pgTAP, and
  `manga.sql`. No `edition_type` change.
- **Loaders:** `scripts/load/works.py` (anthology flag, access point, first
  creator, 小説化 relation, relation step) and `volumes.py` (`plan_credits`,
  `_credit_rows`, the 巻次 0 skip), plus a new report kind or two.
  `airtable_schema.json` is re-exported and diffed before the loader is written
  (CLAUDE.md goal 2).
- **`load:authority` (#75):** the 845 extra person–ISBN pairs go. Attempts
  already recorded hold supersets of the new ISBN lists, so `_skippable` treats
  those people as covered. Step 0 should run before the next chunk.
- **Triage page and discovery:** neither reads credits (checked in `app/triage/`
  and `scripts/discover/`). The parent series lose their 0 and 0.x companion
  巻, which discovery's numbered runs and gap counts should never have seen.
  Decimal volumes such as NANA 7.8 no longer load (decision 10, superseded). A
  new anthology 著作 gets discovery only if the owner gives it a series page.
  Design confirms that an anthology title does not match its parent under the
  "title followed only by a number" rule.
- **PWA (#83, not built):** per-volume credits come from `体現形_関連` as
  before. A series page can list related works, with English labels, through the
  new view, so the anthologies and side stories stay visible while shopping for
  their parent.
- **euterpe:** `deploy:migrate`, a loader run, and the one-off script, all over
  the tunnel and outside 03:30 JST. No root steps, and the worker needs no
  rebuild.

## Relies on / affects

- **ADR-001 §1, §2, §6:** amended by ADR-011. An anthology is a 著作, not an
  `edition_type` (the アンソロジー enum value stays, unused; its fate is set at
  design). Credits gain 体現形 cases.
- **ADR-008** (designators from 付録C.1; local terms under §3), **ADR-006**
  (natural keys, no NULL relations), **ADR-009** (§4 relation pattern, §1
  printed names on 体現形 credits).
- **New ADR-011, "Related works, anthologies and volume-level credits"**,
  drafted at design as Proposed. It is numbered 011, not 010, because the
  `doujinshi` branch already drafts ADR-010 (doujinshi term authorities), which
  is not on main yet. Numbers are never reused (`docs/adrs/README.md`), and
  taking 011 now avoids a collision whichever change merges first.
- **Domain:** `docs/domain/glossary.md` (new rows), `bibliographic-data.md` (the
  access point forms if it lacks #22.1.8.3, and the volume-0 notes above).
- **Specs:** `catalog/contents` already says that "an anthology 巻 belongs to an
  anthology 著作", so this change completes that model rather than altering it.
- **#56:** the archive PR closes it. Its item 1 is the relation, item 2 the
  automatic 小説化, and item 3 was answered no (decision 14).

## Non-goals

- 私の百合はお仕事です！'s access point (fixed by hand on 2026-12-13).
- The Airtable moves and the relation links themselves. They are the owner's
  work.
- 内容細目 contributions, 電子単行本, and placeholder originals for
  edition-in-name 作品 (decision 14).
- Making every credit volume-level (analysis §3, B-general: it would strip the
  27 discovered 巻 of creators).
- Editing a deployed migration.

## Open questions

1. **Is 外伝 the right option for a side story, with 本編 as its inverse?**
   NCR2018 付録C.1 has no side-story term. This proposal adds 外伝 as a local
   term under 派生 (#C.1.1.1), as #C.1.0 allows, next to スピンオフ. 外伝 is for
   the original's own side story. スピンオフ is for a work centred on other
   characters or by another artist. The option to add to the Airtable
   `関連の種類` select is **外伝**, and it is first used for
   生徒会にも穴はある!'s new series. Does that split between 外伝 and
   スピンオフ match how you file these books, and is 本編 the right word for the
   main story?
