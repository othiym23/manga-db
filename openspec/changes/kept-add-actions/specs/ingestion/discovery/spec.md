# Spec Delta: ingestion/discovery

## MODIFIED Requirements

### Requirement: New volumes enter as pending

For a record, from the harvest or a search, whose title is a followed series'
著作 title followed only by a volume number, whose 出版者 matches the series'
出版社 through the name view (spec catalog/collection-model, "A printed 出版社
name is a variant of a 出版社": its native name or a linked variant's name),
which is a plain edition, which carries an ISBN that no 体現形 carries and that
is not recorded as seen, and whose 巻次 no 巻 of that 表現形's edition run has,
the run SHALL create on the 表現形 a 巻 with that 巻次, a 体現形 carrying the
ISBN and the record's date, and a 個別資料 with status `pending`. It SHALL then
record the ISBN as seen.

#### Scenario: A forthcoming volume becomes a candidate

- **WHEN** a harvested record is 巻次 8 of a followed series from its publisher,
  with an ISBN no 体現形 carries, and the 表現形 has 巻次 1 to 7
- **THEN** a 巻 8, a 体現形 with that ISBN and a `pending` 個別資料 exist on the
  表現形, and the ISBN is recorded as seen

#### Scenario: A volume printed under a linked variant

- **WHEN** a followed series' latest 体現形 is of 出版社 105 「角川書店」, which
  has the linked variant 「ＫＡＤＯＫＡＷＡ」, and a record of its 巻次 8 prints
  the 出版者 「ＫＡＤＯＫＡＷＡ」
- **THEN** a 巻 8 with a `pending` copy is created, as for a record printed
  「角川書店」

#### Scenario: Another work's record is ignored

- **WHEN** a record's title is a followed series' title followed by other words,
  such as a fan book
- **THEN** nothing is created and nothing is listed for review for it

#### Scenario: Another publisher's record is ignored

- **WHEN** a record's title matches a followed series but its 出版者 matches
  another 出版社's name in the view
- **THEN** nothing is created for it, and no variant is recorded

## ADDED Requirements

### Requirement: An unknown 出版者 on a followed series' record becomes a variant

When a record's title is a followed series' 著作 title followed only by a volume
number, and its 出版者 matches no name in the name view, the run SHALL record
the 出版者 as printed as an unlinked 出版社 variant unless the variant exists,
and SHALL suggest that series' 出版社 on it when the variant suggests none and
the record's title matches the series of exactly one 出版社. The run SHALL NOT
create a 出版社, a 巻, a 体現形 or a copy for the record, nor record its ISBN as
seen, so a later search can find it once the variant is linked. The report SHALL
list each variant the run recorded.

#### Scenario: An unknown 出版者 is recorded

- **WHEN** a followed series' latest 体現形 is of 出版社 105, and a record of
  its 巻次 8 prints the 出版者 「ＫＡＤＯＫＡＷＡ」, which no name in the view
  matches
- **THEN** an unlinked variant 「ＫＡＤＯＫＡＷＡ」 suggests 105, nothing else
  is created, the ISBN is not recorded as seen, and the report lists the variant

#### Scenario: Found again once linked

- **WHEN** the owner links that variant to 105, and the series' next search
  returns the same record
- **THEN** a 巻 8 with a `pending` copy is created, and the ISBN is recorded as
  seen
