# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A new 著作 is made from the book in the app

For a kept add that offers a new 著作 (spec `catalog/volume-drafts`, "A kept add
becomes a new 著作 the owner names"), the 本から作成 form SHALL offer
「新しい著作」 as its own button above the list of 著作 to choose from, apart
from the list, which carries its own heading. Choosing it SHALL show a title and
a 巻次, both editable and both required, and no 出版社: the record's 出版者
decides it. When the add carries the record its keep read, the title SHALL be
prefilled with the record's title proper, without an edition marker or a
subtitle, and with a trailing volume number split off, and the 巻次 with that
number. With no trailing number, the title SHALL be the title proper, and the
巻次 SHALL be empty. The form SHALL work with no network, and the choice SHALL
go through the offline write queue. The add SHALL show the owner's action until
the server's state replaces it, and a refusal SHALL be listed as needing
attention with its reason. For an add that does not offer a new 著作, the form
SHALL NOT offer it.

#### Scenario: The glued number split off

- **WHEN** the owner opens 本から作成 for an add kept as "ambiguous" with detail
  "volume unclear", whose record title is 「管狐のモナカ２」, and chooses
  「新しい著作」
- **THEN** the title reads 「管狐のモナカ」, the 巻次 reads 「2」, and no
  出版社 is asked for

#### Scenario: No trailing number

- **WHEN** the record title of such an add is 「試験 : 副題」, and the owner
  chooses 「新しい著作」
- **THEN** the title reads 「試験」, and the 巻次 is empty

#### Scenario: Chosen offline

- **WHEN** the owner, with no network, chooses 「新しい著作」 for such an add,
  keeps the prefilled title and 巻次, sends it, and later returns to the app
  with a network
- **THEN** the server's add is `queued` with that title and 巻次 chosen, and
  until then the app showed the action waiting

#### Scenario: A blank title, no request

- **WHEN** the owner clears the title and sends the form
- **THEN** nothing is queued, and the form says the title is needed

#### Scenario: Not offered for a not-found add

- **WHEN** the owner opens 本から作成 for an add kept as "not found"
- **THEN** the form offers the existing 著作 and not 「新しい著作」

### Requirement: A typed 巻次 is sent as its number

The 本から作成 form, for an existing 著作 or a new one, and the edition-run form
SHALL send a typed 巻次 that is a number written with 第, 巻, brackets or
leading zeros as that number, as the processor reduces a record's volume. Any
other 巻次 SHALL be sent as typed, after NFKC normalization and trimming.

#### Scenario: Leading zeros and 第…巻 are dropped

- **WHEN** the owner makes a kept add from the book under a 著作 that has 巻 2,
  typing 「02」, then another typing 「第２巻」
- **THEN** each request carries the 巻次 「2」, and no second 巻 2 is created

#### Scenario: Other forms are kept

- **WHEN** the owner types 「2.5」 or 「別巻」 as the 巻次
- **THEN** the request carries 「2.5」 or 「別巻」

### Requirement: The kept-add actions say 著作

The Japanese labels of the kept-add actions and their forms SHALL call the work
著作, never 作品: the separate-work action SHALL read 「別の著作」, its
confirmation 「別の著作として追加しますか？」, the 著作 search 「著作を検索」,
and the missing-著作 message 「著作を選んでください」. The English labels SHALL
stay as they are.

#### Scenario: Separate work in Japanese

- **WHEN** an add kept as "ambiguous" with detail "several works" is shown in
  Japanese, and the owner taps its separate-work action
- **THEN** the action read 「別の著作」, and the confirmation reads
  「別の著作として追加しますか？」

#### Scenario: English unchanged

- **WHEN** the same add is shown in English
- **THEN** the action reads "Separate work", and the confirmation reads "Add as
  a separate work?"
