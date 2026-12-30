# client/shopping-pwa: changes from delete-duplicate-copies

## ADDED Requirements

### Requirement: A duplicate is found from a card's editor

A book copy's editor SHALL offer 「重複を削除」. Tapping it SHALL ask the server
for the copy's duplicates (spec catalog/duplicate-copies). When there are some,
the app SHALL show the copy beside a duplicate, each with its cover,
title, 巻次,
版表示, ISBN, 出版社, status, メモ and, when it is on a 購入, the purchase's
date and store. When there are several duplicates, the owner SHALL choose one.
When there are none, the app SHALL say so and delete nothing. The check needs a
connection: offline, the button SHALL be disabled, with the reason. A 同人誌
copy's editor SHALL NOT offer it.

#### Scenario: A duplicate is shown

- **WHEN** a volume added by barcode has a `want` copy, the same volume without
  an ISBN has another, and the owner taps 「重複を削除」 in the first one's
  editor
- **THEN** the app shows both, side by side, with the ISBN on one and none on
  the other

#### Scenario: No duplicate

- **WHEN** the owner taps 「重複を削除」 for a copy that has no duplicate
- **THEN** the app says that none was found, and the copy is unchanged

#### Scenario: Offline

- **WHEN** the owner opens a card's editor offline
- **THEN** 「重複を削除」 is disabled, and the editor says it needs a connection

#### Scenario: Not for a 同人誌

- **WHEN** the owner opens a 同人誌 copy's editor
- **THEN** 「重複を削除」 is not offered

### Requirement: The owner confirms before a duplicate is deleted

The app SHALL mark which copy will be deleted and which will be kept. The copy
whose card was opened SHALL be the one to delete, unless only the other can be
deleted, and the owner SHALL be able to swap them when both can. When neither
can be, the app SHALL say why. It SHALL NOT offer to delete a copy that is
bought, owned or in the cart. When the two are under different 著作, the app
SHALL warn of it. When their ISBNs or 出版社 differ, the owner SHALL have to
choose the one printed on the book first.

Nothing SHALL be deleted until the owner taps 「削除する」. The deletion SHALL
then go through the write queue. The deleted copy's card SHALL leave every list
at once, and the kept copy's card SHALL stay. A deletion the server refuses
SHALL be listed as needing attention, with the reason, and the card SHALL come
back at the next sync.

#### Scenario: Confirmed

- **WHEN** the owner taps 「削除する」 with a duplicate shown
- **THEN** the copy marked for deletion leaves the shopping list, the other
  stays, and after the sync only the other is on the server

#### Scenario: Cancelled

- **WHEN** the owner closes the sheet without tapping 「削除する」
- **THEN** no write is queued, and both copies are unchanged

#### Scenario: Swapped

- **WHEN** both copies are `want`, and the owner swaps them and confirms
- **THEN** the copy whose card was opened stays, and the other is deleted

#### Scenario: The other copy is bought

- **WHEN** the owner opens a `want` copy's editor, and its duplicate is
  `purchased`
- **THEN** the `want` copy is the one to delete, and the app offers no swap

#### Scenario: Two ISBNs

- **WHEN** the two copies' ISBNs differ
- **THEN** 「削除する」 is disabled until the owner chooses one of them

#### Scenario: Refused by the server

- **WHEN** the copy to delete was bought on another device after the check, and
  the owner confirms
- **THEN** the copy is not deleted, the write is listed as needing attention,
  and the next sync shows the copy as the server has it
