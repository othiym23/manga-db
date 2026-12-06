# catalog/classification Specification

## Purpose

Classifies 著作 and 巻 using controlled vocabularies, recording provenance for
both each vocabulary and each assignment. It covers audience (対象利用者) and
genre or form (著作の形式) now, and leaves room for subject, theme, and
content-advisory vocabularies later. It also records each 著作's serialization
status (`serialization_status`).

## Requirements

### Requirement: Vocabularies carry provenance

Each vocabulary SHALL record:

- its name;
- its maintainer;
- its authority level: standard, platform, or personal;
- an optional source URL;
- an optional version or retrieval date;
- its role: 対象利用者, 著作の形式, or another role added later.

#### Scenario: Missing authority level rejected

- **WHEN** a vocabulary is inserted without an authority level
- **THEN** the insert is rejected

#### Scenario: Owner's vocabulary alongside a standard one

- **WHEN** a personal vocabulary and a standard vocabulary both have the role
  著作の形式
- **THEN** both are accepted, and their terms are distinguishable by vocabulary

### Requirement: Terms belong to one vocabulary

Each term SHALL belong to exactly one vocabulary. Its label SHALL be unique
within that vocabulary. A term MAY carry an external identifier, such as an NDL
authority URI, and an optional definition.

#### Scenario: Same label in two vocabularies

- **WHEN** the label `百合` exists in the owner's vocabulary and in an imported
  platform vocabulary
- **THEN** both terms are accepted as distinct terms

#### Scenario: Duplicate label in one vocabulary rejected

- **WHEN** a second term labelled `百合` is added to the same vocabulary
- **THEN** the insert is rejected

### Requirement: Assignments carry provenance

An assignment SHALL apply one term to exactly one 著作 or exactly one 巻. It
SHALL record:

- its source: `owner` or `import`;
- for imports, the name of the source and the retrieval date;
- the time it was made;
- whether it includes the term or excludes it;
- an optional note.

The same term SHALL be assigned to the same target at most once per source, so
one source cannot both include and exclude a term.

#### Scenario: Assignment to both a work and a volume rejected

- **WHEN** an assignment names both a 著作 and a 巻
- **THEN** the insert is rejected

#### Scenario: Import without retrieval date rejected

- **WHEN** an assignment with source `import` has no retrieval date
- **THEN** the insert is rejected

#### Scenario: Owner and import assign the same term

- **WHEN** the owner and an import both assign one term to the same 著作
- **THEN** both assignments exist, and each reports its own source

### Requirement: シリーズ defaults, any role

A シリーズ MAY carry default terms of any role. A 著作's effective terms SHALL
be:

- the defaults of every シリーズ under which its 体現形 are issued, plus
- the terms directly included on the 著作, minus
- the terms directly excluded on the 著作.

The same rule SHALL apply to every role. When the owner's assignment and an
import's assignment disagree about the same term on the same target, the owner's
SHALL decide. Label defaults SHALL be derived when queried, not stored as
assignments. Each effective term SHALL report whether it is direct or inherited,
and if inherited, from which シリーズ.

A 巻's effective terms SHALL be its 著作's effective terms, plus the terms
directly included on the 巻, minus the terms directly excluded on the 巻.

#### Scenario: Volume-level exclusion

- **WHEN** a 著作 has effective term 4コマ, and one of its 巻 directly excludes
  4コマ
- **THEN** that 巻's effective terms omit 4コマ, and the 著作's other 巻 keep it

#### Scenario: Label defaults in two roles

- **WHEN** まんがタイムKRコミックス defaults to 4コマ (著作の形式) and 青年
  (対象利用者), and a 著作 under it has no direct assignments
- **THEN** its effective terms are 4コマ and 青年, both reported as inherited
  from that シリーズ

#### Scenario: Direct terms add to inherited ones

- **WHEN** a 著作 under まんがタイムKRコミックス is directly assigned 百合
- **THEN** its effective terms are 4コマ, 青年, and 百合, with 百合 reported as
  direct

#### Scenario: Excluding an inherited term

- **WHEN** a story-manga 著作 under まんがタイムKRコミックス directly excludes
  4コマ
- **THEN** its effective terms are 青年 only

#### Scenario: Owner overrides an import

- **WHEN** an import excludes 百合 from a 著作 and the owner includes it
- **THEN** 百合 is among the 著作's effective terms

#### Scenario: Overriding a label's audience

- **WHEN** a 著作 under a シリーズ defaulting to 女性 directly includes 青年 and
  directly excludes 女性
- **THEN** its effective 対象利用者 is 青年 only

### Requirement: Filter purchase list by classification, publisher, and label

The schema SHALL support querying the purchase list, filtered in turn by:

1. an effective term of any role;
2. 出版社;
3. シリーズ.

#### Scenario: Yuri, one publisher

- **WHEN** wanted 個別資料 are filtered by 著作の形式 `百合` and 出版社 一迅社
- **THEN** only wanted copies of 百合 著作 whose 体現形 are linked
  to 出版社 一迅社 are returned, whether or not they belong to a シリーズ

### Requirement: Serialization status

Each 著作 SHALL have a `serialization_status` of `ongoing`, `completed`,
`cancelled`, or `hiatus`. The default SHALL be `ongoing`. No standard defines
these values, so the identifiers are English (ADR-004); the Japanese words
連載中, 完結, 打ち切り and 休載 are display labels only.

#### Scenario: Invalid status rejected

- **WHEN** a 著作 is stored with any other `serialization_status` value
- **THEN** the write is rejected

#### Scenario: New work defaults to ongoing

- **WHEN** a 著作 is stored without a `serialization_status`
- **THEN** its `serialization_status` is `ongoing`
