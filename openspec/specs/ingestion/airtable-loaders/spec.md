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

### Requirement: Values Airtable lacks are filled by fixed rules

Where the schema requires a value the source does not hold, the loaders SHALL
fill it by these rules:

- 典拠形アクセス・ポイント of a 著作 is its title and its first creator's name,
  or its title alone when the 著作 is an anthology (NCR2018 #22.1.8.3); of a
  表現形 that of its 著作 plus its language; and of a 個人 their name; a
  collision adds a numeric qualifier (`(2)`, `(3)`, …) in load order, and the
  same record keeps the same access point on every re-run;
- a 著作's first creator is the first linked 著者 (紙単行本) or 作家 (書籍) of
  its lowest-numbered volume with a whole-number 巻次 from 1 that links any
  creator, a volume without 巻次 counting as 1; ties go to the lowest record id.
  A new 作品 whose only creator-linking volumes have a 巻次 that is 0 or not a
  whole number is not loaded, and the report lists it;
- 体現形.版表示 is 通常版 unless the volume's title states one in parentheses,
  as （特装版） does;
- a 巻's edition type is 単行本 unless the 作品's or the volume's title carries
  an edition in parentheses （ワイド版）, or the volume's title names an English
  edition listed in an owner-maintained table (the VIZ _Maison Ikkoku_
  Collector's Edition → ワイド版); an English edition name not in the table is
  listed for review;
- 著作.連載状況 is 完結 when the 作品 is marked 完結, else 連載中;
- 紙単行本 著者 links carry no role, so each becomes a credit with the
  関連指示子 `unknown` at the 著作 level, once per 著作 and 個人, or, when the
  著作 is an anthology, at the level of the record's 体現形, once per 体現形
  and 個人;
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

#### Scenario: An anthology's access point is its title

- **WHEN** a 作品 titled 「やがて君になる 公式コミックアンソロジー」 has
  アンソロジー ticked and its volumes link several 著者
- **THEN** its 著作's access point
  is 「やがて君になる 公式コミックアンソロジー」, and its Japanese 表現形's
  is 「やがて君になる 公式コミックアンソロジー. 日本語」

#### Scenario: Two anthologies with the same title get qualifiers

- **WHEN** two 作品 marked アンソロジー have the same title
- **THEN** their 著作 have distinct access points, the second ending in `(2)`

#### Scenario: The first creator comes from the lowest-numbered volume

- **WHEN** a 作品's 紙単行本 with 巻次 3 links 著者 A first, and its
  紙単行本 with 巻次 2 links 著者 B first
- **THEN** its 著作's access point begins with B's access point

#### Scenario: A volume-0 creator never names a new work

- **WHEN** a new 作品's only creator-linking 紙単行本 has 巻次 0
- **THEN** no 著作 is created for it, and the report lists it as unresolved

#### Scenario: A decimal volume's creator never names a new work

- **WHEN** a new 作品's only creator-linking 紙単行本 has 巻次 4.1
- **THEN** no 著作 is created for it, and the report lists it as unresolved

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
- It SHALL remember each 個人's last lookup: when it ran, its outcome (set,
  review, no ISBN to look up, or failed) and the ISBNs it covered.
- It SHALL skip a 個人 whose last lookup ran under 30 days ago and did not fail,
  unless the 個人 is now credited on a 体現形 with an ISBN that lookup did not
  cover. A failed lookup SHALL be retried on the next run. An option SHALL make
  a run look up every 個人 without a 典拠ID, whatever their history.
- A limit on the run SHALL count the 個人 looked up, not those skipped.
- When the 典拠ID it would set is found on another 個人 at the moment of
  writing, it SHALL set nothing for that 個人, list it for review, and go on
  with the run.
- Its summary SHALL count the 個人 skipped as recently looked up.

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

#### Scenario: A person looked up recently is skipped

- **WHEN** a 個人's lookup 10 days ago went to review, and no ISBN has been
  added to their books since
- **THEN** the run makes no request for that 個人, and the summary counts one
  skipped

#### Scenario: A failed lookup is retried

- **WHEN** a 個人's lookup yesterday failed because NDL did not answer
- **THEN** the run looks that 個人 up again

#### Scenario: A new book brings a person back

- **WHEN** a 個人's lookup 10 days ago covered one ISBN, and they have since
  been credited on a second 体現形 with an ISBN
- **THEN** the run looks that 個人 up again, asking about both ISBNs

#### Scenario: A person looked up long ago is looked up again

- **WHEN** a 個人's lookup 31 days ago went to review
- **THEN** the run looks that 個人 up again

#### Scenario: The option ignores the history

- **WHEN** the run is given the option to ignore the history, and a 個人's
  lookup 10 days ago went to review
- **THEN** the run looks that 個人 up again

#### Scenario: The limit counts lookups

- **WHEN** the run's limit is 2, and of the first three 個人 without a 典拠ID
  the first was looked up 10 days ago
- **THEN** the second and third are looked up, and the first is skipped

#### Scenario: A 典拠ID taken meanwhile goes to review

- **WHEN** another writer gives `00960195` to a different 個人 after the run has
  checked that no 個人 holds it, and before the run writes it
- **THEN** no 典拠ID is set for this 個人, the review list says `00960195` is
  already on another 個人, the run goes on, and its exit status is unaffected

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

### Requirement: Only whole-number volumes load

A 紙単行本 or 書籍 record whose 巻次 or 巻数 is not a whole number from 1 (0,
0.5, 7.8) SHALL NOT be loaded. The report SHALL list it as skipped, with the
value, so the run fails unless given `--allow-skips`. A record without a 巻次
SHALL load as 巻 `1`, and a whole number SHALL load as recorded.

#### Scenario: A volume 0 is skipped

- **WHEN** a 紙単行本 record has 巻次 0
- **THEN** no 巻, 体現形 or 個別資料 is created for it, the report lists it as
  skipped, and the run exits non-zero

#### Scenario: A decimal volume is skipped and reported

- **WHEN** a 紙単行本 record has 巻次 8.5, and a 書籍 record has 巻数 1.5
- **THEN** no 巻 is created for either, and the report lists each as skipped
  with its value, 8.5 and 1.5

#### Scenario: A whole-number volume loads

- **WHEN** a 紙単行本 record has 巻次 8
- **THEN** a 巻 with 巻次 `8` is created

### Requirement: Work relations load from 作品

The loaders SHALL load each 作品's 関連作品 link and 関連の種類 as one
relationship. The linked 作品's 著作 SHALL be the 記述対象, the 作品's own
著作 the 関連先, and 関連の種類 the designator. A link to an edition-in-name
作品 SHALL resolve to its original's 著作. A changed 関連の種類 SHALL update the
relationship on the next run, unless it was edited in Postgres. The report SHALL
list:

- a link without 関連の種類, a 関連の種類 the vocabulary lacks, a 作品 linking
  more than one 関連作品, a 関連の種類 without a link, and a link resolving to
  the 作品's own 著作, as skipped, with no relationship loaded;
- a link to a 作品 that was not loaded, as unresolved.

#### Scenario: A spin-off links to its original

- **WHEN** 作品 「もっと!天幕のジャードゥーガル」 links 関連作品
  「天幕のジャードゥーガル」 with 関連の種類 スピンオフ
- **THEN** one relationship has 「天幕のジャードゥーガル」's 著作 as 記述対象,
  「もっと!天幕のジャードゥーガル」's as 関連先 and the designator スピンオフ

#### Scenario: A link without a category is skipped

- **WHEN** a 作品 links a 関連作品 and leaves 関連の種類 empty
- **THEN** no relationship is loaded for it, the report lists it as skipped, and
  the run exits non-zero

#### Scenario: A category without a link is skipped

- **WHEN** a 作品 sets 関連の種類 外伝 and links no 関連作品
- **THEN** no relationship is loaded for it, and the report lists it as skipped

#### Scenario: A category change reaches the relationship

- **WHEN** a loaded relationship's 関連の種類 is changed in Airtable from
  スピンオフ to 外伝, and the row was not edited in Postgres
- **THEN** the next run sets its designator to 外伝 and creates no second row

#### Scenario: Two parents are skipped

- **WHEN** a 作品 links two 関連作品
- **THEN** no relationship is loaded for it, and the report lists it as skipped

#### Scenario: An unknown category is skipped

- **WHEN** a 作品's 関連の種類 is a value the vocabulary does not hold
- **THEN** no relationship is loaded for it, and the report lists it as skipped

### Requirement: Novelizations relate to their manga

When a 作品's 書籍 load as a separate novel 著作, the loaders SHALL also load a
relationship with the manga 著作 as 記述対象, the novel 著作 as 関連先 and the
designator 小説化.

#### Scenario: A split novelization is related

- **WHEN** a 作品 links two 紙単行本 and two 書籍 titled 「小説 X １」 and
  「小説 X ２」
- **THEN** the novel 著作 「小説 X」 is the 関連先 of a 小説化 relationship
  whose 記述対象 is the manga 著作

### Requirement: A relationship entered in Postgres wins

When the loaders would load a relationship for two 著作 that Postgres already
relates by a row the loaders did not write, in either direction and under any
designator, they SHALL keep that row, load nothing for the pair, and list the
pair in the report. Between the loaders' own rows for one pair, the owner's
Airtable link SHALL be kept over an automatic 小説化 relationship.

#### Scenario: An app-entered relation is kept

- **WHEN** the owner related the novel 著作 to the manga 著作 under 付属 in
  Postgres, and a run would load the automatic 小説化 relationship for the same
  pair in the other direction
- **THEN** the owner's row is unchanged, no row is added, and the report lists
  the pair

#### Scenario: The owner's link beats the automatic one

- **WHEN** the planned rows include an Airtable link and an automatic 小説化
  relationship for the same two 著作
- **THEN** only the Airtable link is loaded, and the report lists the automatic
  one

### Requirement: A record's rows follow it when its target changes

When a record's rows must move to another target (a 紙単行本 moved to another
作品 in Airtable, or a credit whose level changes), a re-run SHALL move a row
the record alone produces in place, keeping its primary key and the rows below
it. A row that other records still produce at its old target SHALL stay, and the
moving record SHALL get its own row at the new target. A row whose records each
now want a different target SHALL become one row per target. No row SHALL be
deleted.

#### Scenario: A volume moved to another 作品 keeps its copies

- **WHEN** a loaded 紙単行本 record is moved in Airtable to another 作品
- **THEN** its 巻 moves to the new 作品's 表現形 with the same id, its 体現形
  and 個別資料 are unchanged, and the old 作品 has no 巻 for it

#### Scenario: A shared credit stays with the series

- **WHEN** 著者 A is linked by the series' volumes and by an anthology volume
  that moves to its own 作品
- **THEN** A's credit on the series 著作 remains, and the moved volume's credit
  for A is a separate row

#### Scenario: A credit moves from the 著作 to a 体現形 in place

- **WHEN** an `unknown` credit on a 著作 is given by one 紙単行本 only, and its
  作品 is ticked アンソロジー
- **THEN** the same credit row now targets that record's 体現形, and the run
  reports no error

#### Scenario: A book's 著者 credit moves to its 体現形 in place

- **WHEN** a 著者 credit on a 著作 is given by one 書籍's 作家 link, and its
  作品 is ticked アンソロジー
- **THEN** the same credit row, still 著者, now targets that 書籍's 体現形, and
  the report lists no 著作-level 著者 credit as gone

#### Scenario: A credit given by several volumes splits per volume

- **WHEN** a 挿絵者 credit on a 表現形 was given by three 書籍 records, and each
  now gives it on its own 体現形
- **THEN** three 挿絵者 credits exist, one per 体現形, none on the 表現形, and a
  second run changes nothing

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

### Requirement: An authority lookup resumes from the replies already received

`load:authority` SHALL keep what it reads from each successful NDL reply for an
ISBN (the reply's records and the creators in each) across runs, from the moment
the reply arrives. It SHALL NOT keep NDL's reply document itself, nor a reply
that it could not read.

- A kept reply under 30 days old SHALL be used in place of a request, for every
  個人 credited on that ISBN. An older one SHALL be requested again, and the new
  reply SHALL replace it.
- A failed request, or an interrupted run, SHALL NOT discard the replies already
  kept, in this run or an earlier one. The next lookup of that 個人 SHALL
  request only the ISBNs without a kept reply under 30 days old.
- Where another requirement says a lookup asks about an ISBN (for example, when
  a new book brings a 個人 back), a kept reply under 30 days old for that ISBN
  counts as asking: the lookup decides from it without a new request.
- The decision for a 個人 SHALL be made only once every one of their ISBNs has a
  kept reply under 30 days old, and SHALL be the decision the same replies would
  give if they had all arrived in one run.
- The option that makes a run look up every 個人 whatever their history SHALL
  also request every ISBN again, whatever replies are kept.
- A 個人 whose lookup failed SHALL be listed for review with how many of their
  ISBNs have a kept reply and how many are still to request.

#### Scenario: A failed lookup resumes where it stopped

- **WHEN** a 個人 has four ISBNs, and a run received replies for the first two
  and then failed on the third
- **THEN** the next run requests only the third and fourth ISBNs, and decides
  from the replies for all four

#### Scenario: An interrupted run keeps its replies

- **WHEN** a run is interrupted after receiving replies for two of a 個人's five
  ISBNs
- **THEN** the next run requests only the other three ISBNs for that 個人

#### Scenario: People who share a book share its request

- **WHEN** two 個人 without a 典拠ID are credited on the same 体現形, and the
  first has been looked up
- **THEN** that 体現形's ISBN is not requested again for the second, in the same
  run or a later one within 30 days

#### Scenario: An old reply is requested again

- **WHEN** a 個人's ISBN has a kept reply from 31 days ago, and the 個人 is
  looked up
- **THEN** the ISBN is requested again, and the new reply replaces the kept one

#### Scenario: Kept replies give the same decision

- **WHEN** a 個人's three ISBNs were answered across two runs, and one record
  names the matching creator with a different authority identifier
- **THEN** no 典拠ID is set, and the review list shows both identifiers with
  their ISBNs, as when all three replies arrive in one run

#### Scenario: The option ignores kept replies

- **WHEN** the run is given the option to ignore the history, and a 個人's ISBN
  has a kept reply from yesterday
- **THEN** that ISBN is requested again

#### Scenario: A failed lookup reports its progress

- **WHEN** a 個人's lookup fails with two of their four ISBNs answered
- **THEN** the review list says the lookup failed with 2 of 4 ISBNs answered,
  and that the 個人 is left for the next run

### Requirement: An authority run is recorded in the database

`load:authority` SHALL record each run in the database, so that a run in
progress, finished, interrupted or dead can be read with a query instead of from
its terminal. Its run, its turns at the NDL lock and its end SHALL be recorded
as for every NDL client (requirement "NDL turns are recorded in the database",
spec `ingestion/discovery`); this requirement adds what is particular to
`load:authority`.

- When a run starts, before it waits for the NDL lock, it SHALL record the start
  time and its options (the limit, and whether it ignores the history).
- It SHALL keep these counts current after each 個人:
  - the 個人 without a 典拠ID it found, looked up, and skipped as recently
    looked up;
  - the 個人 looked up by outcome: set (and how many of those had differences
    listed), review, no ISBN to look up, and failed;
  - the number of review lines.
- A query SHALL give, for a run, the NDL requests sent and the refusals by kind
  (HTTP 429, any other status that was not 200, no reply, a 200 it could not
  read), its turns at the NDL lock, the time it waited for the lock, and the
  time it held it. These SHALL be current as of the run's last finished turn.
- For each 個人 without a 典拠ID, a query SHALL give the number of their ISBNs
  and how many of them have a kept reply under 30 days old.
- The owner SHALL be able to read these records and SHALL NOT be able to write
  them; the discovery worker SHALL have no access to the counts or the kept
  replies.
- The summary the run prints SHALL come from the same counts, SHALL count 個人
  by outcome, with the number of review lines given separately, and SHALL also
  be printed when the run is interrupted.

#### Scenario: A run in progress can be read

- **WHEN** a run has looked up three 個人 (one set, two for review) and is
  waiting for a reply for the fourth
- **THEN** a query shows the run with no end, three 個人 looked up with those
  outcomes, and the NDL requests of its finished turns

#### Scenario: Refusals are counted by kind

- **WHEN** NDL answers one ISBN's request with 429 twice, then gives no reply
  once, then answers 200
- **THEN** a query for the run gives four requests sent, two 429 refusals and
  one with no reply

#### Scenario: Turns at the lock are counted

- **WHEN** a run sends five requests, all answered, while a discovery run waits
  for the NDL lock once
- **THEN** a query for the run gives two turns, a time waited greater than zero,
  and a time held

#### Scenario: An interrupted run is recorded and summarized

- **WHEN** a run is interrupted after two 個人
- **THEN** the run record shows it ended as interrupted, with two 個人 looked
  up, and the summary is printed

#### Scenario: The summary counts people, not review lines

- **WHEN** a run sets two 典拠ID, one of them with a name difference listed,
  sends one 個人 to review, and finds one 個人 with no ISBN
- **THEN** the summary counts 2 set (1 with differences), 1 for review and 1
  without an ISBN, and gives the number of review lines separately

#### Scenario: Per-person progress can be read

- **WHEN** a 個人 has five ISBNs and replies for two of them are kept from
  yesterday
- **THEN** a query gives five ISBNs and two answered for that 個人

#### Scenario: The owner reads the records but cannot change them

- **WHEN** the owner's role reads and then tries to change a run's counts
- **THEN** the read succeeds and the change is refused, and the discovery
  worker's role can do neither

### Requirement: NDL loaders send requests in turns at the NDL lock

`load:isbn` and `load:authority` SHALL send NDL requests only in turns at the
NDL lock (requirement "A run holds the NDL lock while it talks to NDL", spec
`ingestion/discovery`). A turn MAY end between any two of their requests:
between two of a 個人's ISBNs for `load:authority`, and between two pages of a
search for `load:isbn`. `load:authority` SHALL NOT take the lock for a 個人
whose ISBNs all have kept replies under 30 days old.

While a loader waits for the lock, it SHALL wait with no time limit and show the
wait on its progress line until it takes the lock. It SHALL print one INFO line
when it takes the lock after a wait, saying how long it waited, and none for a
take without a wait or for a release; its turns are recorded instead. Both
loaders SHALL print a progress line.

A second `load:authority` run SHALL still exit at once while one is in progress;
that refusal is separate from the NDL lock.

#### Scenario: An authority lookup yields within a person

- **WHEN** `load:authority` looks up a 個人 with five ISBNs to request, all
  answered, while a discovery run is waiting for the NDL lock
- **THEN** three ISBNs are requested, the discovery run takes the next turn, the
  other two ISBNs are requested in `load:authority`'s turn after that, and the
  個人 is decided once all five replies have arrived

#### Scenario: A kept reply takes no turn

- **WHEN** `load:authority` looks up a 個人 whose ISBNs all have kept replies
  under 30 days old
- **THEN** it does not take the NDL lock for that 個人

#### Scenario: A long search is split between turns

- **WHEN** `load:isbn` fetches a search whose results span four pages while a
  discovery run is waiting for the NDL lock
- **THEN** three pages are fetched, the discovery run takes the next turn, and
  the fourth page is fetched in `load:isbn`'s turn after that, and the volume is
  decided from all four pages

#### Scenario: The wait is shown and logged once

- **WHEN** `load:authority` waits for the NDL lock across two progress intervals
  and then takes it
- **THEN** both progress lines show that it is waiting for the NDL lock, one
  INFO line says it took the lock and how long it waited, and no line is printed
  when it releases the lock

#### Scenario: A loader resumes after the worker

- **WHEN** `load:isbn` is waiting for the NDL lock and the discovery run
  releases it
- **THEN** `load:isbn` takes the lock and starts its next request at least 30
  seconds later

#### Scenario: A loader's first request is spaced from its first take

- **WHEN** `load:isbn` starts and finds the NDL lock free
- **THEN** it takes the lock and starts its first search at least 30 seconds
  later

#### Scenario: Two loaders take turns

- **WHEN** `load:isbn` and `load:authority` run at the same time, both with
  requests to send
- **THEN** no NDL request of one is sent while the other holds the NDL lock, and
  their turns alternate

#### Scenario: A second authority run still exits

- **WHEN** a `load:authority` run is in progress and a second one starts
- **THEN** the second one exits with a message saying a run is in progress, and
  sends no NDL request

### Requirement: A store's name loads as its English and Japanese names

The store loader SHALL load an Airtable store's name as the 小売店's English and
Japanese names, split as the purchases spec splits a combined name (spec
catalog/purchases, "A store has an English and a Japanese name"), and SHALL find
the 小売店 by its English name and location. A store's time zone SHALL be its
country's default. Stores loaded before the names were split SHALL NOT be
reported as edited in Postgres on the next run.

#### Scenario: A combined name loaded

- **WHEN** an Airtable store is named `Comiket (コミケット)`
- **THEN** its 小売店 has the English name `Comiket` and the Japanese name
  `コミケット`

#### Scenario: Re-run after the split

- **WHEN** the store loader runs again after the names were split, with no
  Airtable store changed
- **THEN** it updates no 小売店 and reports none as edited in Postgres

### Requirement: Purchases load from Airtable

The loaders SHALL load each Airtable 購入 as a 購入, after the stores and the
volumes it links (owner, 2026-12-18; fixes the purchases loader's offsets). The
purchase SHALL be at the 小売店 its store links to, with its order id, order
URL, status, shipping method and notes, and a line for each linked copy of
a 紙単行本
or 書籍 record, each with no price, no status or kind before the purchase (that
was never captured), and the work fact of its copy's 著作 (followed or
collected) as of the load. The loader SHALL NOT change a copy's status, and
SHALL NOT make a `duplicate`: two owned copies of one volume stay as Airtable
has them. A purchase with no store link SHALL be skipped and reported.

The receipt currency SHALL be dollars when only a dollar total is set, yen when
only a yen total or shipping is set, and otherwise the store's country's
currency (dollars for the United States); a total in the other currency SHALL be
the settled amount. Its time SHALL be 12:00 on the Airtable date in the store's
time zone; when several purchases at one store on one day have no order id, each
after the first SHALL be one minute later than the one before, in the order they
were created, and a purchase with an order id SHALL keep 12:00. Two purchases
with one order id on one day SHALL be one, reported as merged. The owner-typed
name SHALL NOT be stored, and SHALL be compared with the date and store, a
disagreement being reported. A copy SHALL be on only one purchase line: the
earlier purchase keeps it, and the other is reported. Links to magazine issues
and digital volumes SHALL be counted in the report and not loaded. A second run
with no Airtable change SHALL write nothing and report no edit, including after
a receipt replaced a loaded purchase (spec ingestion/receipt-reconciliation).
The Airtable `fees` field SHALL NOT be loaded, and a purchase where it is not
empty SHALL be reported (owner, 2026-12-18). A loaded line SHALL have no
discovery fact unless discovery created its copy's 体現形 (spec
catalog/purchases).

#### Scenario: A purchase with its copies

- **WHEN** an Airtable purchase at Kinokuniya Shinjuku Main Store, dated
  2025-12-27, links three 紙単行本 records
- **THEN** a 購入 exists at that store at 2025-12-27 12:00 Tokyo time (03:00
  UTC) with three lines, no prices, no status or kind before the purchase, and
  each recording its copy's work fact (followed or collected) as of the load, no
  discovery fact, and no copy's status changes

#### Scenario: Collision offsets

- **WHEN** three Airtable purchases at one store on one day have no order id
- **THEN** they are loaded at 12:00, 12:01 and 12:02 that day, in the order they
  were created

#### Scenario: An order id tells purchases apart

- **WHEN** two purchases at one store on one day have different order ids
- **THEN** both are loaded at 12:00, and a third with no order id is loaded at
  12:00 beside them

#### Scenario: A dollar purchase

- **WHEN** an Airtable purchase at Kinokuniya SF has a dollar total of $87.93
  and no yen total
- **THEN** its 購入 is in dollars with that total

#### Scenario: The name disagrees

- **WHEN** an Airtable purchase named `2025-12-26 cdjapan` is dated 2025-12-27
  and linked to Kinokuniya
- **THEN** it is loaded as dated and linked, and the report names both values

#### Scenario: A copy on two purchases

- **WHEN** two Airtable purchases link one copy
- **THEN** the earlier purchase has its line, and the other is loaded without it
  and reported

#### Scenario: No store

- **WHEN** an Airtable purchase has no store link
- **THEN** it is skipped and reported, and nothing is written for it

#### Scenario: Linked issues are counted

- **WHEN** an Airtable purchase links two magazine issues
- **THEN** the purchase is loaded with no line for them, and the report counts
  two links not loaded

#### Scenario: Fees are not loaded

- **WHEN** an Airtable purchase has a `fees` value
- **THEN** the purchase is loaded with no amount from it, and the report names
  the purchase and the value

#### Scenario: Re-run of the purchase load

- **WHEN** the purchases are loaded again with no Airtable change
- **THEN** nothing is written, and no 購入 is reported edited

### Requirement: Loaded rows record their origin

When a loader step inserts a 体現形 or a 個別資料 for an Airtable record, it
SHALL record in the same transaction that the row was loaded from Airtable,
naming the step's source table and the record (spec catalog/provenance). A row
it only updates, and a discovered row it adopts, SHALL keep its origin.

#### Scenario: A new volume loaded

- **WHEN** a 紙単行本 record with no 体現形 yet is loaded
- **THEN** its 体現形 and copy record that they were loaded from that 紙単行本
  record

#### Scenario: An adopted volume keeps discovery

- **WHEN** a 紙単行本 record adopts a discovered 体現形 and its `pending` copy
- **THEN** both keep discovery as their origin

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

### Requirement: Every Airtable record is accounted for

After its load steps, each loader run SHALL place every record that it fetched
from every table in the Airtable base in exactly one category:

- **loaded:** a step of this run created, updated or confirmed a row from it (a
  row the ledger holds from an earlier run does not count);
- **reported:** this run's report names it as not loaded (skipped, or merged
  with none of its group loading);
- **excluded:** its table is on the configured list of excluded tables, each
  with a stated reason;
- **unaccounted for:** anything else.

The base changes between runs, so each run SHALL check the records it fetched,
and SHALL count the records of excluded tables as well as loaded ones. A loader
SHALL NOT leave a record out without naming it in the report. The run SHALL
print a count per category for each table, and SHALL list every unaccounted
record by table, record ID and title in its output and its report. Any
unaccounted record SHALL make the run exit non-zero, even with `--allow-skips`.

When a step fails and its transaction rolls back, the run SHALL record, for each
table that step reads, how many fetched records were discarded, without listing
them.

Each run SHALL write a coverage summary: the time of the fetch, the per-table
totals and category counts, the counts discarded by failed steps, the
unaccounted records, and whether the run was partial. A run limited to some
tables SHALL check only those tables and SHALL mark its summary partial. The
summary of a cutover run SHALL be committed to the repository as the record of
the cutover's completeness, and a partial run SHALL NOT serve as a cutover run.

Every field of every loaded table in the committed Airtable schema SHALL be
either read by a loader or listed as ignored with a reason. A record that holds
a field the committed schema does not list SHALL be reported as informational.

#### Scenario: A clean run accounts for every record

- **WHEN** every record of the loaded tables loads, and the base also has an
  excluded table
- **THEN** each record of the loaded tables counts as loaded, each record of the
  excluded table counts as excluded, nothing is unaccounted, and the run's exit
  status is unaffected

#### Scenario: A merge that loads no record is reported, not lost

- **WHEN** two 紙単行本 records share a 巻次 and differ in title, so neither
  loads
- **THEN** both count as reported, not unaccounted

#### Scenario: A record no loader looked at fails the run

- **WHEN** a loaded table has a record that no step of this run loaded and that
  the report does not name
- **THEN** the run exits non-zero and lists that record's table, record ID and
  title as unaccounted

#### Scenario: --allow-skips does not hide an unaccounted record

- **WHEN** a run is given `--allow-skips` and has an unaccounted record
- **THEN** it exits non-zero

#### Scenario: A table nobody loads fails until it is excluded

- **WHEN** the base has a table that no loader reads and that is not on the
  excluded list
- **THEN** each of its records is unaccounted and the run exits non-zero

#### Scenario: A record loaded only by an earlier run is unaccounted

- **WHEN** the ledger holds a row from an earlier run for a record, and this run
  neither loads nor reports that record
- **THEN** the record is unaccounted and the run exits non-zero

#### Scenario: Excluded tables are counted as they are at the fetch

- **WHEN** the owner adds a record to an excluded table between two runs
- **THEN** the second run's summary counts it as excluded, its total for that
  table is one higher, and the exit status is unaffected

#### Scenario: A failed step records what it discarded

- **WHEN** the 紙単行本 step fails and its transaction rolls back
- **THEN** the run exits non-zero, and its output and summary give how many
  紙単行本 and 書籍 records were discarded, without listing them

#### Scenario: Every run writes a coverage summary

- **WHEN** a run finishes, whether or not it succeeded
- **THEN** a coverage summary holds its fetch time, per-table totals and
  category counts, discarded counts and unaccounted records

#### Scenario: A partial run says so

- **WHEN** a run is limited to the 出版社 table
- **THEN** it checks only 出版社 records, says the coverage check was partial,
  and marks its summary partial

#### Scenario: A new field in the schema fails the field check

- **WHEN** the committed Airtable schema lists a field of a loaded table that no
  loader reads and that is not on the ignored list
- **THEN** the field-coverage test fails and names the table and field

#### Scenario: A field added since the export is noticed

- **WHEN** a fetched record holds a field that the committed schema does not
  list
- **THEN** the report lists the table and field as informational, and the run's
  exit status is unaffected

### Requirement: A link removed in Airtable is reported

When a record loads in a run, but a link row the ledger holds from that record
in an earlier run is no longer wanted by any step of the run (a pen-name link, a
circle membership, a credit or another link removed in Airtable while both
linked records still load), the run SHALL delete that row from Postgres and
report the removal with the record, the target table and the row's key. It SHALL
NOT pass silently. A link row whose columns were edited in Postgres since the
loader last wrote it SHALL be kept, and reported as kept because it was edited,
as other rows edited in Postgres are. These report items are informational: they
SHALL NOT make the run exit non-zero.

#### Scenario: A removed pen-name link is removed and reported

- **WHEN** a run loads a 別名 link between two 著者 records, and the owner then
  removes that link in Airtable while keeping both records
- **THEN** the next run deletes the 個人と個人との関連 row of that pair and
  reports it as removed in Airtable

#### Scenario: A removed circle membership is removed and reported

- **WHEN** a run loads a 著者's membership of a サークル, and the owner then
  removes the 著者 from the circle's `著者` links
- **THEN** the next run deletes the 個人_サークル row of that membership and
  reports it as removed in Airtable

#### Scenario: A removed link edited in Postgres is kept

- **WHEN** a run loads a parent-company link between two 出版社 records, the
  owner changes that publisher_relationships row's relationship in Postgres, and
  then removes the link in Airtable
- **THEN** the next run keeps the row and reports it as kept because it was
  edited in Postgres

#### Scenario: A removed link does not fail the run

- **WHEN** a run deletes a link removed in Airtable, and nothing else in its
  report fails the run
- **THEN** the run's exit status is zero
