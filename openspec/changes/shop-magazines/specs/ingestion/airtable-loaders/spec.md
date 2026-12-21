# Spec Delta: ingestion/airtable-loaders

## ADDED Requirements

### Requirement: Magazines and their issues load from 雑誌 and 号

The loaders SHALL load each Airtable 雑誌 record as one magazine, except the
GaletteWorks titles (below):

- a 著作 titled with its 雑誌名;
- its Japanese 表現形, or its English one when its publisher's country has
  English editions;
- a `magazine_details` row with its schedule and Notes;
- its demographic as a classification term on the 著作, where a term maps: the
  対象利用者 terms 少年, 青年, 少女 and 女性, or the 著作の形式 terms 百合 and
  BL.

They SHALL load each 号 record that links exactly one loaded 雑誌 as one issue:

- a 巻 of `edition_type` `雑誌` on the magazine's 表現形. Its 巻次 is the
  issue's 順序表示 (NCR2018 #2.4.0.1), not Airtable's `volume number`, which is
  used only to identify the issue: a year and month give the 年月次 in the form
  `2026年4月号`; a number alone gives the 巻次 in the form `613号`. A
  `volume number` that gives neither keeps its text as typed, trimmed, as the
  巻次 when the 号 carries no 491 code, and the report SHALL list it without
  failing the run (owner, 2026-12-21). A 号 that carries a 491 code SHALL be
  skipped when its `volume number` gives neither, because the code is checked
  against the issue's month and year, and the report SHALL list it. Its title is
  the 号's title;
- one 冊子 体現形 of the magazine's 出版社, with the 号's publication and sale
  dates. Its 書籍JANコード is the 号's 491 code when that code passes the code
  checks; an ISBN in the 号's `ISBN / ASIN` becomes the 体現形's ISBN, and an
  ASIN its Amazon URL;
- one 個別資料 in the 号's status.

The 雑誌 records ガレット, ガレットmeets and プチガレット, and every 号 that
links them, SHALL NOT be loaded: they are 同人誌 (owner, 2026-12-19), moved by
issue #305. The report SHALL list each of them as waiting for that move, and
they SHALL NOT fail the run.

A 号 with no 雑誌 link, or with no status, SHALL be skipped and reported. A 号
whose format is `digital` SHALL NOT be loaded, and SHALL be reported without
failing the run. A 号 whose format is `both` SHALL load its 冊子 体現形, and the
report SHALL count its digital half as not loaded. A 458 JAN or other code that
is neither a 491 code nor an ISBN nor an ASIN SHALL NOT be stored, and SHALL be
reported with its issue. The 号's `purchases` and `stories` links SHALL NOT be
loaded, and the report SHALL count them. A magazine's 雑誌コード SHALL be
recorded when the 491 codes of its 本誌 issues (an odd 雑誌コード) that pass the
check digit all carry the same 雑誌コード. When they disagree, no 雑誌コード
SHALL be recorded, and the report SHALL list the codes. Every row SHALL be
recorded in the ledger, and a re-run SHALL keep edits made in Postgres, as for
the other tables.

#### Scenario: A monthly issue loads

- **WHEN** a 号 links コミック百合姫, with volume number `2026-04`, the code
  `4912137390465`, sale date 2026-02-18 and status `purchased`
- **THEN** コミック百合姫's Japanese 表現形 has a 巻 of `edition_type` `雑誌`
  with the 巻次 `2026年4月号`, whose 冊子 体現形 has the 書籍JANコード
  `4912137390465`, and one `purchased` 個別資料

#### Scenario: The magazine and its code

- **WHEN** the 雑誌 コミック百合姫, with schedule `monthly` and demographic
  `yuri`, loads with issues whose valid codes all carry `13739`
- **THEN** one 著作 コミック百合姫 has a `magazine_details` row with schedule
  `monthly` and the 著作の形式 term 百合, and its 雑誌コード is `13739`

#### Scenario: A freestyled volume number only identifies the issue

- **WHEN** a 号 of まんがタイムきららキャラット has the volume number `2025.6`
- **THEN** the loader reads it as 2025年6月 to identify the issue, and the
  巻's 巻次 is `2025年6月号`, not `2025.6`

#### Scenario: An issue numbered by 通巻

- **WHEN** a 号 of Kiss has the volume number `613`
- **THEN** its 巻's 巻次 is `613号`

#### Scenario: A 号 without a code keeps its number as typed

- **WHEN** a 号 of リスアニ！ has the volume number `50.5`, an ISBN, no 491 code
  and a sale date in March 2023, or a 号 of YOUNG MAGAZINE USA has the volume
  number `2025.08.08` and no code
- **THEN** its 巻's 巻次 is `50.5` (or `2025.08.08`), and the report lists the
  typed number as kept as typed without failing the run

#### Scenario: A 号 with a code must still read

- **WHEN** a 号 has the volume number `50.5` and a 491 code
- **THEN** nothing is written for it, and the report lists it as skipped

#### Scenario: An issue with an ISBN

- **WHEN** a 号 of a loaded magazine has `978-4-909068-06-4` in `ISBN / ASIN`
- **THEN** its 体現形's ISBN is `9784909068064`, and it has no 書籍JANコード

#### Scenario: A 458 JAN is reported

- **WHEN** a 号 of a loaded magazine has `4580595040187` in `ISBN / ASIN`
- **THEN** the issue loads with no code, and the report lists the issue and the
  code

#### Scenario: GaletteWorks' titles wait for the 同人誌 move

- **WHEN** the 雑誌 ガレット and its 号 are in Airtable
- **THEN** nothing is written for them, the report lists each as waiting for
  #305, and the run does not fail on them

#### Scenario: A digital issue is not loaded

- **WHEN** a 号 has format `digital`
- **THEN** nothing is written for it, and the report lists it as not loaded

#### Scenario: Re-run

- **WHEN** the magazines are loaded again with no Airtable change
- **THEN** nothing is written, and the report lists no edit

### Requirement: Issue codes are checked before they load

A 491 code in a 号 SHALL be stored on its issue only when all of these hold:

- it has a valid check digit;
- when its magazine's 雑誌コード and the issue's 月号 and year are known (read
  from its `volume number`), it equals the code expected for that issue, in the
  layout of `docs/domain/identifiers.md`, or the code expected for a 増刊 of it
  (the 雑誌コード plus one);
- when another 号 of the run has the same code, the code expected for this issue
  is known and equals it.

A code that fails any check SHALL be left off the issue, whose other fields
still load. The report SHALL list the issue, the code, the check it failed, and
the code expected for that issue when its 雑誌コード and 月号 are known. Such a
code SHALL fail the run unless it is run with `--allow-skips`, as a skip does. A
dated issue whose sale date is more than six months before, or more than a month
after, its 月号's month SHALL be reported without failing the run.

#### Scenario: Bad check digit

- **WHEN** the 号 コミック百合姫 2025-12 has the code `4919137391253`
- **THEN** its issue loads with no 書籍JANコード, and the report lists the code
  as a bad check digit, with the expected code `4910137391253`

#### Scenario: One code on two issues

- **WHEN** the 号 コミック百合姫 2026-09 and 2026-11 both have `4912137390960`
- **THEN** 2026-09 keeps the code; 2026-11 loads with no 書籍JANコード, and the
  report lists the code as another issue's, with 2026-11's expected code
  `4912137391165`

#### Scenario: Shared code with no pattern to decide

- **WHEN** the 号 Kiss 613号 and 626号 both have `4910029930447`, and their
  `volume number` gives no 月号
- **THEN** both load with no 書籍JANコード, and the report lists the code once
  for each

#### Scenario: A sale date a year early

- **WHEN** the 号 まんがタイムきららキャラット 2025.12 has a sale date in
  October 2024
- **THEN** the issue loads, and the report lists the date without failing the
  run

#### Scenario: Failing codes fail the run

- **WHEN** a run withholds a code and is not given `--allow-skips`
- **THEN** it exits non-zero, and the report lists the code
