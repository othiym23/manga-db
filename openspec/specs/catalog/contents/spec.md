# catalog/contents Specification

## Purpose

Records what each 巻 contains: chapter ranges, whole works (one-shots and
anthology contributions), and typed extras. The owner can then see which content
they own across every edition and collection, what is missing, and whether a
volume in hand duplicates content already owned. A collection is itself
a 著作 that contains other 著作 (NCR2018 §0.3.1 a).

## Requirements

### Requirement: Ordered contents list per volume

A 巻 SHALL have zero or more contents entries, each with a position that is
unique within that 巻. An entry SHALL be exactly one of:

- **a chapter range:** a 著作 (defaulting to the 巻's own 著作), and the first
  and last chapter numbers of that 著作, inclusive, where the first is not
  greater than the last;
- **a whole work:** a 著作 contained complete, such as a one-shot, a short
  story, or an anthology contribution;
- **an extra:** a contents-type term, a title, and the 著作 it belongs to
  (defaulting to the 巻's own 著作; for example a 番外編 of another series). The
  title is as printed, or descriptive where nothing is printed. It MAY be
  omitted only for apparatus.

Chapter numbers SHALL be whole numbers. A chapter numbered with a decimal
(`9.5`, `10.10`) SHALL be recorded as an extra whose title is its number as
printed, never as a range endpoint. A chapter published in parts for
serialization (`5.1`, `5.2`, `5.3`, read together as chapter 5) SHALL be
recorded as its whole-number chapter; the parts MAY be listed in the entry's
notes. A volume that holds only some parts of a chapter lists that chapter.

#### Scenario: Entry of more than one kind rejected

- **WHEN** a contents entry has the fields of more than one kind, or of none
- **THEN** the insert is rejected

#### Scenario: Anthology contents

- **WHEN** an anthology 巻, belonging to an anthology 著作, lists twelve
  whole-work entries, each a different contribution 著作
- **THEN** all twelve are accepted, and each contribution 著作 can be queried
  for the anthology volumes containing it

#### Scenario: One-shot reprinted as a bonus

- **WHEN** a one-shot 著作 appears as a whole-work entry in an author's
  短編集 and again at the end of a series 巻
- **THEN** both entries reference the same 著作

#### Scenario: Decimal range endpoint rejected

- **WHEN** a chapter range is entered as 1–9.5
- **THEN** the insert is rejected

#### Scenario: Decimal chapter as a named extra

- **WHEN** a 巻 contains chapters 1–9 and a chapter numbered `9.5`
- **THEN** it has a chapter-range entry 1–9 and an extra titled `9.5` belonging
  to the same 著作

#### Scenario: Chapter published in parts

- **WHEN** a collected 巻 contains parts 5.1, 5.2 and 5.3 of a web serial
- **THEN** its chapter range includes chapter 5, and no extra is recorded for
  the parts

#### Scenario: Inverted range rejected

- **WHEN** a chapter range has a first chapter greater than its last
- **THEN** the insert is rejected

### Requirement: Contents types distinguish content from apparatus

Contents types SHALL be terms in a vocabulary whose role is contents type, so
they carry provenance like other classification terms. Each type SHALL be marked
as either unique content or apparatus. The vocabulary SHALL include an
`unclassified` type, marked as unique content.

#### Scenario: Apparatus does not count toward completeness

- **WHEN** two editions differ only in a 目次 entry, marked as apparatus
- **THEN** owning either edition gives the same content coverage

### Requirement: Content coverage per work and language

The schema SHALL expose content coverage for each combination of 著作 and
language, drawing on owned 個別資料 across all editions. Coverage SHALL include:

- the union of owned chapter ranges;
- whole works owned, through any collection or volume containing them;
- the unique-content extras owned.

A chapter range covers every whole-number chapter from its first to its last,
inclusive, so ranges 1–9 and 10–18 together cover 1–18 with no gap between them.
Extras are matched across editions and collections by their 著作 and title
within one language: two extras in the same language with the same 著作 and
title are the same content. Extras vary between translations, so a translated
edition's extras are never compared with the original's. Extras printed under
different titles are matched only once the owner gives them the same title.

It SHALL also expose gaps:

- chapter ranges known to exist (from any 巻 of that 著作) but not owned in that
  language;
- unique-content extras present in any edition in that language but not owned in
  it.

#### Scenario: Omnibus covers singles

- **WHEN** the owner owns an English omnibus whose contents are chapters 1–27,
  and the English singles 1–3 contain chapters 1–9, 10–18 and 19–27
- **THEN** English coverage of that 著作 includes chapters 1–27, and the singles
  show no gap

#### Scenario: Edition-only extra is a gap

- **WHEN** the regular 巻 2 contains a 描き下ろし extra that the 新装版 does
  not, and the owner owns only the 新装版
- **THEN** that extra is reported as a gap

#### Scenario: Edition-only decimal chapter is a gap

- **WHEN** the singles contain chapters 1–9, the 完全版 contains chapters 1–9
  and an extra titled `9.5`, and the owner owns only the singles
- **THEN** extra `9.5` is reported as a gap, and chapters 1–9 are not

#### Scenario: Extras compared within their language

- **WHEN** a ja edition contains an extra titled `おまけ漫画`, an en edition
  contains an extra titled `Bonus comic`, and the owner owns only the en edition
- **THEN** `おまけ漫画` is a gap for ja only, and nothing is a gap for en

#### Scenario: Languages are separate

- **WHEN** the owner owns chapters 1–50 in Japanese and 51–100 in English
- **THEN** neither the Japanese nor the English coverage is complete

#### Scenario: One-shot owned through a collection

- **WHEN** the owner owns a 短編集 containing a one-shot 著作, and later scans a
  series 巻 that reprints the same one-shot
- **THEN** the lookup reports the one-shot as already owned

### Requirement: Duplicate-content check on lookup

Looking up a 体現形 by ISBN SHALL report which of its 巻's contents are already
covered by other owned 個別資料 in the same language, and which are not.

#### Scenario: Scanning a 完全版

- **WHEN** a scanned 完全版 contains chapters 37–45, and the owner owns a
  regular 巻 containing chapters 37–45
- **THEN** the lookup reports chapters 37–45 as already owned, and no new
  content

### Requirement: Fallback when contents are unknown

Where a 巻 has no contents entries, coverage SHALL fall back to the per-run
所持 count, and SHALL report that 巻's contents as unknown, not as missing.

#### Scenario: Volume with no contents

- **WHEN** an owned 巻 has no contents entries
- **THEN** coverage lists it as contents-unknown, and it contributes to 所持

### Requirement: Bonus items as 付属・付加

A 体現形 MAY be recorded as 付属・付加 of another 体現形: issued with it, with
no relationship between their contents, such as a shop-specific 小冊子
accompanying a particular release (NCR2018 付録C.1 #C.1.3.4). Ownership of the
accompanying 体現形 SHALL be tracked by its own 個別資料, independently of the
main 体現形.

#### Scenario: Shop bonus wanted separately

- **WHEN** the owner owns a 体現形 but not the Animate 小冊子 issued with it
- **THEN** the 小冊子 can carry its own 個別資料 with status `want`, and the
  main 体現形's ownership is unaffected

#### Scenario: A 体現形 does not accompany itself

- **WHEN** a 体現形 is recorded as 付属・付加 of itself
- **THEN** the write is rejected
