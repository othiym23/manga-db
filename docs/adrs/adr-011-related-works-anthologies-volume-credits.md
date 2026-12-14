# ADR-011: Related works, anthologies and volume-level credits

**Status:** Accepted **Date:** 2026-12-13, accepted 2026-12-14 **Change:**
`related-works` **Amends:** ADR-001 §1, §2, §6

## Context

The owner filed anthologies, spin-offs, novelizations, guides and fan books as
volume 0 or 0.x of their parent series, because the schema had no relation
between 著作 (#56). A 紙単行本's 著者 links become one 著作-level credit, and
`体現形_関連` hands 著作 credits to every 体現形. So the anthologies' guest
artists were credited on whole series. The euterpe read of 2026-12-13 found 845
wrong rows, and one guest became the sticky access point
of 私の百合はお仕事です！
(#200, analysis summarized there).

NCR2018 covers each part of the problem:

- relations between 著作 are an element, 著作間の関連, with designators in
  付録C.1 (§43.1, #C.1.1);
- a compilation by different creators takes a title-only access point
  (#22.1.8.3);
- a cataloguing agency may set a brief designator where none fits (#C.1.0,
  #43.0.5).

The terms are in `docs/domain/glossary.md`. The owner's decisions are in #200
(Gate 1, 2026-12-13).

## Decision

### 1. Works relate to works under a designator

A table `著作間の関連` holds one row per pair of 著作: a 記述対象, a 関連先 and
a 関連指示子.

- **The designator names what the 関連先 is to the 記述対象,** as 付録C.1
  defines its terms. The parent is the 記述対象, as in `付属・付加`.
- **The vocabulary is its own table, `著作間の関連_関連指示子`.** Each row holds
  the term and its inverse, an English label for each (for the UI), and a
  source.
- **付録C.1 terms are used where they exist** (小説化, 漫画化, 増補, ガイド,
  図版, 付属, 続編, 過去編).
- **Three local terms sit under 派生 (#C.1.1.1),** as #C.1.0 allows:
  - アンソロジー, whose inverse is 原作;
  - 外伝, whose inverse is 本編;
  - スピンオフ, whose inverse is 原作.
- **外伝 vs スピンオフ.** 外伝 is used when the original writer is involved,
  even with another artist. スピンオフ is used when neither the original writer
  nor the original artist is.
- **A link without a category fails the run** (the loader reports it skipped),
  as does a category without a link: every link needs a type. There is no
  `unknown` work-relation designator (owner decision at Gate 3, #200,
  2026-12-13).
- **A view reads the relation in both directions,** the ADR-009 §4 pattern.
- **Precedence:** a pair the owner related in Postgres keeps that row over
  anything the loader would write.

### 2. An anthology is a 著作

An anthology, or an anthology series of any number of volumes, is its own
著作, not an `edition_type` of its parent's 巻.

- **`著作.アンソロジー` marks it.** It lives in Postgres, because Airtable is
  being retired.
- **Its access point is the title alone** (#22.1.8.3), with a numeric qualifier
  on collision.
- **It relates to its parent,** if it has one, as アンソロジー.
- **The `edition_type` value アンソロジー stays, unused.** Dropping an enum
  value means rebuilding the type under every view that uses it.

### 3. Credits that belong to one volume sit on its 体現形

A credit stays on the 著作 when it describes the series. It goes on the
体現形 when it describes one volume only:

- **An anthology's contributors** are credited on the 体現形 that prints them: a
  manga volume's as `unknown` (Airtable doesn't say who wrote and who drew), a
  book's as 著者 (a 書籍's 作家 is its writer). The `unknown` rows are the
  worklist for 内容細目 contribution 著作, the NCR2018 end state.
- **A light novel's illustrator** is 挿絵者 on the 体現形.
  - NCR2018 places 挿絵者 at the 表現形 (付録C.2 #C.2.2A).
  - Here a series changes illustrator between volumes, and one 表現形 numbers
    every volume, so the 表現形 level would credit each illustrator on all of
    them.
- **Both 挿絵者 and 著者 are seeded at the 体現形 level** in `関連指示子`, as
  owner-sourced rows (owner decision, 2026-12-13, after the rehearsal). NCR2018
  places 挿絵者 at the 表現形 and 著者 at the 著作 (付録C.2); those rows stay.

Credits otherwise stay where ADR-001 §6 put them. Discovered volumes, which have
no source record, still inherit the 著作's credits.

### 4. A companion volume is its own 著作

A book that isn't a volume of the series' story becomes its own 著作, related to
the series, rather than a volume numbered 0 or 0.x. That covers anthologies,
spin-offs, side stories, novelizations, guides, art books and fan books.

- **An Airtable book's 巻次 is a whole number from 1.** A 紙単行本 or 書籍
  numbered 0 or with a decimal (NANA 7.8) is rejected on load (#200; owner
  decision, 2026-12-13, after the rehearsal, which replaced "printed decimals
  stay"). A printed volume 0 waits for cut line B.
- **The first creator** for a combined access point comes from the
  lowest-numbered volume; 0 and decimal volumes never give it.

## Alternatives considered

- **Keep anthologies as `edition_type` アンソロジー 巻 of the parent** (ADR-001
  §2 as written). Rejected:
  - an anthology isn't an edition of the parent;
  - its contributors then sit on the parent's 著作;
  - the parent's counts, gaps and discovery runs see a 巻次 0.1.
- **Credit every volume's creators on its 体現形** (#200 analysis, B-general).
  Rejected:
  - discovered volumes would show no creator;
  - "works by X" would have to be rebuilt from 体現形 upwards;
  - the credit row count would triple.
- **Lift a credit to the 著作 when most volumes carry it** (B-hybrid). Rejected:
  thresholds misfire on 2- and 3-volume series, and they flip rows between
  levels as volumes arrive.
- **One umbrella 著作 holding a series and its companions.** Rejected by the
  owner (decision 4): a relation keeps each 著作 whole and names how they
  relate.
- **Seed work-relation designators in `関連指示子`.** Rejected: that table's
  composite FK from `関連` would let a credit carry 小説化. Credits (ch. 44) and
  work relations (ch. 43) are different relationships.
- **Use 続編 for side stories.** Rejected: #C.1.1.5 defines continuation in time
  or plot. A side story runs alongside the main story.
- **Placeholder original 著作 for edition-in-name 作品** (#56 item 3). Rejected
  by the owner (decision 14).

## Consequences

- **ADR-001 §1:** an anthology is no longer an edition format of 巻. Its volumes
  are 巻 of an anthology 著作.
- **ADR-001 §2:** anthologies leave the `edition_type` list of 巻 (the value
  stays, unused). An anthology 巻's contributions are 内容細目 of an anthology
  著作.
- **ADR-001 §6:** 挿絵者 and 著者 gain a 体現形 level. `unknown` credits may sit
  on a
  体現形, and `関連_不明` lists them with their 著作.
- **The loader's ledger** may now write a null over a credit's former target,
  and splits a row whose sources disagree on its natural key
  (`openspec/changes/related-works/design.md` D9).
- **Access points already written** for anthologies were rewritten once, by a
  script, since the loader keeps them sticky.
- **Follow-up** (cut line B, sub-issues of #200):
  - 内容細目 contribution 著作;
  - a printed volume 0;
  - several parents per 作品;
  - 電子単行本 credits and relations.
