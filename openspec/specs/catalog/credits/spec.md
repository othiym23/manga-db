# catalog/credits Specification

## Purpose

Records who made what. Each person is credited at the level of the collection
model their role belongs to, using NCR2018's role designators (appendix C.2).
"Works by X" queries are then exact, and volume credits are derived rather than
duplicated.

## Requirements

### Requirement: Credits attach to the level the role belongs to

A credit SHALL link one 個人 to exactly one of a 著作, a 表現形, or a 体現形,
with a role. Each role SHALL declare which level it applies to. A credit whose
role does not match the level of its target SHALL be rejected. The seeded roles
SHALL be:

- **著作:** 著者, 美術制作者, 編纂者.
- **表現形:** 訳者, 編者, 挿絵者, レタラー.
- **体現形:** 装丁者, 挿絵者 (an illustrator of one volume only) and 著者 (the
  writer of one volume of an anthology); both owner-sourced, ADR-011 §3.
- **any level:** `unknown`.

#### Scenario: Translator on a work rejected

- **WHEN** a credit with role 訳者 targets a 著作
- **THEN** the insert is rejected

#### Scenario: Solo mangaka

- **WHEN** one 個人 is credited on a 著作 as both 著者 and 美術制作者
- **THEN** both credits are accepted

#### Scenario: An illustrator credited on one volume

- **WHEN** a credit with role 挿絵者 targets the 体現形 of 巻 9 of a light
  novel, and 巻 10 has its own 体現形
- **THEN** the credit is accepted, and it is among 巻 9's derived credits and
  not among 巻 10's

#### Scenario: A writer credited on one anthology volume

- **WHEN** a credit with role 著者 targets the 体現形 of 巻 2 of an anthology
  著作
- **THEN** the credit is accepted

#### Scenario: An illustrator on a work rejected

- **WHEN** a credit with role 挿絵者 targets a 著作
- **THEN** the insert is rejected

### Requirement: Person and role are separate

A 個人 SHALL hold any number of roles, on any number of targets, at any level.
The same combination of 個人, target and role SHALL be recorded at most once.

#### Scenario: Many roles, one person

- **WHEN** one 個人 is 美術制作者 of their own 著作, 編者 of an anthology's
  表現形, and 訳者 of another 著作's English 表現形
- **THEN** all three credits are accepted

#### Scenario: Duplicate credit rejected

- **WHEN** a credit with the same 個人, target and role as an existing credit is
  inserted
- **THEN** the insert is rejected

### Requirement: Roles are sourced and mappable

Each role SHALL record its source (NCR2018 appendix C.2 for the seeded roles). A
role MAY record its JPO-ONIX 著者区分 equivalent. Credits SHALL NOT be added
directly to a 巻.

#### Scenario: No direct volume credit

- **WHEN** a credit is inserted targeting a 巻
- **THEN** the insert is rejected

### Requirement: Name as credited

The name printed for a 個人 on a 体現形 SHALL be recorded once per 体現形 and
個人, whatever roles that 個人 holds there. It is recorded as 著者名 (the name
as printed) and 著者名の読み (its reading). The reading SHALL be katakana only,
in JPRO's form (`docs/domain/bibliographic-data.md`). A printed name SHALL be
rejected unless the 個人 is credited on that 体現形, on its 表現形, on its
著作, or on a 著作 in its 巻's contents. When no printed name is recorded, the
個人's 優先名称 and its reading apply.

The schema SHALL expose each 体現形's derived credits: those of its 巻, except
credits on another 体現形 of the same 巻. Each SHALL carry the printed name
recorded for that 体現形 and 個人, or else the 個人's 優先名称 and its reading.

#### Scenario: Pen name in an anthology

- **WHEN** an anthology 体現形 prints a contributor under a pen name, and the
  contribution 著作 credits that 個人
- **THEN** the printed name is returned for that 体現形, and the 個人's other
  credits and 体現形 still show their 優先名称

#### Scenario: One printed name for several roles

- **WHEN** one 個人 is credited on a 体現形's 著作 as both 著者 and 美術制作者
  and a printed name is recorded for that 体現形
- **THEN** exactly one printed name is stored, and both credits report it

#### Scenario: Printed name needs a credit

- **WHEN** a printed name is recorded for a 個人 who is not credited on that
  体現形, its 表現形, its 著作 or its contents
- **THEN** the write is rejected

#### Scenario: Printed reading is katakana only

- **WHEN** a printed name is recorded with 著者名の読み 「ユー 35」
- **THEN** the write is rejected, and 「ウミコ」 is accepted

#### Scenario: A special edition's credit stays on its own 体現形

- **WHEN** a 巻 has a 通常版 and a 特装版 体現形, and only the 特装版 credits a
  装丁者
- **THEN** the 特装版's derived credits include the 装丁者, and the 通常版's do
  not

### Requirement: Derived volume credits

The schema SHALL expose each 巻's credits, derived from four sources:

1. its own 著作;
2. the 著作 referenced by its contents entries;
3. its 表現形;
4. the 体現形 of that 巻.

Each derived credit SHALL report which of these it came from.

#### Scenario: Anthology volume credits

- **WHEN** an anthology 巻 has an 編者 on its 表現形 and twelve contribution
  entries, each with its own 美術制作者
- **THEN** the 巻's derived credits list the 編者 and all twelve artists, each
  attributed to its contribution 著作

### Requirement: Works by a creator

The schema SHALL support listing, for a 個人:

- every 著作 they are credited on;
- every 表現形 and 体現形 they contributed to;
- for each such 著作, the 巻 that contain it, through direct membership or
  contents entries.

#### Scenario: Contributor's anthology appearances

- **WHEN** a 個人 is credited only on one contribution 著作, which appears in
  two different anthology 巻
- **THEN** the query returns that contribution and both 巻, and no other
  contributions from those anthologies

### Requirement: Unknown roles are reviewable

Credits loaded without a role SHALL use the `unknown` role: on the 著作 for a
series' creators, and on the 体現形 for an anthology manga volume's
contributors. They SHALL be listable for review, each with its 個人 and
the 著作 it belongs to. A credit on a 体現形 SHALL be listed with
that 体現形's 著作, reached through its 巻 and 表現形, and with its 巻次.

#### Scenario: Review queue

- **WHEN** credits with role `unknown` exist
- **THEN** a query lists them with their 著作 and 個人

#### Scenario: An anthology contributor in the review queue

- **WHEN** a credit with role `unknown` targets the 体現形 of 巻 2 of an
  anthology 著作
- **THEN** the review query lists it with the anthology 著作's id and title and
  巻次 `2`
