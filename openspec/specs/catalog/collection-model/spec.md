# catalog/collection-model Specification

## Purpose

Defines how the collection is structured: 著作 → 表現形 → 巻 → 体現形 →
個別資料. The levels follow NCR2018's Group 1 entities. The spec also defines
how a published product is identified by ISBN, and how owned and published
counts are derived. See `docs/domain/glossary.md` and ADR-008.

## Requirements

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

The database SHALL normalize every ISBN written to a 体現形, and every ISBN used
for lookup, whatever the entry path: full-width characters become their standard
forms, hyphens and spaces are removed, and an ISBN-10 (including one whose check
digit is `X`) becomes its ISBN-13. An ISBN-10 with an invalid check digit SHALL
be rejected, not converted. How an ISBN was entered is not kept.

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

#### Scenario: ISBN-10 stored as ISBN-13

- **WHEN** a 体現形 is stored with ISBN `4-08-882079-7`
- **THEN** its ISBN reads back as `9784088820798`

#### Scenario: Typed lookup in any form

- **WHEN** `9784088820798` is stored, and the collection is queried by
  `978-4-08-882079-8`, by `4088820797`, or by the full-width
  `９７８－４－０８－８８２０７９－８`
- **THEN** each query returns that 体現形

#### Scenario: Bad ISBN-10 check digit rejected

- **WHEN** a 体現形 is stored with ISBN `4088820790`
- **THEN** the write is rejected

#### Scenario: Price barcode scanned by mistake

- **WHEN** the collection is queried by a 13-digit code that starts with `192`
  (the 書籍JAN price and classification barcode)
- **THEN** no 体現形 is returned, and the result says the code is the price
  barcode, not an ISBN

### Requirement: Publication statements as printed

A 体現形 SHALL record 出版者 and 頒布者 as free text, transcribed as printed.
Every 体現形 SHALL also link to exactly one 出版社: the house its シリーズ
belongs to now, or, with no シリーズ, the house that publishes it now. That link
is used for filtering. Where a house was absorbed by another (Media Factory or
ASCII Media Works into KADOKAWA), the link names the absorbing house, and the
printed history stays in 出版者. 出版者 and 頒布者 SHALL be independent of the
link.

#### Scenario: Brand company differs from label's publisher

- **WHEN** a 体現形 linked to 出版社 KADOKAWA records 出版者
  `メディアファクトリー` and 頒布者 `KADOKAWA`
- **THEN** both values are stored and returned unchanged

#### Scenario: Label that outlived its publisher

- **WHEN** MFコミックス belongs to 出版社 KADOKAWA, and one of its 体現形 was
  printed before the merger with 出版者 `メディアファクトリー`
- **THEN** that 体現形 is a member of KADOKAWA's MFコミックス, filtering the
  purchase list by KADOKAWA returns it, and its 出版者 is returned as
  `メディアファクトリー`

#### Scenario: Volume without a 出版社 rejected

- **WHEN** a 体現形 is inserted without a 出版社
- **THEN** the insert is rejected

### Requirement: シリーズ membership as printed

A シリーズ is the publisher's series printed on the volume (NCR2018 §2.10
シリーズ表示), known in the trade as a レーベル. A シリーズ SHALL record its
name as printed on the spine, its reading, and its 出版社. User interfaces MAY
label it レーベル.

A 体現形 SHALL belong to at most one シリーズ, recorded as a separate membership
fact, never as an empty value on the 体現形. The membership MAY record
the 体現形's number within the シリーズ, as printed (for example `N295-01`).
The シリーズ SHALL belong to the 体現形's own 出版社. A membership SHALL NOT be
removed while the 体現形 records a mark of that シリーズ. A 体現形 with no
membership has no シリーズ printed.

Where the owner does not yet know whether a 体現形 has a シリーズ, it SHALL be
recorded as awaiting review, also as a separate fact. A 体現形 SHALL NOT be both
a member of a シリーズ and awaiting review.

#### Scenario: Volume with no シリーズ in the publisher filter

- **WHEN** a wanted 体現形 linked to 出版社 太田出版 has no シリーズ membership
- **THEN** filtering the purchase list by 太田出版 returns it, and its
  シリーズ is reported as none

#### Scenario: シリーズ of another publisher rejected

- **WHEN** a 体現形 linked to 出版社 一迅社 is made a member of a シリーズ
  belonging to KADOKAWA
- **THEN** the write is rejected

#### Scenario: Membership removal stranding a mark rejected

- **WHEN** a 体現形 records MFコミックス's older mark, and its MFコミックス
  membership is deleted
- **THEN** the delete is rejected

#### Scenario: Unknown シリーズ awaits review

- **WHEN** a 体現形 is recorded as awaiting シリーズ review
- **THEN** it appears in the review queue, and adding a シリーズ membership for
  it is rejected until the review record is removed

### Requirement: Marks as printed

A mark (結合商標: the logo combined with the name, as printed) SHALL belong to
exactly one シリーズ or exactly one 出版社. Each mark is an image with an
optional description and a display order. A 体現形 MAY record which mark it
bears, as a separate fact; that mark SHALL belong to the 体現形's シリーズ, or,
for a 体現形 with no シリーズ, to its 出版社. The schema SHALL expose each
体現形's mark: the one it records; else its シリーズ's first mark by display
order; else, with no シリーズ, its 出版社's first mark.

#### Scenario: One シリーズ, two marks

- **WHEN** 百合姫コミックス has an older and a newer mark, and one 体現形
  records the older one
- **THEN** that 体現形 shows the older mark, and the シリーズ's other
  体現形 show the first by display order

#### Scenario: Mark of another シリーズ rejected

- **WHEN** a 体現形 records a mark that belongs to a different シリーズ
- **THEN** the write is rejected

#### Scenario: Publisher mark on a volume with no シリーズ

- **WHEN** 講談社 has a mark, and a 講談社 体現形 has no シリーズ
- **THEN** that 体現形 shows 講談社's mark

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

- 紙単行本: 体現形 whose キャリア種別 is `冊子` and whose 巻 has edition type
  単行本.
- 電子単行本: 体現形 whose キャリア種別 is `オンライン資料` and whose 巻 has
  edition type 単行本.
- 体現形_冊子: every 体現形 whose キャリア種別 is `冊子`.
- 体現形_オンライン資料: every 体現形 whose キャリア種別 is `オンライン資料`.

Each row SHALL carry its 巻次, 表現形 language, 著作 title, シリーズ, and ISBN.

#### Scenario: Paper and digital releases of one volume

- **WHEN** a 単行本 巻 has one `冊子` 体現形 and one `オンライン資料` 体現形
- **THEN** 紙単行本 and 体現形_冊子 return the first, 電子単行本 and
  体現形_オンライン資料 return the second, and no view returns both

#### Scenario: Other edition types only in the carrier views

- **WHEN** a magazine issue and a 文庫版 巻 each have an `オンライン資料` 体現形
- **THEN** 体現形_オンライン資料 returns both, and 電子単行本 returns neither

### Requirement: Published and owned counts

A run is the 巻 of one 表現形 with one edition type, for example the regular
単行本 or the 文庫版 of the Japanese 表現形. Each run SHALL record 既刊, the
number of volumes published, as an optional value maintained by hand or by
discovery. The schema SHALL expose, per run, 所蔵: the number of distinct 巻
with at least one 個別資料 in an owned status (`purchased`, `shelved`, `boxed`,
`stored`, or `superseded`). 所蔵 SHALL be derived from 個別資料, never stored.

#### Scenario: Owned count derived from copies

- **WHEN** a run has 巻 1–3, where 巻 1 and 2 each have a `shelved`
  個別資料 and 巻 3 has only a `want` 個別資料
- **THEN** that run's 所蔵 is 2

#### Scenario: Duplicate copies count once

- **WHEN** 巻 1 has two `shelved` 個別資料
- **THEN** 巻 1 contributes 1 to 所蔵

#### Scenario: Runs counted separately

- **WHEN** the owner owns all 10 regular 巻 of a 表現形 and 2 of its 文庫版 巻
- **THEN** the regular run's 所蔵 is 10, the 文庫版 run's 所蔵 is 2, and neither
  count includes the other

#### Scenario: Superseded copies count as owned

- **WHEN** a run has 巻 1 with a `superseded` 個別資料 and 巻 2 with a `shelved`
  個別資料
- **THEN** that run's 所蔵 is 2

### Requirement: Wanted copies are 個別資料

A volume on the purchase list SHALL be a 個別資料 whose status is in the
want-list set (`pending`, `research`, `queued`, `want`, `in cart`,
`proxy request`, `ordered`). A 個別資料 SHALL reference either a 体現形 or a
doujinshi, never both and never neither.

#### Scenario: Purchase list query

- **WHEN** the collection is queried for 個別資料 with status `want` or `queued`
- **THEN** each result includes its 体現形's ISBN, 巻次, シリーズ and 出版社,
  and the 著作 title

### Requirement: A person's preferred name and its reading

Each 個人 SHALL have a 優先名称, the name chosen to identify them (NCR2018
#6.1), and a 優先名称の読み, its reading (NCR2018 #6.1.5). Both are required.
The reading follows NDL's rules (`docs/domain/bibliographic-data.md`):

- it SHALL consist only of katakana (with ー and ・), Latin letters, Arabic
  numerals, spaces and symbols;
- it SHALL contain at least one katakana character;
- hiragana and kanji SHALL be rejected.

A name with a family/given structure SHALL be written as family name, 「, 」
(comma and one half-width space), given name. This applies to the 優先名称, its
reading and its ローマ字読み形 alike. A name without that structure is written
as one unit. Each of the three SHALL contain at most one 「, 」, and all three
SHALL contain the same number.

Title readings (著作, 表現形, シリーズ) SHALL remain katakana only.

#### Scenario: Reading may keep Latin letters and digits

- **WHEN** a 個人 is stored with 優先名称 「山田, J太」 and reading
  「ヤマダ, Jタ」, or with 優先名称 「マポロ3号」 and reading 「マポロ 3ゴウ」
- **THEN** the write succeeds

#### Scenario: Reading needs a katakana character

- **WHEN** a 個人 is stored with 優先名称 「FLOWERCHILD」 and reading
  「FLOWERCHILD」
- **THEN** the write is rejected, and the reading 「フラワーチャイルド」 is
  accepted

#### Scenario: Reading must be katakana

- **WHEN** a 個人 is stored with a 優先名称の読み written in hiragana, or
  containing kanji
- **THEN** the write is rejected

#### Scenario: Name and reading are required

- **WHEN** a 個人 is stored without a 優先名称 or without a 優先名称の読み
- **THEN** the write is rejected

#### Scenario: Comma form must be consistent

- **WHEN** a 個人 is stored with 優先名称 「龍, 幸伸」, reading 「タツユキノブ」
  and romaji 「Tatsu, Yukinobu」
- **THEN** the write is rejected, because the reading has no 「, 」 while the
  other two have one

#### Scenario: Malformed separators are rejected

- **WHEN** a 優先名称の読み contains `,` without a following space, a full-width
  `，`, or two 「, 」 separators
- **THEN** the write is rejected

#### Scenario: Title readings stay katakana only

- **WHEN** a 著作 is stored with a reading containing a Latin letter or a comma
- **THEN** the write is rejected

### Requirement: A superseded copy has its own status

個別資料 status SHALL include `superseded`, for a copy the owner keeps after a
later edition replaced it. It is distinct from `duplicate`, a second copy of the
same 体現形.

#### Scenario: A copy can be marked superseded

- **WHEN** a 個別資料 is written with status `superseded`
- **THEN** the write succeeds and the status reads back as `superseded`

### Requirement: Romaji display form

The schema SHALL give each 個人's ローマ字読み形 in display form: a name in
comma form 「Surname, Givenname」 is shown as 「SURNAME Givenname」, and a name
without a comma is shown unchanged. The display form SHALL be computed from the
stored value, not stored.

#### Scenario: Surname in capitals

- **WHEN** a 個人 has ローマ字読み形 「Katsuragi, Hajime」
- **THEN** its display form is 「KATSURAGI Hajime」

#### Scenario: One-word name unchanged

- **WHEN** a 個人 has ローマ字読み形 「Kuzushiro」
- **THEN** its display form is 「Kuzushiro」

### Requirement: A 著作 can be marked as an anthology

A 著作 SHALL record whether it is an anthology: a compilation of works by
different creators, with one or more volumes. A 著作 SHALL NOT be an anthology
unless it is marked so. An anthology's volumes are 巻 of the anthology 著作, not
of the series it is based on.

#### Scenario: A new work is not an anthology

- **WHEN** a 著作 is inserted without saying whether it is an anthology
- **THEN** it is recorded as not an anthology

#### Scenario: An anthology is marked

- **WHEN** a 著作 is inserted marked as an anthology
- **THEN** reading it back shows it as an anthology

### Requirement: A printed 出版社 name is a variant of a 出版社

The schema SHALL record 出版社 name variants: a 出版者 name as printed, unique
after the normalization used for matching (NFKC, with white space removed). A
variant SHALL be either unlinked or linked to exactly one 出版社, and an
unlinked variant MAY carry one suggested 出版社.

One view SHALL be the name source for matching a printed 出版者 to a 出版社: one
row for each 出版社's native name, and one for each linked variant's name, each
with its 出版社's id. A printed 出版者 SHALL match a 出版社 when one of that
出版社's names in the view is contained in it after normalization; several of
one 出版社's names matching SHALL count as that one 出版社. An unlinked
variant's name SHALL match nothing.

Only the owner's session SHALL link a variant, and linking SHALL clear its
suggestion. The owner SHALL be able to create a 出版社, by native name and
English name, and link a variant to it in one write; a native name that a
出版社 already has SHALL link to that 出版社 and create none. A linked variant
SHALL NOT be relinked or unlinked by the owner's session. The worker's role
SHALL be able to record an unlinked variant and its suggestion, and SHALL NOT be
able to create a 出版社 or link a variant.

#### Scenario: A linked variant matches its 出版社

- **WHEN** 出版社 「角川書店」 has the linked variant 「ＫＡＤＯＫＡＷＡ」, and
  a printed 出版者 reads 「KADOKAWA」
- **THEN** the view's names match exactly one 出版社, 「角川書店」

#### Scenario: An unlinked variant matches nothing

- **WHEN** 「ＫＡＤＯＫＡＷＡ」 is an unlinked variant suggesting 「角川書店」,
  and a printed 出版者 reads 「ＫＡＤＯＫＡＷＡ」
- **THEN** the view's names match no 出版社

#### Scenario: Two names of one 出版社

- **WHEN** a printed 出版者 reads 「ＫＡＤＯＫＡＷＡ / 角川書店」, and both are
  names of 出版社 「角川書店」
- **THEN** it matches one 出版社

#### Scenario: A variant is recorded once

- **WHEN** the worker records the unlinked variant 「ＫＡＤＯＫＡＷＡ」 twice,
  once as 「KADOKAWA」
- **THEN** one variant exists

#### Scenario: Linking clears the suggestion

- **WHEN** the owner links an unlinked variant that suggests 出版社 105 to 105
- **THEN** the variant is linked to 105 and suggests nothing

#### Scenario: A 出版社 created and linked in one write

- **WHEN** the owner creates the 出版社 「新星社」 (English name "Shinseisha")
  for the unlinked variant 「新星社」
- **THEN** one 出版社 「新星社」 exists and the variant is linked to it

#### Scenario: Creating a 出版社 that exists links to it

- **WHEN** the owner creates, for an unlinked variant, a 出版社 whose native
  name 出版社 105 has
- **THEN** no 出版社 is created, and the variant is linked to 105

#### Scenario: A linked variant stays linked

- **WHEN** the owner links a variant already linked to 105 to another 出版社
- **THEN** the write is refused, and the variant is still linked to 105

#### Scenario: The worker cannot link or create

- **WHEN** the worker's role links a variant, or inserts a 出版社
- **THEN** the write is refused
