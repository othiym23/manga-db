# Spec Delta

## ADDED Requirements

### Requirement: Works relate to works under a designator

The schema SHALL record a relationship between two 著作 as one row naming a
記述対象, a 関連先 and a designator. The designator names what the 関連先 is to
the 記述対象 (NCR2018 付録C.1; `docs/domain/glossary.md`). Two 著作 SHALL have
at most one relationship, whichever 著作 is the 記述対象. A 著作 SHALL NOT
relate to itself. The designator SHALL come from the work-relation vocabulary.
A 著作 that takes part in a relationship SHALL NOT be deletable.

#### Scenario: A novelization relates to its manga

- **WHEN** a relationship is inserted with the manga 著作 as 記述対象, the
  novel 著作 as 関連先 and the designator 小説化
- **THEN** it is accepted

#### Scenario: The reversed pair is rejected

- **WHEN** 著作 A is related to 著作 B, and a relationship from B to A is
  inserted
- **THEN** the insert is rejected

#### Scenario: A work cannot relate to itself

- **WHEN** a relationship is inserted with the same 著作 as 記述対象 and 関連先
- **THEN** the insert is rejected

#### Scenario: A designator outside the vocabulary is rejected

- **WHEN** a relationship is inserted with the designator 映画化, which the
  vocabulary does not hold
- **THEN** the insert is rejected

#### Scenario: A related work cannot be deleted

- **WHEN** a 著作 that is the 関連先 of a relationship is deleted
- **THEN** the delete is rejected

### Requirement: Work-relation designators are sourced and labelled

Each designator in the work-relation vocabulary SHALL record its inverse term,
an English label for the term and for its inverse, and its source. The seeded
designators SHALL be アンソロジー, スピンオフ, 外伝, 小説化, 漫画化, 増補,
ガイド, 図版, 付属, 続編, 過去編 and `unknown`. Their inverses SHALL be, in
order: 原作, 原作, 本編, 小説化の原作, 漫画化の原作, 増補の対象, ガイドの対象,
図版の対象, 本体, 前編, 正編 and `unknown`. A designator that is not an
NCR2018 付録C.1 term SHALL name the NCR2018 term it falls under in its source.

#### Scenario: Every seeded designator has an inverse and English labels

- **WHEN** the vocabulary is read
- **THEN** each of the twelve seeded designators has a non-empty inverse,
  English label, English inverse label and source, and 外伝's inverse is 本編

#### Scenario: A local designator names its broader term

- **WHEN** the vocabulary rows アンソロジー, スピンオフ and 外伝 are read
- **THEN** each source names 付録C.1 #C.1.0 and the broader term 派生

### Requirement: Related works read in both directions

The schema SHALL list, for any 著作, every 著作 related to it. Each related
著作 SHALL be listed with the designator and English label as seen from the
given 著作: the term when the given 著作 is the 記述対象, else the inverse.

#### Scenario: A series lists its anthology, and the anthology its series

- **WHEN** an anthology 著作 is the 関連先 of a series 著作 under アンソロジー
- **THEN** the series lists the anthology with アンソロジー and "anthology", and
  the anthology lists the series with 原作 and its inverse English label

### Requirement: Relations without a category are reviewable

A relationship whose category is not known SHALL use the designator `unknown`.
Such relationships SHALL be listable for review with both 著作.

#### Scenario: Review list of unknown relations

- **WHEN** a relationship with designator `unknown` exists between two 著作
- **THEN** a query lists it with both 著作's titles, and a relationship under
  any other designator is not listed
