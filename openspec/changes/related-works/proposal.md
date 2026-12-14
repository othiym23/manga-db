# Proposal: related-works

Change issue: #200. Takes in #56. Gate 1 draft, 2026-12-13.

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
  from the first guest of the 巻次 0 anthology.
- **About 845 person–ISBN pairs in `load:authority`** that should never be
  looked up, which costs hours of the #75 backfill.

The schema also has no relation between 著作 (#56). So an anthology, spin-off,
novelization or fan book moved to its own 著作 loses its link to the parent.
That is why decimal volumes were used. The owner decided on 2026-12-13 (#200,
latest comments) to fix both now, before the 2026-12-24 trip, alongside
`doujinshi` (#66).

## Owner decisions this proposal follows (2026-12-13, binding)

1. Every volume numbered 0 or with a decimal becomes its own 作品, which the
   owner does in Airtable from the move list in #200. Anthology series, of one
   volume or several, become their own works. Decimal 巻次 are retired.
2. ささやくように恋を唄う gets a `want` vol 1 linked to 竹嶋えく.
3. In an anthology, each volume's contributors are credited on that volume's
   体現形 only.
4. The owner adds an anthology checkbox in Airtable (placement: open question
   1).
5. A 著作-to-著作 relation with a category vocabulary, from NCR2018 designators
   where they exist, replaces the umbrella approach.
6. 私の百合はお仕事です！'s access point is corrected by hand, outside this
   change. The first-creator rule must not take a creator from an anthology or
   companion volume.
7. Anthology works' access points follow NCR2018. Rewriting values the loader
   treats as sticky is a one-off data step.
8. #56's relation is built now.
9. Per-volume illustrators are credited at the 体現形. So 体現形-level credits
   are needed in general, not only for anthologies.

## What Changes

### 0. Data correction under existing rules (no code; can run first)

The owner moves the records in Airtable and adds the fields in open question 1
while doing so. Claude then rehearses a full load from a fresh Airtable fetch on
the local stack, including a test of a record changing 作品, which the ledger
has never been exercised on (analysis §1.1). After that, the current loader is
run on euterpe over `deploy:tunnel`, outside the worker's 03:30 JST window and
before the next #75 chunk. This alone removes the 707 rows on parent series. The
new anthology 著作 get guest-prefixed access points for now, and item 5 corrects
them. _(owner about 1 hour; Claude about 1.5 hours)_

### Core

1. **Schema** _(about 3 hours with pgTAP, glossary rows and `manga.sql`)_:
   - **Work-to-work relation** (decisions 5 and 8). One table records a relation
     between two 著作 (記述対象 and 関連先, NCR2018 §43.1, §43.0.4). Its
     designator comes from a seeded vocabulary that holds each term with its
     inverse, its NCR2018 source, and for a local term its broader NCR2018 term.
     A view lists each 著作's related works in both directions, the `個人_別名`
     pattern (ADR-009 §4). FKs are RESTRICT and the table has a natural key
     (ADR-006). The proposed vocabulary is under "Relation vocabulary" below.
   - **Anthology flag on 著作** (decision 4). The loader keys the volume-level
     credit rule and the access-point rule on it, and the PWA shows it. It lives
     in Postgres because Airtable is being retired.
   - **挿絵者 seeded at 体現形 level** (decision 9). NCR2018 places 挿絵者 at
     the 表現形 (付録C.2 #C.2.2A, checked 2026-12-13) and has no 体現形-level
     illustrator. The seed row records the source "owner" and cites ADR-011. The
     `関連指示子` key is (name, level), so it is one row.
   - **`関連_不明` shows the 体現形 and its 著作** for 体現形-level `unknown`
     credits. Today it joins only `関連.著作_id`.
2. **Volume-level credits in the loader** (decisions 3 and 9) _(about 2.5
   hours)_. The rule is fixed, with no thresholds (analysis §3 rejected B-hybrid
   because a threshold flips credits between levels as volumes arrive):
   - in a 作品 with the anthology box ticked, each 紙単行本 著者 link and each
     書籍 作家 link becomes an `unknown` credit on that record's 体現形;
   - every 書籍 挿絵画家 link becomes a 挿絵者 credit on its 体現形 (open
     question 3);
   - everything else stays on the 著作 as today. Discovered 巻, which have no
     Airtable record, still inherit 著作 credits, which is correct for the 27
     found.

   The ledger part stays `<著者 id>:<role>`, so a credit that only one record
   gives is re-pointed in place rather than duplicated. A 表現形 挿絵者 credit
   that several 書籍 give is split, one row per 体現形. The rehearsal checks
   both cases.

3. **Access points and the first-creator rule** (decisions 6 and 7) _(about 1
   hour)_:
   - an anthology 著作's access point is its title alone, plus the existing
     `(2)` qualifier on a collision. This is NCR2018 #22.1.8.3, a compilation of
     works by different creators, checked 2026-12-13;
   - a companion keeps the combined form with its own first creator (#22.1.3, a
     new work by a different creator);
   - after the moves, no anthology or companion volume is left under a parent
     作品, so the first creator can only come from the series' own volumes. As a
     guard against new decimal volumes, the loader skips and reports any
     紙単行本 or 書籍 whose 巻次 is 0 or not an integer (open question 4).
4. **Relation load** (decisions 5 and 8) _(about 1.5 hours)_. A new step after
   作品 loads each 作品's parent link and category as one relation row, with the
   derived 作品 as its ledger source, so a changed category is updated in place.
   A category not in the mapping, or a link without a category, is reported
   (open question 5). The novelization split in `works.plan` also writes
   a 小説化 relation from the novel 著作 to the manga 著作, because that split
   is already structural (#56 item 2; open question 6).
5. **One-off data repair on euterpe** _(about 1 hour)_. No deployed migration is
   edited. The new migrations go out through `deploy:migrate`, followed by a
   loader run. Then one script, in a single SERIALIZABLE transaction with a
   dry-run report first, sets each anthology 著作's access point, and those of
   its 表現形, to the title-only form. It also checks the access point of every
   parent 著作 that lost a volume. Access points are sticky columns, so this
   edit does not mark rows as edited for the ledger. Verification repeats the
   analysis count: 0 wrong rows, and 未幡 drops from 41 ISBNs to 16.

**Core total: about 13 hours of Claude work** (with ADR-011, the deltas, the
design and the plan, about 2.5 hours, included), plus step 0 and the three
gates. It fits beside `doujinshi`, whose core is due about 2026-12-17.

### Cut line A: if the core reaches Gate 4 by about 2026-12-18

6. **フルカラー版 as an edition type** _(about 1 hour)_. 生徒会にも穴はある! 1.1
   and 1.2 are a full-colour edition, not companions, so they need their own
   edition run. No `edition_type` value fits, so this means a new enum value and
   a glossary row (usage source). Without it, the two records stay decimal and
   are skipped by the guard in item 3 (open question 7).
7. **Re-check the 20 `review` outcomes of `load:authority`** with `--all` for
   the affected guests, since their reviews may cite parent-series ISBNs.

### Cut line B: after the trip (filed as sub-issues of #200 at Gate 1)

8. 内容細目 contribution 著作 for each guest piece. These are the NCR2018 end
   state, and the 体現形 `unknown` credits become their worklist. Airtable has
   no contribution titles, so the owner enters them in the app.
9. More than one parent per 作品, if the owner needs it. Postgres allows it, and
   the app can add rows.
10. 電子単行本: there is no loader, so its credits and relations wait for one.

## Relation vocabulary (proposed)

All terms are from NCR2018 付録C.1 §C.1.1 (著作間の関連), checked 2026-12-13
against the PDF updated 2025-05-01. #C.1.0 allows a cataloguing agency to set a
brief term where none fits. The two local terms below use that allowance, each
under its broader NCR2018 term. The Airtable choice is what the derived
作品 is to its parent.

| Airtable choice | Stored designator (inverse)     | Source                          | For                                      |
| --------------- | ------------------------------- | ------------------------------- | ---------------------------------------- |
| アンソロジー    | アンソロジー (原作), under 派生 | local, #C.1.0; broader #C.1.1.1 | official anthologies                     |
| スピンオフ      | スピンオフ (原作), under 派生   | local, #C.1.0; broader #C.1.1.1 | もっと!天幕のジャードゥーガル            |
| 小説化          | 小説化 (小説化の原作)           | #C.1.1.1                        | 小説 とんがり帽子, チェンソーマン バディ |
| 漫画化          | 漫画化 (漫画化の原作)           | #C.1.1.1                        | a manga of a novel                       |
| ガイド          | ガイド (ガイドの対象)           | #C.1.1.4                        | 図鑑, 名鑑, ダイズカン, fan books        |
| 図版            | 図版 (図版の対象)               | #C.1.1.4                        | art and illustration books               |
| 付属            | 付属 (本体)                     | #C.1.1.4                        | omake, SS volumes, other companions      |
| 続編, 過去編    | 続編 (前編), 過去編 (正編)      | #C.1.1.5                        | sequels and prequels filed as other 作品 |

_Unverified:_ whether ガイド (defined around 注釈・学習補助) or 付属 fits fan
books better; a usage source for スピンオフ; and the glossary status of
アンソロジー (JPO-ONIX row, `unverified`). The vocabulary is settled at design,
with glossary rows.

## Japanese identifiers

Each needs a sourced glossary row before its migration (ADR-008 §6). Adding the
rows is a design and plan task.

- **The relation table:** 著作間の関連, the NCR2018 heading §43.1 and #C.1.1. It
  is not in the glossary yet.
- **The vocabulary table and the view:** names are chosen at design from
  glossary terms. No compound is coined.
- **Designator values:** the terms in the table above. 付属 (著作) is not the
  table `付属・付加`, which is the 体現形 relation #C.1.3.4.
- **The anthology flag on 著作:** アンソロジー (a glossary row exists as an
  `edition_type` value, `unverified`).
- **フルカラー版** (cut line A): new row, usage source.

## Capabilities

### New Capabilities

- `catalog/work-relations`: 著作 relate to 著作 under a designator from a seeded
  NCR2018 付録C.1 vocabulary, readable in both directions.

### Modified Capabilities

- `catalog/credits`: 挿絵者 is also valid at 体現形 level. `unknown` credits may
  sit on a 体現形 (anthology contributors), and the review queue lists them.
- `catalog/collection-model`: a 著作 can be marked as an anthology.
- `ingestion/airtable-loaders`: the volume-level credit rule, title-only access
  points for anthologies, the 巻次 guard, the relation load, and the 小説化
  relation from the novelization split.

`openspec validate related-works --strict` fails until the deltas exist: the
change has none yet. The deltas, ADR-011 and the design follow Gate 1, as
`doujinshi` did.

## Impact

- **Schema:** about three migrations (the relation and its vocabulary, the
  anthology flag, the 挿絵者 seed and the `関連_不明` change), pgTAP, and
  `manga.sql`. Plus one enum value if cut line A is taken.
- **Loaders:** `scripts/load/works.py` (anthology flag, access point, 小説化
  relation, relation step), `volumes.py` (`plan_credits`, `_credit_rows`, the
  巻次 guard), a new report kind or two. `airtable_schema.json` is re-exported
  and diffed before the loader is written (CLAUDE.md goal 2).
- **`load:authority` (#75):** the 845 extra person–ISBN pairs go. Attempts
  already recorded hold supersets of the new ISBN lists, so `_skippable` treats
  those people as covered. Step 0 should run before the next chunk.
- **Triage page and discovery:** neither reads credits (checked in `app/triage/`
  and `scripts/discover/`). The parent series lose their 0.x 巻, which
  discovery's numbered runs and gap counts never should have seen. A new
  anthology 著作 gets discovery only if the owner gives it a series page. Design
  confirms that an anthology title does not match its parent under the "title
  followed only by a number" rule.
- **PWA (#83, not built):** per-volume credits come from `体現形_関連` as
  before. A series page can list related works through the new view, so the
  anthologies stay visible while shopping for their parent.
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
  access point forms, if it lacks #22.1.8.3).
- **Specs:** `catalog/contents` already says that "an anthology 巻 belongs to an
  anthology 著作", so this change completes that model rather than altering it.

## Non-goals

- Fixing 私の百合はお仕事です！'s access point (the coordinator does it by
  hand).
- The Airtable moves themselves. They are the owner's, from #200's list.
- 内容細目 contributions, 電子単行本, and placeholder originals for
  edition-in-name 作品 (#56 item 3; open question 8).
- Making every credit volume-level (analysis §3, B-general: it would strip the
  27 discovered 巻 of creators).
- Editing a deployed migration.

## Open questions (most important first)

1. **Which Airtable fields should you add, and where?** The loader will read
   three new fields, all on the table 作品, which you add while doing the moves:
   - **`アンソロジー`**, a checkbox. On 作品 rather than 紙単行本, as the
     coordinator suggested. After the moves, every volume of an anthology
     作品 is an anthology volume. The access-point rule is a property of the
     work. A 作品-level box also covers 書籍 anthologies, and is one tick per
     work instead of one per volume. A per-volume box would only matter if
     anthology volumes stayed under their parent, which decision 1 ends.
   - **`関連作品`**, a link to one other 作品: the parent. It goes on the
     derived 作品 (the anthology, spin-off, guide), pointing at the series.
     Airtable adds a reciprocal field on the parent, which the loader ignores.
     A 作品 linking more than one parent is reported and its relation skipped.
   - **`関連の種類`**, a single select whose choices are the "Airtable choice"
     column of the relation vocabulary above.

   Do these names, this placement, and the one-parent limit suit you?

2. **Is the relation vocabulary right?** The proposed choices are アンソロジー,
   スピンオフ, 小説化, 漫画化, ガイド, 図版, 付属, 続編 and 過去編. NCR2018 has
   no anthology or spin-off term, so those two are local terms under 派生, as
   #C.1.0 allows. Fan books, 図鑑 and 名鑑 go under ガイド; SS and omake volumes
   under 付属; art books under 図版. Should any be merged, split or added before
   you fill in `関連の種類` for the move list?
3. **Should every 書籍 挿絵画家 be credited on the 体現形?** Decision 9 puts
   per-volume illustrators on the 体現形. Two rules are possible:
   - every 挿絵画家 link goes on its 体現形 (recommended: fixed, and correct
     however the illustrator changes);
   - or only when the illustrator varies between volumes (keeps one 表現形
     credit for a constant illustrator, but flips credits between levels as
     volumes arrive).

   Either way, 挿絵者 is seeded at 体現形 level as a recorded deviation from
   NCR2018 #C.2.2A. Which rule?

4. **Should a 巻次 of 0 or a decimal be skipped, or only reported?** Decision 1
   retires them. Skipping makes a run fail until the record is fixed (or with
   `--allow-skips`), so none can creep back. Reporting lets the record load.
   Some books print 0巻 or 0.5巻 on the cover, and under decision 1 each of
   those becomes its own 作品 anyway. Skip (recommended) or report?
5. **What happens to a `関連作品` link with no `関連の種類`?** It could load
   with the designator `unknown` and appear in a review list, as role-less
   credits do. Or it could be skipped and reported until you pick a category.
   Load as `unknown` (recommended) or skip?
6. **Should the loader write a 小説化 relation for the novelization split by
   itself?** When a 作品 has both 紙単行本 and 書籍, the 書籍 already load as a
   separate novel 著作 (#56). The loader could also write the 小説化 relation
   between them, with no Airtable field. Today this affects only
   とんがり帽子のアトリエ's two 青い鳥文庫 書籍. Yes (recommended) or leave it
   to `関連作品`?
7. **How should 生徒会にも穴はある! 1.1 and 1.2, the full-colour edition, be
   numbered?** Adding the edition type フルカラー版 (cut line A, about 1 hour)
   lets them load as vols 1 and 2 of a separate run. Without it they stay
   decimal and are skipped. Is フルカラー版 the term you want, and is it worth
   adding before the trip?
8. **Should edition-in-name 作品 without an original get a placeholder
   original?** #56 asked this about 花とみつばち, ストップ！！ひばりくん！ and
   レッド：1969~1972. An edition is a 表現形 and run relation, not a 著作
   relation, so it is out of scope here. The recommendation is no placeholders,
   which lets the archive PR close #56. Agree?
