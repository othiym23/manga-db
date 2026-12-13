# catalog/creator-authority Specification

## Purpose

Treats each 個人 as an authority record, following NDL. Names used separately
are linked 個人, circles are records with members, and a 個人 can carry NDL's
典拠ID. Background is in `docs/domain/bibliographic-data.md`.

## Requirements

### Requirement: Pen names are linked 個人

A person who uses names separately SHALL be recorded as one 個人 per name. The
個人 SHALL be linked to each other by a relationship with 関連指示子 別名. A
relationship SHALL link two different 個人, and SHALL be recorded at most once
per pair, regardless of direction. The schema SHALL list, for a 個人, every
other 個人 linked to it.

#### Scenario: Two pen names linked

- **WHEN** 個人 A and 個人 B are linked as 別名
- **THEN** listing A's linked names returns B, and listing B's returns A

#### Scenario: A pair is linked once

- **WHEN** A is linked to B, and then B is linked to A
- **THEN** the second link is rejected

#### Scenario: No self-link

- **WHEN** a 個人 is linked to itself
- **THEN** the write is rejected

### Requirement: Circles have members

A サークル SHALL have a name and a reading. The reading follows the same rules
as a 個人's 優先名称の読み. A サークル MAY record a romaji form of its name and
URLs. A 個人 MAY belong to any number of サークル, and a サークル MAY have any
number of members, including none. A サークル SHALL NOT need a member or a
同人誌 to be recorded. Each membership SHALL be recorded at most once.

#### Scenario: A creator in two circles

- **WHEN** one 個人 is a member of two サークル
- **THEN** both memberships are accepted, and listing either circle's members
  returns that 個人

#### Scenario: A circle stands alone

- **WHEN** a サークル is stored with no members and no 同人誌
- **THEN** the write is accepted

#### Scenario: Circle reading follows the name rules

- **WHEN** a サークル is stored with an empty reading, or with a reading that
  has no katakana character
- **THEN** the write is rejected

#### Scenario: A circle in use cannot be deleted

- **WHEN** a サークル with members is deleted
- **THEN** the delete is rejected

### Requirement: NDL authority identifier

A 個人 MAY record NDL's 典拠ID, as given in Web NDL Authorities. A 典拠ID SHALL
consist of digits only. It SHALL identify at most one 個人.

#### Scenario: A 典拠ID is unique

- **WHEN** two 個人 are stored with the same 典拠ID
- **THEN** the second write is rejected

#### Scenario: A malformed 典拠ID is rejected

- **WHEN** a 個人 is stored with 典拠ID 「auth/00960195」
- **THEN** the write is rejected, and 「00960195」 is accepted
