# Spec Delta

## Purpose

Defines how the collection is structured: 著作 → 表現形 → 巻 → 体現形 →
個別資料. The levels follow NCR2018's Group 1 entities. The spec also defines
how a published product is identified by ISBN, and how owned and published
counts are derived. See `docs/domain/glossary.md` and ADR-004.

## ADDED Requirements

### Requirement: Five-level collection hierarchy

The schema SHALL store published materials at five levels:

- 著作: the work.
- 表現形: one language realization of a 著作.
- 巻: one numbered volume within a 表現形's sequence.
- 体現形: one published product of a 巻.
- 個別資料: one owned or wanted copy of a 体現形.

Every 表現形 SHALL belong to exactly one 著作. Every 巻 SHALL belong to exactly
one 表現形, every 体現形 to exactly one 巻, and every commercial
個別資料 to exactly one 体現形.

#### Scenario: A volume cannot exist without an expression

- **WHEN** a 巻 is inserted without a 表現形
- **THEN** the insert is rejected

#### Scenario: Japanese and English editions of one work

- **WHEN** a 著作 has a Japanese 表現形 and an English 表現形, each with its
  own 巻 1
- **THEN** both 巻 rows are accepted, and querying the 著作 returns both
  表現形 with their volumes

### Requirement: Expression language and translation

Each 表現形 SHALL record its language. Each 表現形 SHALL also record whether it
is the original or a translation. A 著作 SHALL have at most one original
表現形.

#### Scenario: Second original expression rejected

- **WHEN** a second 表現形 marked as original is inserted for the same 著作
- **THEN** the insert is rejected

### Requirement: Volume sequences are per expression and edition type

A 巻 SHALL be unique by (表現形, edition type, 巻次). The same 巻次 MAY recur
under a different edition type, such as a 文庫版 run, or under a different
表現形.

#### Scenario: Bunko run renumbers

- **WHEN** a 表現形 has 巻次 `1` as a regular edition and 巻次 `1` as a
  文庫版
- **THEN** both are accepted

#### Scenario: Duplicate volume rejected

- **WHEN** a second 巻 with the same 表現形, edition type and 巻次 is inserted
- **THEN** the insert is rejected

### Requirement: Natural ordering of 巻次

Ordering 巻 by 巻次 SHALL compare digit runs numerically. Interstitial volumes
`x.y` SHALL sort after `x` and before `x+1`.

#### Scenario: Decimal interstitial volumes

- **WHEN** 巻 with 巻次 `25.10`, `25`, `25.2`, `26` and `3` are ordered by
  巻次
- **THEN** the order is `3`, `25`, `25.2`, `25.10`, `26`

### Requirement: ISBN identity of a 体現形

A 体現形's ISBN SHALL be stored only as a 13-digit ISBN-13 with a valid check
digit. It SHALL be unique across all 体現形. A 体現形 MAY have no ISBN.

#### Scenario: Invalid check digit rejected

- **WHEN** a 体現形 is stored with ISBN `9784088820790` (bad check digit)
- **THEN** the write is rejected

#### Scenario: Barcode resolves to one product

- **WHEN** two 体現形 are stored with the same valid ISBN
- **THEN** the second write is rejected

#### Scenario: Lookup by scanned ISBN

- **WHEN** the collection is queried by a valid ISBN that is stored
- **THEN** exactly one 体現形 is returned, with its 巻, 表現形, 著作, and
  any 個別資料 and their statuses

### Requirement: Publication statements as printed

A 体現形 SHALL record 出版者 and 頒布者 as free text, transcribed as printed. It
SHALL optionally link to a シリーズ. 出版者 and 頒布者 SHALL be independent of
the シリーズ's 出版社.

#### Scenario: Brand company differs from label's publisher

- **WHEN** a 体現形 under a KADOKAWA シリーズ records 出版者
  `メディアファクトリー` and 頒布者 `KADOKAWA`
- **THEN** both values are stored and returned unchanged

### Requirement: シリーズ as printed, with marks

A シリーズ is the publisher's series printed on the volume (NCR2018 §2.10
シリーズ表示), known in the trade as a レーベル. A シリーズ SHALL record its
name as printed on the spine, its reading, and its 出版社. User interfaces MAY
label it レーベル. A 体現形 MAY record its number within the シリーズ, as
printed (for example `N295-01`).

A シリーズ SHALL have zero or more marks (結合商標: the logo combined with the
name, as printed), each an image with an optional description and a display
order. A 体現形 MAY record which mark it bears, which SHALL belong to its
own シリーズ. The schema SHALL expose each
体現形's mark: the one it records, or else its シリーズ's first mark by display
order.

#### Scenario: One シリーズ, two marks

- **WHEN** 百合姫コミックス has an older and a newer mark, and one 体現形
  records the older one
- **THEN** that 体現形 shows the older mark, and the シリーズ's other
  体現形 show the first by display order

#### Scenario: Mark of another シリーズ rejected

- **WHEN** a 体現形 records a mark that belongs to a different シリーズ
- **THEN** the write is rejected

### Requirement: Carrier type

Each 体現形 SHALL record a キャリア種別 of either `冊子` or `オンライン資料`.

#### Scenario: Unknown carrier type rejected

- **WHEN** a 体現形 is stored with a キャリア種別 outside the two allowed values
- **THEN** the write is rejected

### Requirement: Adult-content mark as printed

Each 体現形 SHALL record whether its cover or obi carries the 成年コミック
mark. The value SHALL default to false. It SHALL be independent of any
対象利用者 classification.

#### Scenario: Marked product

- **WHEN** a 体現形 is stored with the 成年コミック mark set
- **THEN** the value is returned with the 体現形, and with its rows in the
  format views

### Requirement: Format views

The schema SHALL provide views:

- 紙単行本: 体現形 whose キャリア種別 is `冊子`.
- 電子単行本: 体現形 whose キャリア種別 is `オンライン資料`.

Each row SHALL carry its 巻次, 表現形 language, 著作 title, シリーズ, and ISBN.

#### Scenario: Paper and digital releases of one volume

- **WHEN** a 巻 has one `冊子` 体現形 and one `オンライン資料` 体現形
- **THEN** 紙単行本 returns the first, 電子単行本 returns the second, and
  neither returns both

### Requirement: Published and owned counts

A run is the 巻 of one 表現形 with one edition type, for example the regular
tankōbon or the 文庫版 of the Japanese 表現形. Each run SHALL record 既刊, the
number of volumes published, as an optional value maintained by hand or by
discovery. The schema SHALL expose, per run, 所持: the number of distinct 巻
with at least one 個別資料 in an owned status (`purchased`, `shelved`, `boxed`,
or `stored`). 所持 SHALL be derived from 個別資料, never stored.

#### Scenario: Owned count derived from copies

- **WHEN** a run has 巻 1–3, where 巻 1 and 2 each have a `shelved`
  個別資料 and 巻 3 has only a `want` 個別資料
- **THEN** that run's 所持 is 2

#### Scenario: Duplicate copies count once

- **WHEN** 巻 1 has two `shelved` 個別資料
- **THEN** 巻 1 contributes 1 to 所持

#### Scenario: Runs counted separately

- **WHEN** the owner owns all 10 regular 巻 of a 表現形 and 2 of its 文庫版 巻
- **THEN** the regular run's 所持 is 10, the 文庫版 run's 所持 is 2, and neither
  count includes the other

### Requirement: Wanted copies are 個別資料

A volume on the purchase list SHALL be a 個別資料 whose status is in the
want-list set (`pending`, `research`, `queued`, `want`, `in cart`,
`proxy request`, `ordered`). A 個別資料 SHALL reference either a 体現形 or a
doujinshi, never both and never neither.

#### Scenario: Purchase list query

- **WHEN** the collection is queried for 個別資料 with status `want` or `queued`
- **THEN** each result includes its 体現形's ISBN, 巻次, シリーズ and 出版社,
  and the 著作 title
