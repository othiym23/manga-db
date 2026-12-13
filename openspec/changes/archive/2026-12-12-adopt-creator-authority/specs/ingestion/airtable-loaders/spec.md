# Spec Delta

## ADDED Requirements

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
