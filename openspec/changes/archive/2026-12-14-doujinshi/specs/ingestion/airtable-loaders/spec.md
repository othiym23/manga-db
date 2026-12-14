# ingestion/airtable-loaders delta

## ADDED Requirements

### Requirement: A doujinshi's Event text is parsed into an event iteration

The 同人誌 loader SHALL read a record's Event text after NFKC normalization and
trimming, and SHALL accept:

- `C`, `Comiket`, `コミケ` or `コミックマーケット`, then a number, as that 回次
  of コミックマーケット;
- `COMITIA`, `コミティア` or `ティア`, then a number, as
  that 回次 of コミティア.

Latin letters match in any case, white space before the number is allowed, and
the number is 1 to 999. An iteration the database lacks SHALL be created. An
empty Event SHALL give no event link and no report item. Any other text SHALL
give no event link, and the report SHALL list the record with the text. The run
SHALL then exit non-zero unless given `--allow-skips`, while the 同人誌 and its
copy still load.

#### Scenario: A Comiket shorthand links the iteration

- **WHEN** a 同人誌 record's Event is `C107`
- **THEN** its 同人誌 is linked to コミックマーケット 回次 107, and that
  iteration exists

#### Scenario: Full-width text is read as half-width

- **WHEN** a 同人誌 record's Event is `Ｃ１０７`
- **THEN** its 同人誌 is linked to コミックマーケット 回次 107

#### Scenario: A COMITIA number links the iteration

- **WHEN** a 同人誌 record's Event is `コミティア150`
- **THEN** its 同人誌 is linked to コミティア 回次 150

#### Scenario: Unparseable text is reported and fails the run

- **WHEN** a 同人誌 record's Event is `C107 2日目`
- **THEN** its 同人誌 and copy load with no event link, the report lists the
  record with the text `C107 2日目`, and the run exits non-zero

#### Scenario: An empty Event means no event

- **WHEN** a 同人誌 record's Event is empty
- **THEN** its 同人誌 has no event link, and nothing is reported for it

### Requirement: Content ratings load as 成人指定

The 同人誌 loader SHALL load Content rating `All ages` as 指定なし, `R-15` as
指定なし（R-15） and `R-18` as 成人向け（性）. An empty Content rating SHALL
load as 成人向け（性）, the 同人誌 SHALL be marked as having an unchecked
designation, and the report SHALL list the record without failing the run. A
record with any other value SHALL be skipped, with the value in the report. The
loader SHALL write a 同人誌's 成人指定 and its unchecked mark only when it
creates the 同人誌. On a later run, an Airtable rating that maps to a value
other than the stored one SHALL be listed in the report and SHALL NOT change the
同人誌, and a mark the owner cleared SHALL NOT be restored.

#### Scenario: R-18 loads as 成人向け（性）

- **WHEN** a 同人誌 record's Content rating is `R-18`
- **THEN** its 同人誌's 成人指定 is 成人向け（性）, whose informal name is
  `R-18`, and it is not marked unchecked

#### Scenario: R-15 loads as the local value

- **WHEN** a 同人誌 record's Content rating is `R-15`
- **THEN** its 同人誌's 成人指定 is 指定なし（R-15）

#### Scenario: An empty rating hides the cover and is marked

- **WHEN** a 同人誌 record has no Content rating
- **THEN** its 同人誌's 成人指定 is 成人向け（性）, it is marked unchecked, the
  report lists the record, and the run's exit status is unaffected

#### Scenario: A rating added in Airtable later is reported, not applied

- **WHEN** a 同人誌 loaded with no Content rating gets `All ages` in Airtable,
  and the loader runs again
- **THEN** its 成人指定 is still 成人向け（性）, it is still marked unchecked,
  and the report lists the difference

#### Scenario: A cleared mark stays cleared

- **WHEN** the owner sets the 成人指定 of a 同人誌 loaded with no Content
  rating, and the loader runs again with the record unchanged
- **THEN** the 同人誌 keeps the owner's 成人指定 and is not marked unchecked

#### Scenario: An unknown rating is skipped

- **WHEN** a 同人誌 record's Content rating is `R-12`
- **THEN** no 同人誌 is loaded for it, and the report lists it as skipped with
  the value

### Requirement: A doujinshi without a loaded circle links the unknown stand-in

A 同人誌 record that links no サークル SHALL load linked to the **unknown**
stand-in circle, and the report SHALL list it without failing the run. A record
none of whose サークル links loaded SHALL also load linked to **unknown**, with
each link reported as unresolved.

#### Scenario: A record with no circle loads as unknown

- **WHEN** a 同人誌 record titled 「夏の本」 has no サークル link and no Event
- **THEN** its 同人誌 links only the unknown stand-in, its access point is the
  stand-in's access point, a full stop, a space and 「夏の本」, and the report
  lists it

#### Scenario: A record whose only circle was skipped loads as unknown

- **WHEN** a 同人誌 record's only サークル link is to a record skipped for
  having no ヨミ
- **THEN** its 同人誌 links only the unknown stand-in, and the report lists the
  link as unresolved

### Requirement: Different doujinshi with the same base get qualified keys

Two or more 同人誌 records with the same title, first circle and event SHALL
load as separate 同人誌, each with its own 個別資料. Taken in Airtable record-id
order, the first SHALL get the base access point and each later one the lowest
free numeric qualifier (a space and `(2)`, `(3)`, …), skipping any access point
already in the database. A 同人誌 the loader created earlier SHALL keep its
access point on re-runs while its base is unchanged, even when a new record
sorts before it. Each record given a qualifier SHALL be listed in the report,
without failing the run.

#### Scenario: Same title, circle and event are two books

- **WHEN** two 同人誌 records are both titled 「夏の本」, link only
  「ぱんだ亭」 and have Event `C107`
- **THEN** two 同人誌 exist, with access points
  `ぱんだ亭. 夏の本 (コミックマーケット 107)` (the lower record id) and
  `ぱんだ亭. 夏の本 (コミックマーケット 107) (2)`, each with one 個別資料, and
  the report lists the second

#### Scenario: Qualifiers survive a re-run

- **WHEN** the loader runs again after a third record with the same base and a
  lower record id than both is added
- **THEN** the first two 同人誌 keep their access points, and the new one gets
  `(3)`

### Requirement: A doujinshi's links follow its record

On a re-run, the 同人誌 loader SHALL remove a circle or event link it wrote
earlier that no loaded record still gives, provided the link has not changed in
Postgres since the loader wrote it. A changed link SHALL be kept and listed in
the report. A link the owner added in Postgres SHALL NOT be removed. The access
point SHALL then follow the links under the existing rules for edits made in
Postgres.

#### Scenario: A circle added in Airtable replaces unknown

- **WHEN** a 同人誌 record loaded with no サークル gains a link to a loaded
  サークル 「ぱんだ亭」 in Airtable, and nothing was edited in Postgres
- **THEN** the re-run removes the unknown link, links 「ぱんだ亭」, and rebuilds
  the access point from 「ぱんだ亭」

#### Scenario: A cleared Event removes the event link

- **WHEN** a 同人誌 record's Event `C107` is cleared in Airtable after the first
  load
- **THEN** the re-run removes the event link and rebuilds the access point
  without the event

#### Scenario: The owner's circle swap survives a re-run

- **WHEN** the owner replaced a 同人誌's unknown link with a real サークル in
  Postgres and updated its access point, and the Airtable record is unchanged
- **THEN** a re-run keeps the real circle link and the owner's access point, and
  does not link unknown again

### Requirement: The four records moved to 同人誌 are removed

A removal command SHALL delete the old rows of the four 紙単行本 records the
owner moved to 同人誌 (彼女のくちづけ 感染するリビドー ①–③ and
あのこがわたしを女にする). It SHALL find them as the 紙単行本 sources in the
loader's ledger whose copies belong to a 著作 with one of those two titles.
Without `--apply` it SHALL change nothing, and SHALL write a report of every row
it would delete. With `--apply`, in one transaction, it SHALL delete their
個別資料, then each 体現形 and 巻 left with nothing under it, then each 表現形
and 著作 left with nothing under it, together with the rows that hang off them
and their entries in the ledger. It SHALL keep a 著作 and its 表現形 whose 作品
record is still in Airtable, and report why. It SHALL change nothing, and exit
non-zero, when it finds other than four such records, when any of them is still
in Airtable's 紙単行本, or when any other row refers to a row it would delete.

#### Scenario: The dry run changes nothing

- **WHEN** the removal runs without `--apply` and finds the four records
- **THEN** no row changes, and the report lists the copies, 体現形, 巻, 表現形
  and 著作 it would delete

#### Scenario: Applying it removes the old rows and their ledger entries

- **WHEN** the removal runs with `--apply`, the four records are gone from
  Airtable, their 作品 records are gone too, and nothing else refers to their
  rows
- **THEN** their 個別資料, 体現形, 巻, 表現形 and 著作 are gone, the ledger has
  no entry for the four 紙単行本 records, and a later load does not report them
  as gone from Airtable

#### Scenario: A 著作 whose 作品 remains is kept

- **WHEN** the removal runs with `--apply`, and the 作品 record of
  あのこがわたしを女にする is still in Airtable
- **THEN** that 著作 and its 表現形 remain, and the report says why

#### Scenario: A record still in Airtable stops the removal

- **WHEN** one of the four 紙単行本 records is still in Airtable
- **THEN** the removal changes nothing and exits non-zero

#### Scenario: An unexpected reference stops the removal

- **WHEN** one of the copies has a purchase record
- **THEN** the removal with `--apply` changes nothing, exits non-zero, and names
  the table that refers to the row

### Requirement: Series links load as fanwork links

Cut line A2 (proposal item 6): taken only after cut line A1; otherwise this
requirement is removed before archive. Each link in a 同人誌 record's `Series`
field SHALL load as a fanwork link from its 同人誌 to the 著作 its 作品 loaded
as. A link to a 作品 that did not load SHALL be reported as unresolved. Links
follow the record as circle links do.

#### Scenario: A Series link becomes a fanwork link

- **WHEN** a 同人誌 record links one 作品 in `Series`, and that 作品 loaded as
  a 著作
- **THEN** its 同人誌 is linked to that 著作 as a fanwork

#### Scenario: Two Series links load two fanwork links

- **WHEN** a 同人誌 record links two loaded 作品 in `Series`
- **THEN** its 同人誌 is linked to both 著作, and nothing is reported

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
  in Airtable's link order; its Event as the event link; and its Content rating
  as the 成人指定. Its 作家 and Cover fields are not loaded.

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

### Requirement: Pen names and circles load as links

- Each link in a 著者 record's 別名 field SHALL load as
  one 個人と個人との関連 with
  関連指示子 別名, whichever side the link was made from.
- Every サークル record SHALL load as a サークル, with its ヨミ as the reading,
  whether or not any 著者 or 同人誌 links to it.
- Each 著者 → サークル link SHALL load as a membership.
- Each 同人誌 → サークル link SHALL load as a circle link of the 同人誌.
- A サークル that has no Name, no ヨミ, or a ヨミ that breaks the name rules,
  SHALL be skipped with the reason in the report, and its memberships are not
  loaded.
- A 別名 or サークル link, from a 著者 or a 同人誌, to a record that did not
  load SHALL be reported, not loaded.
- Re-runs follow the existing rules for edits made in Postgres.

#### Scenario: A one-sided 別名 link loads once

- **WHEN** 著者 A links B in 別名 and B does not link A
- **THEN** one 個人と個人との関連 links their 個人, and a second run adds
  nothing

#### Scenario: A circle without members loads

- **WHEN** a サークル record is linked by no 著者
- **THEN** one サークル with no members is loaded, and nothing is reported

#### Scenario: A member circle without a reading is skipped

- **WHEN** a loaded 著者 links a サークル record that has no ヨミ
- **THEN** the サークル is skipped, the report names it, and no membership is
  loaded

#### Scenario: A doujinshi's link to a skipped circle is reported

- **WHEN** a 同人誌 record links two サークル records, and one of them was
  skipped for having no ヨミ
- **THEN** the 同人誌 links only the loaded circle, and the report lists the
  other link as unresolved
