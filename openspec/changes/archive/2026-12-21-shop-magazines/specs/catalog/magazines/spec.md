# Spec Delta: catalog/magazines

## Purpose

Magazines and their issues as the shop needs them: each magazine's 雑誌コード,
checked 491 codes on its issues, lookup by 491 code, reading a 491 code as a
雑誌コード, 月号 and year, and creating an issue not yet catalogued when the
owner acts on it. There is no list of missing issues (owner, 2026-12-18): ad-hoc
queries serve. Background on the codes is in `docs/domain/identifiers.md`.

## ADDED Requirements

### Requirement: A magazine records its 雑誌コード

A magazine (a 著作 with a `magazine_details` row) SHALL be able to record one
雑誌コード: exactly 5 digits, the 本誌's code as its issues print it. A
雑誌コード SHALL belong to at most one magazine. A magazine with no 雑誌コード
SHALL have no row for it, not an empty value.

#### Scenario: A magazine's code is recorded

- **WHEN** the 雑誌コード `13739` is recorded for the magazine コミック百合姫
- **THEN** it reads back as `13739` for that magazine

#### Scenario: Malformed code refused

- **WHEN** the 雑誌コード `1373` or `1373A` is recorded for a magazine
- **THEN** the write is rejected

#### Scenario: One code, one magazine

- **WHEN** `13739` is recorded for コミック百合姫 and then for another magazine
- **THEN** the second write is rejected

### Requirement: A 書籍JANコード has a valid check digit

A 体現形's 書籍JANコード SHALL start with 192 or 491, have 13 digits, and have a
valid EAN-13 check digit. A 491 code SHALL NOT be required to be unique, because
codes made before 2026 repeat every ten years.

#### Scenario: Bad check digit refused

- **WHEN** a 体現形 is stored with the 書籍JANコード `4919137391253`
- **THEN** the write is rejected

#### Scenario: Valid magazine code stored

- **WHEN** a 体現形 is stored with the 書籍JANコード `4912137390465`
- **THEN** it reads back as `4912137390465`

#### Scenario: A repeated pre-2026 code is allowed

- **WHEN** two 体現形, issues ten years apart, are stored with the same valid
  491 code
- **THEN** both writes succeed

### Requirement: Lookup by magazine code

Querying the collection by a 13-digit code that starts with 491 and has a valid
check digit SHALL return, each with its 巻, 表現形, 著作 and 個別資料 ids and
statuses, as an ISBN lookup does:

- every 体現形 whose 書籍JANコード is that code;
- when the code reads as an issue of a magazine whose 雑誌コード it carries (see
  "A 491 code reads as a 雑誌コード, a 月号 and a year"), the issue of that
  magazine whose 巻次 is that 月号's 年月次 in the form `2027年1月号`, even when
  it stores no code.

When the code reads as such an issue and none of those 体現形 is of the year
read, the result SHALL also name the magazine, the 月号 and the year, mark the
issue as not catalogued, and say whether it can be created (see "Acting on an
uncatalogued issue creates it"). Otherwise nothing more is returned. A 491 code
with a bad check digit SHALL be refused as invalid. A code starting 192 SHALL
still be refused as the price barcode.

#### Scenario: Catalogued issue found

- **WHEN** the collection is queried by `4912137390465`, the code
  of コミック百合姫 2026年4月号, which has a `purchased` copy
- **THEN** that 体現形 is returned with its copy's id and status `purchased`

#### Scenario: A catalogued issue with no stored code

- **WHEN** the collection is queried by `4912137391165`, no 体現形 has it, and
  コミック百合姫 (`13739`) has a 巻 `2026年11月号` whose 体現形 has no code
- **THEN** that 体現形 is returned, as catalogued

#### Scenario: An issue of a known magazine, not catalogued

- **WHEN** the collection is queried by `4912186330177`, no 体現形 has it, and
  まんがタイムきららキャラット has the 雑誌コード `18633` and issues numbered
  like `2026年4月号`
- **THEN** the result names まんがタイムきららキャラット 2027年1月号, not
  catalogued and able to be created, and returns no 体現形

#### Scenario: An issue of a magazine numbered by 通巻

- **WHEN** the collection is queried by `4912029930175`, no 体現形 has it, and
  Kiss has the 雑誌コード `02993` and issues numbered like `613号`
- **THEN** the result names Kiss 2027年1月号, not catalogued and not able to be
  created

#### Scenario: Unknown code

- **WHEN** the collection is queried by a valid 491 code whose 雑誌コード is no
  magazine's
- **THEN** the result is empty

#### Scenario: Bad check digit

- **WHEN** the collection is queried by `4919137391253`
- **THEN** the query is refused as an invalid code

#### Scenario: Two issues share a pre-2026 code

- **WHEN** two 体現形, ten years apart, have the 491 code queried
- **THEN** both are returned

#### Scenario: An older catalogued issue shares the code

- **WHEN** the collection is queried by `4910137390652`, and the only 体現形
  with it is コミック百合姫 2015年6月号
- **THEN** that 体現形 is returned, and the result also names コミック百合姫
  2025年6月号 as not catalogued

### Requirement: A 491 code reads as a 雑誌コード, a 月号 and a year

A 491 code with a valid check digit SHALL be readable as the fields of the
layout in `docs/domain/identifiers.md`:

- the 雑誌コード (5 digits). When its last digit is even, the code SHALL read as
  a 増刊 of the 本誌 whose 雑誌コード is one less;
- the 月号 (2 digits), only when the 雑誌コード's first digit is 0 or 1 (the
  月刊誌 range: the "monthly magazine" of this spec) and the digits are 01–12;
- the year. From 2026 the code is `491`, the year's tens digit, the 雑誌コード,
  the 月号, the year's ones digit and the check digit, so the year is 20
  followed by those two digits, and SHALL be 2026 or later. Before 2026 the
  digit after `491` is `0` and only the year's ones digit is present: the year
  SHALL be read as the latest year before 2026 with that digit, and SHALL be
  stated as such in the result. A code stored on a 体現形 SHALL instead be read
  in the decade nearest the issue's own publication or sale date.

A code that reads no 月号 or no year SHALL not read as an issue of a monthly
magazine. Nothing SHALL be stored from a reading except by "Acting on an
uncatalogued issue creates it".

#### Scenario: A 2026 issue

- **WHEN** `4912137390564` is read
- **THEN** the 雑誌コード is `13739`, the 月号 is 05 and the year is 2026

#### Scenario: A pre-2026 issue

- **WHEN** `4910137391253` is read
- **THEN** the 雑誌コード is `13739`, the 月号 is 12 and the year is 2025, read
  as the latest year before 2026 ending in 5

#### Scenario: The 月号's year, not the sale year

- **WHEN** `4912186330177`, the code of まんがタイムきららキャラット 2027年1月号
  (on sale in November 2026), is read
- **THEN** the 雑誌コード is `18633`, the 月号 is 01 and the year is 2027

#### Scenario: A 月号 out of range

- **WHEN** a valid 491 code has the 月号 `13`
- **THEN** it does not read as an issue of a monthly magazine

#### Scenario: A 増刊 code

- **WHEN** `4912137400560` is read
- **THEN** the 雑誌コード is `13740`, read as a 増刊 of the 本誌 `13739`, with
  the 月号 05 and the year 2026

### Requirement: Acting on an uncatalogued issue creates it

The owner SHALL be able to want an uncatalogued issue from its scanned or typed
491 code, and to buy one by a purchase line that gives its code (spec
catalog/purchases, "Lines that give a magazine code"). Putting it in the cart
SHALL write nothing: the 会計 board holds it as a line until the purchase is
recorded. Wanting or buying it SHALL create, in one transaction:

- the issue's 巻 (`edition_type` `雑誌`), its 巻次 the 月号's 年月次 in the form
  `2027年1月号`;
- a 冊子 体現形 of the 出版社 of the magazine's latest issue, with the code read
  from the issue as its 書籍JANコード;
- for a want, one `want` 個別資料; for a purchase line, the copy the line makes.

The code SHALL be refused unless its 雑誌コード is a magazine's 本誌 code, it
reads a 月号 and a year, and the magazine's issues are numbered by 年月次: at
least one of its issues has a 巻次 in the form `2027年1月号`, and none has a
巻次 that is a number alone (`613号`). Repeating the same want SHALL create
nothing more. Acting on an issue whose 巻 already exists SHALL reuse it, SHALL
store the code on its 体現形 if that has none, and a want SHALL give it a copy
only when it has none in a status a book add counts as already tracked and not
owned: `pending`, `research`, `queued`, `want`, `in cart`, `proxy request`,
`ordered` or `out of print`. A copy that is `duplicate`, `damaged` or
`digital-only` SHALL NOT stop a new want.

#### Scenario: Wanting an uncatalogued issue

- **WHEN** the owner scans `4912186330177` and wants it, and
  まんがタイムきららキャラット (`18633`) has no 2027年1月号
- **THEN** a 巻 of `edition_type` `雑誌` with the 巻次 `2027年1月号`, a 体現形
  with the 書籍JANコード `4912186330177` and one `want` 個別資料 exist

#### Scenario: Repeated operation

- **WHEN** the same want operation is replayed
- **THEN** there is still one 巻, one 体現形 and one copy for that issue

#### Scenario: Into the cart

- **WHEN** the owner puts the uncatalogued 2027年1月号 in the cart and then
  takes it out again
- **THEN** nothing has been written for it

#### Scenario: Unknown magazine refused

- **WHEN** the operation is given a valid 491 code whose 雑誌コード is no
  magazine's
- **THEN** it is refused, and nothing is written

#### Scenario: A 通巻 magazine's issue refused

- **WHEN** the operation is given `4912029930175`, and Kiss's issues are
  numbered like `613号`
- **THEN** it is refused, and nothing is written
