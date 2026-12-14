# Spec Delta

## MODIFIED Requirements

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
