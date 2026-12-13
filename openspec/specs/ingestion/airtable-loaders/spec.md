# ingestion/airtable-loaders Specification

## Purpose

Loads the owner's Airtable catalog (出版社, レーベル, 作品, 著者, 紙単行本,
書籍, covers and label marks) into the NCR2018 schema, repeatably and without
overwriting edits made in Postgres, so the trip-time app has the collection to
work with. Background on the sources is in `docs/domain/identifiers.md`,
`docs/domain/bibliographic-data.md` and `docs/domain/source-access.md`.

## Requirements

### Requirement: Each source record has one defined target

The loaders SHALL load each Airtable record as follows, and SHALL record the
Airtable record ID of every row they create:

- a 出版社 record as one 出版社, and its parent-company links as publisher
  relationships;
- a レーベル record as one シリーズ of its 出版社, and its レーベルロゴ as that
  シリーズ's 結合商標;
- a 作品 record as one 著作 with its original Japanese 表現形, plus an English
  表現形 when the 作品 is licensed or has English volumes, with each language's
  既刊 count as an edition run;
- a 著者 record as one 個人;
- a 紙単行本 record as one 個別資料 of a 体現形 of a 巻. The 巻 belongs to the
  Japanese 表現形, or to the English one when the record's レーベル belongs to a
  出版社 outside Japan. The record's 著者 links become credits on the 著作.
- a 書籍 record as one 個別資料 of a 冊子 体現形 of the 巻 numbered by its 巻数,
  on its 作品's Japanese 表現形, with its インプリント as the 体現形's シリーズ.
  Its 作家 links become 著者 credits on the 著作, and its 挿絵画家 links
  become 挿絵者 credits on the Japanese 表現形. When the 作品 also
  has 紙単行本 (the 書籍 is a novelization of a manga), the 書籍 instead becomes
  a separate 著作 titled from the 書籍, without its volume number.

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
  the Japanese 表現形, and neither credit is `unknown`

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

### Requirement: Values Airtable lacks are filled by fixed rules

Where the schema requires a value the source does not hold, the loaders SHALL
fill it by these rules:

- 典拠形アクセス・ポイント of a 著作 is its title and its first creator's name,
  of a 表現形 that of its 著作 plus its language, and of a 個人 their name; a
  collision adds a numeric qualifier (`(2)`, `(3)`, …) in load order, and the
  same record keeps the same access point on every re-run;
- 体現形.版表示 is 通常版 unless the volume's title states one in parentheses,
  as （特装版） does;
- a 巻's edition type is 単行本 unless the 作品's or the volume's title carries
  an edition in parentheses （ワイド版）, or the volume's title names an English
  edition listed in an owner-maintained table (the VIZ _Maison Ikkoku_
  Collector's Edition → ワイド版); an English edition name not in the table is
  listed for review;
- 著作.連載状況 is 完結 when the 作品 is marked 完結, else 連載中;
- 紙単行本 著者 links carry no role, so each becomes a credit with the
  関連指示子 `unknown` at the 著作 level, once per 著作 and 個人;
- Airtable's `duplicate` means either a second copy or a superseded edition: a
  `duplicate` record with a twin (same 作品, 巻次 and レーベル) is a second copy
  of the twin's 体現形 and keeps `duplicate`; one without a twin loads as
  `superseded`;
- 書籍 edition type comes from an imprint table (bunko imprints → 文庫版, others
  → 単行本); a single-volume work's 巻次 is `1`;
- other 紙単行本 and 書籍 statuses map to the 個別資料 status of the same name;
  a 書籍
  has no read field and loads as unread. A 紙単行本's `read?` maps to read
  status (`EN scanlation` → read in scanlation, `EN licensed` → read licensed,
  `日本語` → read in Japanese, `unread` → unread).

#### Scenario: An edition in the volume title sets the edition type

- **WHEN** a 紙単行本 record of 作品 「めぞん一刻」 is
  titled 「めぞん一刻（ワイド版）①」
- **THEN** its 巻 has edition type ワイド版 and 巻次 `1`

#### Scenario: A special edition is a separate 体現形

- **WHEN** records 「宝石の国１３」 and 「宝石の国１３（特装版）」 have the
  same 作品,
  巻次 and レーベル and no ISBN
- **THEN** they load as two 体現形 of one 巻, with 版表示 通常版 and 特装版

#### Scenario: A listed English edition name sets the edition type

- **WHEN** a VIZ record titled "Maison Ikkoku Collector's Edition, Vol. 5" and
  an older VIZ record of the same 作品 with 巻次 5 both lack an ISBN
- **THEN** the Collector's Edition is a ワイド版 巻 and the older one a 単行本
  巻, so they are separate 体現形

#### Scenario: Colliding access points get qualifiers

- **WHEN** two 作品 records have the same title and the same first creator
- **THEN** their 著作 have distinct access points, the second ending in `(2)`

#### Scenario: Access points are stable across re-runs

- **WHEN** the loaders run twice with no source change
- **THEN** every 著作, 表現形 and 個人 has the same access point after the
  second run as after the first

#### Scenario: A volume without an edition statement is 通常版

- **WHEN** a 紙単行本 record states no edition
- **THEN** its 体現形.版表示 is `通常版`

#### Scenario: Role-less creators load as unknown credits

- **WHEN** two 紙単行本 records of one 作品 both link the same 著者
- **THEN** exactly one credit links that 個人 to the 著作, with 関連指示子
  `unknown`, and the report lists it for review

### Requirement: Edition-in-name 作品 load as edition runs

When a 作品's title ends with an edition in parentheses
(完全版, 新装版, ワイド版,
文庫版 and the like, possibly with a 出版社 name, as in （小学館完全版）), the
loaders SHALL remove it from the title and load the record's volumes as 巻 of
that edition type. If another 作品 has the remaining title, the volumes SHALL
join that 作品's 著作; otherwise the record SHALL become a 著作 with the
remaining title. Each such record SHALL be listed in the report.

#### Scenario: A 完全版 作品 without an original becomes its own 著作

- **WHEN** 作品 「花とみつばち（小学館完全版）」 exists and no 作品 is titled
  「花とみつばち」
- **THEN** one 著作 titled 「花とみつばち」 exists, its volumes are 巻 of
  edition type 完全版, and the report lists the record

#### Scenario: A 新装版 作品 joins its original

- **WHEN** 作品 「X（新装版）」 and 作品 「X」 both exist
- **THEN** no separate 著作 is created for 「X（新装版）」, and its volumes
  are 巻
  of edition type 新装版 under 「X」's Japanese 表現形

### Requirement: Re-runs keep edits made in Postgres

The loaders SHALL keep what they wrote in the database itself, not in local
files. A loader run SHALL insert rows for Airtable records not loaded before,
and SHALL update a previously loaded row from Airtable only when the row has not
changed in Postgres since the last load wrote it. A row changed in Postgres
SHALL be left as it is and listed in the report. A run with no source changes
SHALL change no rows.

#### Scenario: A re-run with no changes is a no-op

- **WHEN** a loader runs twice with no change in Airtable or Postgres
- **THEN** the second run inserts and updates nothing

#### Scenario: An Airtable fix reaches an untouched row

- **WHEN** a 作品's title is corrected in Airtable after the first load and the
  著作 was not edited in Postgres
- **THEN** the re-run updates the 著作's title

#### Scenario: An edit in the app survives a re-run

- **WHEN** a 個別資料's status was changed in Postgres after the first load, and
  the record's status also changed in Airtable
- **THEN** the re-run keeps the Postgres status and the report lists the row

#### Scenario: A new Airtable record is added on re-run

- **WHEN** a 紙単行本 record is created in Airtable after the first load
- **THEN** the re-run creates its 巻, 体現形 and 個別資料

#### Scenario: A row deleted in the app stays deleted

- **WHEN** a loaded 個別資料 is deleted in Postgres and its Airtable record is
  unchanged
- **THEN** a re-run does not recreate it, and the report lists it

#### Scenario: Load state lives with the database

- **WHEN** a loader runs once, then again from a fresh checkout with no local
  files from the first run
- **THEN** the second run inserts and updates nothing

#### Scenario: A record deleted from Airtable is reported, not deleted

- **WHEN** a 紙単行本 record is deleted in Airtable after it was loaded
- **THEN** its 個別資料 remains, and the report lists it as gone from Airtable

#### Scenario: The publisher and store loaders follow the same rule

- **WHEN** a 出版社 row was edited in Postgres after it was loaded
- **THEN** a re-run of the 出版社 loader leaves it as it is

### Requirement: ISBNs are recovered from URLs

The loaders SHALL take a 紙単行本 record's ISBN from its Amazon page URL when
the `/dp/` identifier is a valid ISBN-10, and from its publisher page URL when
that contains a valid ISBN-13, storing it in 13-digit form. When both yield
ISBNs and they differ, the loaders SHALL store neither and list the record for
review.

#### Scenario: An Amazon ISBN-10 becomes the ISBN-13

- **WHEN** a record's Amazon page is `https://www.amazon.co.jp/dp/4088820797`
- **THEN** its 体現形.isbn is `9784088820798`

#### Scenario: A non-ISBN ASIN yields nothing

- **WHEN** a record's Amazon page has a `/dp/B0…` identifier and its publisher
  page contains no ISBN
- **THEN** its 体現形 loads with no ISBN

#### Scenario: Conflicting URL ISBNs go to review

- **WHEN** the Amazon and publisher URLs yield two different valid ISBNs
- **THEN** the 体現形 loads with no ISBN and the report lists the record

### Requirement: NDL lookup fills missing ISBNs only on a sure match

For a 体現形 left without an ISBN, a lookup step SHALL query NDL Search by
title, 巻次 and 出版社, taking `want` and `queued` volumes first. It SHALL set
the ISBN only when exactly one NDL record matches all three and its ISBN is on
no other 体現形. Otherwise it SHALL leave the ISBN empty and add the volume,
with any candidates, to a review list. It SHALL never replace an ISBN that is
already set. An unreachable NDL SHALL leave the volume for the next run and not
fail the load.

#### Scenario: A single match sets the ISBN

- **WHEN** NDL returns exactly one record matching the volume's title, 巻次 and
  出版社
- **THEN** that record's ISBN is stored on the 体現形

#### Scenario: Several candidates go to review

- **WHEN** NDL returns two records matching title and 巻次
- **THEN** the ISBN stays empty and the review list holds the volume with both
  candidates

#### Scenario: An ISBN already in use is not reused

- **WHEN** the single matching NDL record's ISBN is already on another 体現形
- **THEN** the ISBN stays empty and the review list holds the volume

#### Scenario: Light novels are looked up too

- **WHEN** a `want` 書籍 has no ISBN (書籍 records carry no URLs)
- **THEN** the lookup queries NDL for it with its title, 巻数 and its
  インプリント's 出版社

#### Scenario: NDL down does not fail the load

- **WHEN** NDL Search does not answer
- **THEN** the volume keeps no ISBN, is retried on the next lookup run, and the
  run's exit status is unaffected

### Requirement: Covers and label marks load into Storage

The loaders SHALL download each 紙単行本 書影 attachment, each 書籍 cover and
each レーベルロゴ
within the same run that reads its record, store it in the cover or mark bucket
with its MIME type, and link it to the 体現形 (as main cover) or the シリーズ. A
re-run SHALL NOT store an image again when the same file is already stored.

#### Scenario: A cover is stored and linked

- **WHEN** a 紙単行本 record has one JPEG 書影
- **THEN** one object exists in the cover bucket, and one 書影 row links it to
  the 体現形 as main, with MIME type `image/jpeg`

#### Scenario: A re-run does not duplicate images

- **WHEN** the loaders run twice with no source change
- **THEN** the number of stored objects and 書影 rows is the same after both
  runs

### Requirement: Followed series are seeded as discovery sources

The loaders SHALL create one `publisher_series_page` discovery source per 作品
with a JP series page, on its Japanese 表現形, with that URL as locator, marked
as needing the Japanese exit when `docs/domain/source-access.md` records the
URL's host as refusing non-JP IPs. A re-run SHALL NOT duplicate a source.

#### Scenario: A series page becomes a source

- **WHEN** a 作品 has JP series page `https://www.example-publisher.jp/series/1`
- **THEN** one enabled `publisher_series_page` discovery source with that
  locator exists on its Japanese 表現形

#### Scenario: A geoblocked host is flagged

- **WHEN** a 作品's JP series page is on `s-manga.net`
- **THEN** its discovery source needs the Japanese exit

### Requirement: Every run reports, and any problem fails it

Two records that land on the same 体現形 SHALL load as copies of it when they
share an ISBN or have the same title, and the report SHALL list the pairing;
otherwise they are a merge. Each loader run SHALL write a report listing skipped
records, merges on a natural key, unresolved links, rows kept because they were
edited in Postgres, credits loaded as `unknown`, and ISBNs left for review. It
SHALL exit non-zero when any record was skipped or merged or any link was
unresolved, unless run with `--allow-skips`. Writes SHALL run SERIALIZABLE and
be retried on SQLSTATE `40001` (ADR-007). No credential SHALL appear in the
report or the output.

#### Scenario: Same 巻次, different titles is a merge

- **WHEN** records 「深夜食堂２４」 and 「深夜食堂２５」 both have 巻次 24, the
  same
  レーベル and no ISBN
- **THEN** the run exits non-zero and the report lists both as a merge

#### Scenario: A bundle with the same ISBN is a second copy

- **WHEN** two records have ISBN 9784046077240, one titled with "w/canvas tote
  bag"
- **THEN** one 体現形 has two 個別資料, and the run's exit status is unaffected

#### Scenario: An unresolved parent company fails the run

- **WHEN** a 出版社's parent-company link points to a record that was not loaded
- **THEN** the 出版社 loader exits non-zero and the report lists the link

#### Scenario: --allow-skips lets a run with skips pass

- **WHEN** a run skips a record and is given `--allow-skips`
- **THEN** it exits 0 and the report still lists the skip

#### Scenario: A serialization failure is retried

- **WHEN** a load transaction fails once with SQLSTATE `40001`
- **THEN** it is retried and the run completes

#### Scenario: Credentials stay out of the output

- **WHEN** a loader runs with the Airtable token and a database password set
- **THEN** neither value appears in its output or its report

### Requirement: Names load in NDL form

The 著者 loader SHALL load 名前, ヨミ and romaji as the 個人's 優先名称, its
reading and its ローマ字読み形. The reading is NFKC-normalized, its hiragana
converted to katakana, and its historical kana written as pronounced today, as
NDL's reading rules
require: ヰ, ヱ and ヲ become イ, エ and オ; ヂ and ヅ become
ジ and ズ; ヷ, ヸ, ヹ and ヺ become ヴァ, ヴィ, ヴェ and ヴォ. Each
historical-kana conversion SHALL be listed in the report for review. Comma form
is set as follows:

- where any of the three fields contains 「, 」, the three are loaded as typed;
- otherwise, where the romaji is written 「SURNAME Givenname」 (a first word of
  two or more capital letters, followed by a word that is not all capitals), the
  loader SHALL split all three fields at the surname: the reading where its
  romanization equals the surname, and the name where either part matches its
  half of the reading. The romaji is stored as 「Surname, Givenname」;
- otherwise the three are loaded as one unit, unchanged.

Every split the loader derives SHALL be listed in the report for review. A
record SHALL be skipped, with the reason in the report, when:

- its reading breaks the name rules in catalog/collection-model;
- its three names disagree on comma form;
- its romaji is in 「SURNAME Givenname」 form but no single split is found in
  its reading or its name;
- its 名前, ヨミ or romaji holds several names separated by ／ or /.

#### Scenario: An NDL-form reading loads

- **WHEN** a 著者 record has 名前 「山田, J太」, ヨミ 「ヤマダ, Jタ」 and
  romaji 「Yamada, J-ta」
- **THEN** a 個人 is loaded with those three values

#### Scenario: Historical kana are read as pronounced

- **WHEN** a 著者 record has ヨミ 「アラヰケイイチ」
- **THEN** the 個人's reading is 「アライケイイチ」 (or its comma form), and the
  report lists the conversion

#### Scenario: Comma form is derived from the romaji

- **WHEN** a 著者 record has 名前 「山本直樹」, ヨミ 「ヤマモトナオキ」 and
  romaji 「YAMAMOTO Naoki」
- **THEN** a 個人 is loaded with 「山本, 直樹」, 「ヤマモト, ナオキ」 and
  「Yamamoto, Naoki」, and the report lists the derived split

#### Scenario: A one-word romaji stays one unit

- **WHEN** a 著者 record has 名前 「くずしろ」, ヨミ 「クズシロ」 and romaji
  「Kuzushiro」
- **THEN** a 個人 is loaded with those three values unchanged

#### Scenario: An undecidable split is skipped

- **WHEN** a 著者 record has 名前 「イノウエ」, ヨミ 「イノウエ」 and romaji
  「INOUE Koharu」
- **THEN** the record is skipped, and the report says no split was found

#### Scenario: A combined pen-name record is skipped

- **WHEN** a 著者 record has 名前 「くずしろ」 and ヨミ
  「クズシロ／カツラギハジメ」
- **THEN** the record is skipped, and the report names it as holding several
  names

#### Scenario: Inconsistent comma form is skipped

- **WHEN** a 著者 record has 名前 「龍, 幸伸」 and ヨミ 「タツユキノブ」
- **THEN** the record is skipped, and the report gives the reason

### Requirement: Pen names and circles load as links

- Each link in a 著者 record's 別名 field SHALL load as
  one 個人と個人との関連 with
  関連指示子 別名, whichever side the link was made from.
- Every サークル record SHALL load as a サークル, with its ヨミ as the reading,
  whether or not any 著者 or 同人誌 links to it.
- Each 著者 → サークル link SHALL load as a membership.
- A サークル that has no Name, no ヨミ, or a ヨミ that breaks the name rules,
  SHALL be skipped with the reason in the report, and its memberships are not
  loaded.
- A 別名 or サークル link to a record that did not load SHALL be reported, not
  loaded.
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

### Requirement: NDL authority lookup links 典拠ID only on a sure match

`load:authority` SHALL look up NDL's 典拠ID for each 個人 that has none, as
follows:

- It takes the ISBNs of the 体現形 the 個人 is credited on, directly, through
  their 表現形 and 著作, or through a 著作 in their contents, and SHALL look up
  every one of them, so that a disagreement in any of the 個人's books is found.
- It reads only records catalogued by NDL itself.
- In each record it matches a creator whose name equals the 個人's 優先名称
  after NFKC normalization, ignoring spaces, the comma, and a trailing date
  qualifier on NDL's side (「, 1982-」).
- It SHALL set the 典拠ID only when every matching creator found carries the
  same authority identifier, and that identifier is on no other 個人.
- Every other outcome SHALL go to the review list with what was found.
- It SHALL NOT change a 個人's names or readings. Where NDL's name, reading or
  comma form differs from the 個人's, the difference SHALL be listed for review.
- It SHALL NOT replace an existing 典拠ID.
- When NDL cannot be reached, the run SHALL stop early with a message, and its
  exit status SHALL be unaffected.

#### Scenario: A disagreement in a later book prevents the match

- **WHEN** 個人 「山田, J太」 is credited on three 体現形, the NDL records of
  the two oldest name 「山田, J太」 with authority `00960195`, and the third
  names
  「山田, J太」 with authority `00000003`
- **THEN** all three ISBNs are looked up, no 典拠ID is set, and the review list
  shows both identifiers

#### Scenario: A sure match sets the 典拠ID

- **WHEN** 個人 「山田, J太」 is credited on a 体現形 whose ISBN's NDL record
  names creator 「山田, J太」 with authority `00960195`
- **THEN** that 個人's 典拠ID becomes `00960195`

#### Scenario: Conflicting identifiers go to review

- **WHEN** two of a 個人's books give different authority identifiers for the
  matching creator
- **THEN** no 典拠ID is set, and the review list shows both

#### Scenario: A reading difference is reported, not applied

- **WHEN** NDL gives reading 「ヤマダ, Jタ」 for a 個人 whose reading is
  「ヤマダ, ジェイタ」
- **THEN** the 典拠ID is set, the reading is unchanged, and the review list
  shows both readings

#### Scenario: Records from other providers are ignored

- **WHEN** the only record for an ISBN comes from a provider other than NDL's
  own catalogue
- **THEN** no 典拠ID is set from it

#### Scenario: NDL down does not fail the lookup

- **WHEN** NDL does not answer
- **THEN** `load:authority` exits 0 with a message, and no 典拠ID changes

#### Scenario: A date qualifier does not block a match

- **WHEN** NDL names the creator 「吉田, 桃子, 1982-」 with authority
  `00000001`, and the 個人's 優先名称 is 「吉田, 桃子」
- **THEN** the 典拠ID becomes `00000001`, and no name difference is listed

### Requirement: A レーベル loads under its spine text

A レーベル record SHALL load as a シリーズ named by its `spine text`, the name
as printed. Two records SHALL load as one シリーズ only when they link the same
出版社 and have the same spine text. A record with no spine text SHALL be
skipped with the reason in the report. `imprint name` SHALL NOT name or identify
a シリーズ.

#### Scenario: Labels sharing an imprint name load separately

- **WHEN** two レーベル records of one 出版社 share the imprint
  name 「Kadokawa」
  and have the spine texts 「KADOKAWA」 and 「角川書店」
- **THEN** two シリーズ are loaded, named 「KADOKAWA」 and 「角川書店」, and
  nothing is reported

#### Scenario: A label without spine text is skipped

- **WHEN** a レーベル record has an imprint name but no spine text
- **THEN** no シリーズ is loaded for it, and it is reported as skipped for
  having no spine text

### Requirement: Discovered volumes are adopted, not duplicated

When a 紙単行本 record's 巻 already exists and that 巻 has a 体現形 created by
discovery (one no source record loaded), the loaders SHALL use that 体現形 for
the record instead of inserting another, provided its 出版社 and 版表示 match
the record and, if the record has an ISBN, the ISBNs are equal. The record's
copy SHALL take over the discovered `pending` 個別資料, with the record's
status, instead of adding a second copy. An ISBN discovery set SHALL NOT be
cleared by a record that has none.

#### Scenario: A volume entered without an ISBN adopts the discovered one

- **WHEN** discovery created 巻 8 with a 体現形 carrying an ISBN and a `pending`
  copy, and a 紙単行本 record for 巻 8 with no ISBN and status `want` is loaded
- **THEN** 巻 8 has one 体現形, still carrying the ISBN, with one copy whose
  status is `want`

#### Scenario: A volume entered with the same ISBN adopts the discovered one

- **WHEN** discovery created a 体現形 with an ISBN and a `pending` copy, and a
  紙単行本 record with that ISBN and status `purchased` is loaded
- **THEN** that 体現形 has one copy, whose status is `purchased`

#### Scenario: A different edition is not adopted

- **WHEN** discovery created a 通常版 体現形 for 巻 8, and a 紙単行本 record for
  巻 8 with 版表示 特装版 is loaded
- **THEN** the record gets its own 体現形 and copy, and the discovered ones are
  unchanged
