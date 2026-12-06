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
- **体現形:** 装丁者.
- **any level:** `unknown`.

#### Scenario: Translator on a work rejected

- **WHEN** a credit with role 訳者 targets a 著作
- **THEN** the insert is rejected

#### Scenario: Solo mangaka

- **WHEN** one 個人 is credited on a 著作 as both 著者 and 美術制作者
- **THEN** both credits are accepted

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

A credit SHALL optionally record the name as printed, for example a pen name
used only in one anthology. When it is absent, the 個人's own name applies.

#### Scenario: Pen name in an anthology

- **WHEN** a contribution 著作 credits a 個人 under a pen name
- **THEN** the pen name is returned with that credit, and the 個人's other
  credits are unaffected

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

Credits loaded without a role (from Airtable's role-less 著者 links) SHALL use
the `unknown` role on the 著作. They SHALL be listable for review.

#### Scenario: Review queue

- **WHEN** credits with role `unknown` exist
- **THEN** a query lists them with their 著作 and 個人
