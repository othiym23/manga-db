# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A scanned ISBN can be matched to a volume already here

A lookup result for an ISBN that reads 「未登録」 or 「追加待ち」 SHALL offer
「登録済みの巻を探す」 beside its other actions. It SHALL search, by title, the
volumes on the device, listed, pending and owned, leaving out 同人誌 and
magazine issues. Volumes with no ISBN SHALL come first. Each volume SHALL show
its title and 巻次, its 版表示 when it isn't 通常版, its 出版社, its status, and
its ISBN or that it has none. Choosing a volume with no ISBN SHALL give it the
scanned ISBN, and the result SHALL then be that volume's, as if its ISBN had
been scanned, with 「カゴに入れる」 on a listed copy. It SHALL NOT make an add
or a copy. The app SHALL then offer 「元に戻す」, which takes the ISBN off
again. Closing the search without choosing SHALL change nothing.

The change SHALL show on the device at once and SHALL be sent through the
offline write queue. A refusal SHALL be listed as needing attention, naming the
volume and both ISBNs.

#### Scenario: Matched and put in the cart

- **WHEN** the owner scans an untracked ISBN, taps 「登録済みの巻を探す」,
  searches part of a title, chooses its 巻 4, which has no ISBN and a `want`
  copy, and taps 「カゴに入れる」 on the result
- **THEN** 巻 4 has the scanned ISBN, its copy is `in cart`, no add exists for
  the ISBN, and the owner never left the scan view

#### Scenario: Scanned again

- **WHEN** the owner scans the same ISBN again after matching it
- **THEN** the result is 巻 4's, not 「未登録」

#### Scenario: Matched offline

- **WHEN** the owner, offline, matches a scanned ISBN to a volume with no ISBN
  and puts it in the cart, and the network returns
- **THEN** the volume has the ISBN and its copy is `in cart` on the server, and
  no write is waiting

#### Scenario: Volumes without an ISBN first

- **WHEN** the search finds 巻 1 to 3 with ISBNs and 巻 4 without one
- **THEN** 巻 4 is listed first, marked as having no ISBN

#### Scenario: An owned volume matched

- **WHEN** the owner matches a scanned ISBN to a volume whose one copy is
  `shelved`
- **THEN** the result reads 「所蔵済み」, and the volume still has one copy

#### Scenario: A waiting add's ISBN matched

- **WHEN** the owner scans an ISBN whose add is waiting for the worker, and
  matches it to a volume with a `want` copy
- **THEN** the result is that copy's card, and once the write is sent the add no
  longer reads 「追加待ち」

#### Scenario: Undone

- **WHEN** the owner matches an ISBN to a volume with none, and taps
  「元に戻す」
- **THEN** the volume has no ISBN again, and scanning the ISBN reads 「未登録」

#### Scenario: Filled elsewhere first

- **WHEN** the owner, offline, matches an ISBN to a volume with none, and the
  worker gives that volume a different ISBN before the write is sent
- **THEN** the worker's ISBN is kept, and the write is listed as needing
  attention

### Requirement: Replacing an ISBN asks first

Before a volume's ISBN is replaced with a different one, from a scan or from the
editor, the app SHALL ask, showing the volume's title and 巻次, the ISBN it has
and the new one, and SHALL say that a different ISBN can be a different edition,
to be added as its own volume. Only on confirmation SHALL the ISBN change;
cancelling SHALL change nothing. After a replacement the app SHALL offer
「元に戻す」, which puts the earlier ISBN back. When another volume on the
device holds the new ISBN, the app SHALL say so, naming that volume, and SHALL
NOT offer the replacement.

#### Scenario: Corrected from a scan

- **WHEN** the owner scans an untracked ISBN, chooses a volume that has another
  ISBN, and confirms
- **THEN** both ISBNs were shown before the change, the volume has the scanned
  one, and the result is that volume's

#### Scenario: Cancelled

- **WHEN** the owner chooses a volume that has another ISBN, and cancels
- **THEN** the volume keeps its ISBN, nothing is queued, and the result still
  reads 「未登録」

#### Scenario: Another volume has it

- **WHEN** the owner types, in 巻 4's editor, the ISBN that 巻 5 holds, and
  saves
- **THEN** the app names 巻 5 as holding it, and neither volume changes

### Requirement: The editor changes a book's ISBN

A book copy's editor SHALL show its volume's ISBN in a field, empty when it has
none, that takes the forms the scan view's field takes: hyphens, full-width
digits and an ISBN-10. 保存 SHALL be refused, with the reason beside the field,
for a number that isn't a valid ISBN, for a 192 price code, and when an ISBN the
volume had is emptied. The change SHALL be to the volume, so every copy of it
shows it. It SHALL be sent through the write queue, online or offline, and only
if the volume still has the ISBN the editor showed. A 同人誌's editor and a
magazine issue's SHALL NOT have the field.

#### Scenario: An ISBN typed in

- **WHEN** the owner opens the editor of a `want` copy whose volume has no ISBN,
  types `4-08-882079-7`, and saves
- **THEN** the volume's ISBN is `9784088820798`, the card shows it, and scanning
  `9784088820798` shows the card

#### Scenario: A mistyped ISBN

- **WHEN** the owner types `9784088820790`, whose check digit is wrong, and taps
  保存
- **THEN** the editor stays open and says the number isn't valid, and nothing is
  queued

#### Scenario: Changed elsewhere

- **WHEN** the owner, offline, changes a volume's ISBN in its editor, and it is
  changed elsewhere before the write is sent
- **THEN** the ISBN set elsewhere is kept, and the write is listed as needing
  attention

#### Scenario: No field for a magazine issue

- **WHEN** the owner opens the editor of a `want` magazine issue
- **THEN** its 491 code is shown as text, and there is no ISBN field

## MODIFIED Requirements

### Requirement: A tap on a card opens its editor

A tap on a copy's card SHALL open that copy's editor. This applies to a book
copy's card on the shopping list, in 検索 and on a scan result, and to a 同人誌
copy's card on the market list and in 検索. The editor SHALL show the card's
title and identifiers as text, not as fields, except a book's ISBN (requirement
"The editor changes a book's ISBN"), and SHALL show each editable value as it
stands on the device. A tap on the card's cover or mark SHALL still open the
image full size. A tap on one of the card's buttons SHALL still do that button's
action and SHALL NOT open the editor. A scroll that begins on a card SHALL NOT
open it. Closing the editor without a change SHALL write nothing. The editor
SHALL work offline.

#### Scenario: A tap opens the editor

- **WHEN** the owner taps the title of a `want` copy's card on the shopping list
- **THEN** the copy's editor opens and shows its title, its status 買いたい and
  its メモ

#### Scenario: The cover still opens full size

- **WHEN** the owner taps the cover on a copy's card
- **THEN** the cover opens full size, and the editor does not open

#### Scenario: The cart button keeps its action

- **WHEN** the owner taps 「カゴに入れる」 on a card
- **THEN** the copy goes in the cart, and the editor does not open

#### Scenario: Closed without a change

- **WHEN** the owner opens a card's editor and closes it without changing
  anything
- **THEN** no write is queued

#### Scenario: The copy changes elsewhere while its editor is open

- **WHEN** a sync, while a copy's editor is open, shows that the copy was bought
  on another device
- **THEN** the editor stays open, its 保存 is disabled, and it says that the
  copy has changed and can't be saved
