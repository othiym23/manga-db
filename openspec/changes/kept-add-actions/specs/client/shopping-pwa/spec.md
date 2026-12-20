# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

### Requirement: Kept adds ask for the owner

The app SHALL show, beside the unsent count, how many adds are kept for a reason
other than "already tracked", and the list of adds SHALL show those adds first.
Each add SHALL show what its record said when the server has it (spec
`catalog/volume-drafts`, "A kept add carries what its record said"): the title
with its volume, the creators and the 出版者, below the add's own ISBN, title
and note, which stay as the owner gave them. A record title that repeats the
owner's title SHALL NOT be shown twice. Each kept add SHALL show its reason,
the 出版社 it names when several matched, and, for a "not found" add, the date
of its next lookup. It SHALL show the processor's detail, except when the add
names several 出版社: then the detail SHALL NOT be shown. An added add whose
体現形 awaits NDL SHALL say so.

For each kept add the owner SHALL be able to retry it, withdraw it unless it was
bought, and, when it names several 出版社, to choose one of them (spec
`catalog/volume-drafts`). The 出版社 to choose from SHALL be in a row of their
own under 「出版社を選ぶ」, and retrying and withdrawing in a separate row, not
drawn as choices. The owner SHALL also be able:

- for an add kept as "unknown publisher", to choose any 出版社 the app holds, or
  to create one with its native name, prefilled with the record's 出版者 as
  printed, and its English name, both required;
- for an add kept as "ambiguous" for several 著作, no volume number or a
  spin-off subtitle, to choose a separate work;
- for an add with an ISBN beginning 9784 kept as "not found" or "ambiguous", to
  make it from the book (requirement "A kept add is made from the book in the
  app").

These writes SHALL go through the offline write queue, and the add SHALL show
the owner's action until the server's state replaces it.

#### Scenario: Kept adds counted and listed first

- **WHEN** the server has an add kept as "not found", an add kept as
  "ambiguous", an add kept as "already tracked" and an added add, the added one
  the oldest
- **THEN** the app shows two kept adds, and lists those two before the others

#### Scenario: Next retry shown

- **WHEN** an add was kept as "not found" 2 days ago
- **THEN** the app shows it with the date of its next lookup, 5 days from now

#### Scenario: Retry from the app

- **WHEN** the owner retries a kept "ambiguous" add while online
- **THEN** the add is `queued` on the server, and the app shows one kept add
  fewer

#### Scenario: 出版社 chosen from the app

- **WHEN** a kept add names two 出版社 and the owner chooses one
- **THEN** the server's add is `queued` with that 出版社 chosen

#### Scenario: Withdrawn offline

- **WHEN** the owner withdraws a kept add with no network, and later returns to
  the app with a network
- **THEN** the add is `withdrawn` on the server, and the app no longer counts it
  as kept

#### Scenario: The record decides the 出版社

- **WHEN** an add is kept as "ambiguous" with the detail "2 publishers", naming
  two 出版社, and with a record titled 「試験 2」 by 「試験, 太郎」 whose 出版者
  names both publishers
- **THEN** its card shows the title, the creator and the 出版者, does not show
  "2 publishers", and shows the two 出版社 in one row and 再照会 and 取り下げる
  in another, 再照会 not drawn as a 出版社 is

#### Scenario: 出版社 created offline for an unknown publisher

- **WHEN** an add is kept as "unknown publisher" with a record whose 出版者 is
  「KADOKAWA」, and the owner, with no network, creates the 出版社 from the
  prefilled native name with the English name "KADOKAWA", then returns to the
  app with a network
- **THEN** the server has one 出版社 「KADOKAWA」, and the add is `queued` with
  it chosen

#### Scenario: A separate work from the app

- **WHEN** the owner chooses a separate work for an add kept as "ambiguous" with
  detail "several works"
- **THEN** the server's add is `queued` with a separate work chosen

#### Scenario: No making from the book for a non-Japanese ISBN

- **WHEN** an add whose ISBN begins 9798 is kept as "not found"
- **THEN** its card offers retry and withdraw, and does not offer to make it
  from the book

#### Scenario: Awaiting NDL shown

- **WHEN** an add was made from the book and its 体現形 awaits NDL
- **THEN** the app shows the add as added, and says its volume awaits NDL

## ADDED Requirements

### Requirement: A kept add is made from the book in the app

Making a kept add from the book (spec `catalog/volume-drafts`, "The owner
settles a kept add") SHALL ask for a 著作, a 巻次 and a 出版社. The 著作 SHALL
be chosen from those the owner follows, listed first, or found by searching the
titles of every 著作 with a ja 表現形. Choosing a 著作 SHALL prefill the 出版社
with that of its latest volume, which the owner may change to any 出版社 the app
holds. The 巻次 SHALL be typed, and SHALL be required. The form SHALL work with
no network, from the synced data, and the request SHALL go through the offline
write queue; a refusal SHALL be listed as needing attention with its reason.

#### Scenario: Made from the book offline

- **WHEN** the owner, with no network, makes a kept "not found" add with ISBN
  9784… from the book, choosing a followed 著作 from the list and typing 2, and
  later returns to the app with a network
- **THEN** the server's add is `added`, its 体現形 is 巻次 2 of that 著作 and
  awaits NDL, and the app shows the add as added

#### Scenario: Followed series first, 出版社 prefilled

- **WHEN** the owner opens the form for a kept add, and chooses a followed 著作
  whose latest volume's 出版社 is 秋田書店
- **THEN** the form listed the followed 著作 before any other, and its 出版社
  reads 秋田書店

#### Scenario: A 著作 found by title

- **WHEN** the owner searches part of the title of a 著作 that is not followed
- **THEN** that 著作 is offered, and can be chosen

#### Scenario: No 巻次, no request

- **WHEN** the owner chooses a 著作 and leaves the 巻次 empty
- **THEN** nothing is queued, and the form says the 巻次 is needed

#### Scenario: Refused when sent

- **WHEN** a queued request to make an add from the book is refused because
  another 体現形 now has its ISBN
- **THEN** the request is listed as needing attention, with the reason, and the
  add is still kept
