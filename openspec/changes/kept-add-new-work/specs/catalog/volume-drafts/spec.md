# Spec Delta: catalog/volume-drafts

## ADDED Requirements

### Requirement: A kept add becomes a new 著作 the owner names

The owner SHALL be able to choose a **new 著作**, given a title and a 巻次, for
an add with an ISBN beginning 9784 kept as "ambiguous" because the volume was
unclear, several 著作 matched, the one 著作 matched gave no volume number, or
that 著作 was not confirmed. The add SHALL become `queued`, and when its record
is next read the processor SHALL settle it as it settles a record that matches
no 著作, with these differences:

- the new 著作's title SHALL be the owner's title, and its 巻 SHALL have the
  owner's 巻次, reduced to its number as the processor reduces a record's
  volume, instead of any title or volume read from the record;
- the volume being unclear SHALL NOT keep the add;
- the new 著作's reading SHALL be the record's title reading only when that
  reading fits the owner's title (design D4), and otherwise SHALL be empty.

The 著作, its ja 表現形, the 巻, the 体現形 with the add's ISBN and the add's
copy (for a bought add, its receipt line's copy) SHALL be created in one
transaction. Their access points SHALL be formed as for any new 著作 the
processor makes (the first creator and the title, then the language for the
表現形, qualified when taken). The 出版社 SHALL be the one the record's 出版者
matches through the name view, or the one the owner chose among several. When it
matches none, the add SHALL be kept as "unknown publisher" naming its variant,
and the owner's choice SHALL stay until the add is settled.

A blank title or 巻次 SHALL be refused, as SHALL an add whose reason and detail
do not offer a new 著作. The choice SHALL replace a separate-work or edition-run
choice the add had, and choosing either of those SHALL replace it. The same
choice sent again for a `queued` add SHALL write nothing; a different one SHALL
be refused. Only the owner's session SHALL be able to choose it.

#### Scenario: A glued volume number made into a new 著作

- **WHEN** an add bought on a receipt line is kept as "ambiguous" with detail
  "volume unclear" for a record titled 「管狐のモナカ２」 with no volume field,
  whose 出版者 「ＫＡＤＯＫＡＷＡ」 is a variant linked to 出版社 105, the owner
  chooses a new 著作 titled 「管狐のモナカ」 with 巻次 「2」, and the stub
  answers the add's ISBN with the same record
- **THEN** a 著作 「管狐のモナカ」 exists with a ja 表現形 and a 単行本 巻 2,
  whose 体現形 has the add's ISBN and 出版社 105, the receipt line has its copy,
  and the add is `added`

#### Scenario: Access points as the processor forms them

- **WHEN** the record of a new-著作 add names the creator 「作者, 一, 1980-」,
  the owner titles the 著作 「試験」, and a 著作 with the access point
  「作者, 一. 試験」 already exists
- **THEN** the new 著作's access point is 「作者, 一. 試験 (2)」, and its ja
  表現形's is 「作者, 一. 試験 (2). 日本語」

#### Scenario: The owner's 巻次 is reduced to its number

- **WHEN** the owner chooses a new 著作 for a kept add with 巻次 「第02巻」, and
  the stub answers with the same record
- **THEN** the new 巻's 巻次 is 「2」

#### Scenario: An unknown 出版者 waits for its link

- **WHEN** the owner chooses a new 著作 for a kept add whose record's 出版者
  matches no 出版社, and the stub answers with the same record
- **THEN** the add is kept as "unknown publisher" naming the variant, and once
  the owner links the variant and the stub answers again, the add is `added`
  under the owner's title and 巻次

#### Scenario: Not offered without one record

- **WHEN** the owner chooses a new 著作 for an add kept as "not found", or as
  "ambiguous" with detail "2 records"
- **THEN** the write is refused, and the add is still kept

#### Scenario: A blank title is refused

- **WHEN** the owner chooses a new 著作 with a title of white space only
- **THEN** the write is refused, and the add is still kept

#### Scenario: Choosing a new 著作 twice

- **WHEN** the owner's choice of a new 著作 for a kept add is sent twice with
  the same title and 巻次
- **THEN** the add is `queued` with that choice, and the second request writes
  nothing

#### Scenario: A new 著作 replaces a separate work

- **WHEN** an add had a separate work chosen, is kept again as "ambiguous" with
  detail "volume unclear", and the owner chooses a new 著作
- **THEN** the add has the new-著作 choice and no separate-work choice

#### Scenario: The worker cannot choose a new 著作

- **WHEN** the processor's role calls the owner's new-著作 choice
- **THEN** the call is refused for lack of privilege
