# Spec Delta: ingestion/airtable-loaders

## MODIFIED Requirements

### Requirement: Each source record has one defined target

The loaders SHALL load each Airtable record as follows, and SHALL record the
Airtable record ID of every row they create:

- a 出版社 record as one 出版社, and its parent-company links as publisher
  relationships;
- a レーベル record as one シリーズ of its 出版社, and its レーベルロゴ as that
  シリーズ's 結合商標;
- a 作品 record as one 著作 with its original Japanese 表現形, plus an English
  表現形 when the 作品 is licensed or has English volumes, with each language's
  既刊 count as an edition run. Its アンソロジー checkbox marks the 著作 as an
  anthology, and its 関連作品 and 関連の種類 fields become a relationship
  between 著作;
- a 著者 record as one 個人;
- a 紙単行本 record as one 個別資料 of a 体現形 of a 巻. The 巻 belongs to the
  Japanese 表現形, or to the English one when the record's レーベル belongs to a
  出版社 outside Japan. The record's 著者 links become credits on the 著作, or
  on the record's 体現形 when the 著作 is an anthology.
- a 書籍 record as one 個別資料 of a 冊子 体現形 of the 巻 numbered by its 巻数,
  on its 作品's Japanese 表現形, with its インプリント as the 体現形's シリーズ.
  Its 作家 links become 著者 credits on the 著作, or on the record's 体現形
  when the 著作 is an anthology. Its 挿絵画家 links become
  挿絵者 credits on the record's 体現形. When the 作品 also
  has 紙単行本 (the 書籍 is a novelization of a manga), the 書籍 instead becomes
  a separate 著作 titled from the 書籍, without its volume number.
- a 同人誌 record as one 同人誌 with one `shelved`, unread 個別資料. Its
  同人誌名, Publication date, Purchase link and Notes load as the title,
  publication date, purchase URL and notes; its サークル links as circle links
  in Airtable's link order; its Event as the event link; its Content rating as
  the 成人指定; its 作家 links as its credits, in Airtable's link order; and its
  Cover attachments as the 同人誌's covers.

#### Scenario: A Japanese volume loads into all five levels

- **WHEN** a 紙単行本 record links one 作品, one 著者 and a レーベル of a
  Japanese
  出版社, with 巻次 3 and status `shelved`
- **THEN** one 巻 with 巻次 `3` exists on the 作品's Japanese 表現形, with one
  冊子 体現形 of that 出版社 and one `shelved` 個別資料

#### Scenario: An English volume loads under the English 表現形

- **WHEN** a 紙単行本 record's レーベル belongs to a 出版社 whose country is USA
- **THEN** its 巻 belongs to the 作品's English 表現形, not the Japanese one

#### Scenario: A `duplicate` with a twin is a second copy

- **WHEN** a `duplicate` 紙単行本 record has the same 作品, 巻次 and レーベル as
  a `shelved` one
- **THEN** both are 個別資料 of one 体現形, the `duplicate` one numbered 2, and
  the report lists the pairing

#### Scenario: A `duplicate` without a twin is a superseded edition

- **WHEN** a `duplicate` 紙単行本 record has no other record with the same
  作品, 巻次 and レーベル
- **THEN** it loads as its own 体現形 with one `superseded` 個別資料, and the
  report lists it

#### Scenario: A light novel's creators load with their roles

- **WHEN** a 書籍 record links one 作家 and one 挿絵画家
- **THEN** the 作家 is credited as 著者 on the 著作, the 挿絵画家 as 挿絵者 on
  the record's 体現形, and neither credit is `unknown`

#### Scenario: A novelization is its own 著作

- **WHEN** a 作品 links two 紙単行本 and two 書籍 titled 「小説 X １」 and
  「小説 X ２」
- **THEN** the 書籍 are 巻 1 and 2 of a separate 著作 titled 「小説 X」, and the
  manga 著作 has no 書籍 volumes

#### Scenario: Two records for the same 体現形 are two copies

- **WHEN** two 紙単行本 records have the same ISBN
- **THEN** one 体現形 exists with two 個別資料, numbered 1 and 2

#### Scenario: A volume with no レーベル is skipped and reported

- **WHEN** a 紙単行本 record has no レーベル link
- **THEN** no 体現形 is created for it, and the report lists it as skipped

#### Scenario: Illustrators who change between volumes stay on their volumes

- **WHEN** 書籍 records for 巻 1 and 巻 2 of one 作品 link different
  挿絵画家
- **THEN** each illustrator is credited on their own volume's 体現形 only, and
  neither appears among the other volume's derived credits

#### Scenario: An anthology volume's creators load on its 体現形

- **WHEN** a 作品 has アンソロジー ticked, and its 紙単行本 for 巻 1 links
  著者 A and B while its 紙単行本 for 巻 2 links 著者 B and C
- **THEN** A and B are `unknown` credits on 巻 1's 体現形, B and C on 巻 2's,
  the anthology 著作 has no credit, and A is not among 巻 2's derived credits

#### Scenario: An anthology 書籍's writers load as 著者 on its 体現形

- **WHEN** a 作品 has アンソロジー ticked, and its 書籍 links 作家 A
- **THEN** A is a 著者 credit on that 書籍's 体現形, not `unknown`, and the
  anthology 著作 has no credit

#### Scenario: A series volume's creators still load on the 著作

- **WHEN** a 作品 without アンソロジー has a 紙単行本 linking 著者 A
- **THEN** A is an `unknown` credit on the 著作, and a 巻 of that 著作 with no
  Airtable record lists A among its derived credits

#### Scenario: The anthology flag loads from the 作品

- **WHEN** a 作品 has アンソロジー ticked
- **THEN** its 著作 is marked as an anthology, and unticking it in Airtable
  unmarks a 著作 not edited in Postgres on the next run

#### Scenario: A doujinshi record loads as one owned copy

- **WHEN** a 同人誌 record titled 「夏の本」 links one サークル 「ぱんだ亭」,
  with Event `C107` and Content rating `All ages`
- **THEN** one 同人誌 exists with access point
  `ぱんだ亭. 夏の本 (コミックマーケット 107)` and 成人指定 指定なし, with one
  `shelved` 個別資料

## ADDED Requirements

### Requirement: Doujinshi covers load into Storage

When images are loaded, the 同人誌 step SHALL download each attachment in a
同人誌 record's Cover field within the same run that reads the record, store it
in the 同人誌 cover bucket with its MIME type, and link it to the record's
同人誌 as a cover. The first of the record's attachments that is stored SHALL be
the main cover when the 同人誌 has no other main cover; otherwise no loaded
cover SHALL be main. A re-run SHALL NOT store an image again or add a second row
for it, and SHALL NOT change which cover is main. An attachment that is not PNG,
JPEG or WebP SHALL be skipped and reported, and the 同人誌 SHALL still load.
With images off, the step SHALL load no cover and SHALL otherwise behave the
same.

#### Scenario: A doujinshi cover is stored and linked

- **WHEN** a 同人誌 record has one PNG Cover
- **THEN** one object exists in the 同人誌 cover bucket, and one `同人誌_書影`
  row links it to the record's 同人誌 as main, with MIME type `image/png`

#### Scenario: A re-run does not duplicate doujinshi covers

- **WHEN** the 同人誌 step runs twice with images and no source change
- **THEN** the number of objects in the 同人誌 cover bucket and of `同人誌_書影`
  rows is the same after both runs

#### Scenario: A main cover set in the app is kept

- **WHEN** a loaded 同人誌 has a main cover the owner added in the app, and its
  record then gains a Cover in Airtable
- **THEN** the re-run links the loaded cover as not main, and the owner's cover
  is still main

#### Scenario: An attachment of another type is reported

- **WHEN** a 同人誌 record's Cover is a PDF
- **THEN** no object or cover row is written for it, the report names the
  record, and the 同人誌 is loaded

#### Scenario: No images, no covers

- **WHEN** the 同人誌 step runs with images off on a record with a Cover
- **THEN** the 同人誌 loads, and no cover row or object is written

### Requirement: A doujinshi's 作家 load as its credits

The 同人誌 step SHALL credit a 同人誌 with the 個人 that each of its record's
作家 links loaded as (the 著者 step's 個人 for that 著者 record), in Airtable's
link order, each 個人 at most once. A 作家 link to a 著者 record that did not
load SHALL be reported as unresolved, and the rest SHALL still load; the step
SHALL NOT create or match a 個人 by name. A credited 作家 who is a member of
none of the サークル the record links SHALL be credited and reported, naming the
record and the 著者. When the 同人誌's only circle is the stand-in (no circle
link loaded), there is no circle to be a member of: the membership check SHALL
be skipped, and its 作家 SHALL be credited without a membership report (design
D5, amended at Gate 3). On a re-run, a credit the step wrote earlier that no
loaded record still gives SHALL be removed, provided it has not changed in
Postgres since the step wrote it; a changed credit SHALL be kept and listed in
the report, and a credit the owner added in Postgres SHALL NOT be removed.

#### Scenario: Two artists in order

- **WHEN** a 同人誌 record links 作家 A then B, both loaded as 個人 and both
  members of its サークル
- **THEN** the 同人誌 credits A at position 1 and B at position 2, and the
  report has no line for either

#### Scenario: A guest artist is credited and reported

- **WHEN** a 同人誌 record links サークル 「ぱんだ亭」 and 作家 C, and C is a
  member of no circle the record links
- **THEN** the 同人誌 credits C, and the report names the record and C

#### Scenario: No membership check against the stand-in

- **WHEN** a 同人誌 record links no サークル, so its 同人誌 links only the
  unknown stand-in, and it links 作家 C
- **THEN** the 同人誌 credits C, and the report has no membership line for C

#### Scenario: A 作家 who did not load

- **WHEN** a 同人誌 record links a 著者 record that the 著者 step skipped
- **THEN** no credit is written for it, the report lists the link as unresolved,
  and the 同人誌's other credits load

#### Scenario: A removed 作家 is withdrawn

- **WHEN** a 同人誌 record loaded with 作家 A and B loses B in Airtable, and
  nothing was edited in Postgres
- **THEN** the re-run removes B's credit and keeps A's

#### Scenario: The owner's credit survives a re-run

- **WHEN** the owner credited 個人 D on a loaded 同人誌 in Postgres, and the
  Airtable record does not link D
- **THEN** a re-run keeps D's credit

### Requirement: A position taken in Postgres does not fail the step

When the 同人誌 step would link a circle, or credit a 個人, at a position that a
link the step will not move already holds (one the owner added in Postgres, or a
loaded link the owner changed there), it SHALL place the loaded link after the
last position in use instead, and SHALL report the 同人誌 by its record and
title. The 同人誌's access point SHALL name the circle at the lowest position.
The step SHALL NOT fail at commit for it, and a re-run with no change SHALL
write nothing and report nothing new for it. A circle link or credit whose
position the owner changed in Postgres SHALL keep that position on every re-run,
and SHALL be listed in the report as edited, as any edit made in Postgres is.
Only the 同人誌's access point, which the step derives from its first circle,
SHALL be taken as loaded when the owner's edit equals what the step now derives,
so that it is not listed again.

#### Scenario: The owner's swap, then a new Airtable circle

- **WHEN** the owner replaced a 同人誌's unknown link with サークル R at
  position 1 in Postgres, and the Airtable record later gains サークル P
- **THEN** the step commits, the 同人誌 links R at position 1 and P at position
  2, its access point names R, and the report names the 同人誌

#### Scenario: A second run is quiet

- **WHEN** the step runs again with no change after that
- **THEN** nothing is written, and the 同人誌 is not reported again

#### Scenario: The owner's credit holds a position

- **WHEN** the owner credited 個人 D at position 1 on a loaded 同人誌 in
  Postgres, and its Airtable record links 作家 A only
- **THEN** the step commits, D stays at position 1, A is credited at position 2,
  and the report names the 同人誌

#### Scenario: The owner's reorder holds

- **WHEN** the owner swapped the positions of two credits the step had written
  on a loaded 同人誌, and the Airtable record is unchanged
- **THEN** every later run keeps the owner's order, and the report lists both
  credits as edited
