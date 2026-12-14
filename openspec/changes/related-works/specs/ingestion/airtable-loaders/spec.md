# Spec Delta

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

## ADDED Requirements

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
