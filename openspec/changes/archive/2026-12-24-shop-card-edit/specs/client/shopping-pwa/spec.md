# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A tap on a card opens its editor

A tap on a copy's card SHALL open that copy's editor. This applies to a book
copy's card on the shopping list, in 検索 and on a scan result, and to a 同人誌
copy's card on the market list and in 検索. The editor SHALL show the card's
title and identifiers as text, not as fields, and SHALL show each editable value
as it stands on the device. A tap on the card's cover or mark SHALL still open
the image full size. A tap on one of the card's buttons SHALL still do that
button's action and SHALL NOT open the editor. A scroll that begins on a card
SHALL NOT open it. Closing the editor without a change SHALL write nothing. The
editor SHALL work offline.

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

### Requirement: The editor changes a copy's status

The editor SHALL offer 買いたい (`want`), 購入保留中 (`queued`) and 調査中
(`research`), and, for a book copy, 長期品切れ (`out of print`). Choosing one
SHALL set the copy to that status only if the copy still has the status the card
showed. The change SHALL show on the device at once and SHALL be sent through
the write queue, online or offline. A copy whose status changed elsewhere SHALL
be reported as needing attention, and SHALL NOT be changed.

#### Scenario: Queued to want

- **WHEN** the owner opens a `queued` copy's editor and chooses 買いたい
- **THEN** the copy's status is `want` on the device at once, and on the server
  once the write is sent

#### Scenario: Changed offline

- **WHEN** the owner, offline, changes a `want` copy to 購入保留中, and the
  network returns
- **THEN** the copy is `queued` on the server, and no write is waiting

#### Scenario: A status changed elsewhere

- **WHEN** the owner, offline, changes a `queued` copy to 買いたい, and the copy
  is set to `purchased` elsewhere before the write is sent
- **THEN** the copy stays `purchased`, and the write is listed as needing
  attention

#### Scenario: Out of print is for books

- **WHEN** the owner opens a 同人誌 copy's editor
- **THEN** 長期品切れ is not offered

### Requirement: Some statuses are shown but not changed in the editor

A copy that is `in cart`, `purchased`, or in any status other than `pending`,
`want`, `queued`, `research` and, for a book, `out of print`, SHALL show its
status in the editor without status choices. For a copy `in cart`, the editor
SHALL say that the copy must be taken out of the cart first, and SHALL offer
「カゴから出す」, which returns the copy to its status before the cart, as
「カゴの中 ✓」 on its card does, and leaves the editor open with the status
choices. The editor's other fields SHALL stay editable.

#### Scenario: A copy in the cart

- **WHEN** the owner opens the editor of a copy that is `in cart`
- **THEN** the editor shows カゴの中 with no status choices and says to take it
  out of the cart first, and its メモ can still be changed

#### Scenario: Out of the cart from the editor

- **WHEN** the owner opens the editor of a copy that was `queued` before it went
  in the cart, and taps 「カゴから出す」
- **THEN** the copy is `queued` again, and the editor stays open with the status
  choices

### Requirement: A discovered pending copy's status is a 新刊 decision

For a `pending` copy, the editor SHALL offer only 買いたい, 購入保留中 and
調査中: never 見送り, which stays in 新刊, nor 長期品切れ. For a `pending` copy
that discovery found, choosing a status SHALL record the same decision that
新刊 records for that choice. Afterwards 新刊 SHALL no longer list the copy,
online or offline. For a `pending` copy that was not discovered (one loaded from
Airtable), choosing a status SHALL change the status as for any other copy.

#### Scenario: Decided from a scan result

- **WHEN** the owner scans the ISBN of a discovered `pending` copy, opens its
  editor and chooses 購入保留中
- **THEN** the copy is `queued`, the decision is recorded as a 新刊 decision,
  and 新刊 no longer lists it

#### Scenario: A loaded pending copy

- **WHEN** the owner opens the editor of a `pending` copy loaded from Airtable
  and chooses 買いたい
- **THEN** the copy's status is `want`

### Requirement: The editor changes a copy's メモ

The editor SHALL show the copy's note (メモ) in a text field that can be changed
or cleared. Saving SHALL set the note only if it is still the text the editor
showed. The change SHALL show on the device at once and SHALL be sent through
the write queue, online or offline. A note changed elsewhere SHALL be reported
as needing attention, and SHALL NOT be overwritten. A card SHALL show its copy's
note in full when the note isn't empty.

#### Scenario: A note is added

- **WHEN** the owner opens a copy's editor, types 「初版帯付きを探す」 in メモ
  and saves
- **THEN** the copy's note is 「初版帯付きを探す」 on the server, and its card
  shows it

#### Scenario: A note is cleared

- **WHEN** the owner clears a copy's メモ and saves
- **THEN** the copy has no note, and its card shows none

#### Scenario: A note changed elsewhere

- **WHEN** the owner, offline, changes a copy's メモ, and the note is changed
  elsewhere before the write is sent
- **THEN** the note changed elsewhere is kept, and the write is listed as
  needing attention

### Requirement: The editor changes a 同人誌's 成人指定

A 同人誌 copy's editor SHALL offer the 同人誌's 成人指定, with the values that
the 同人誌 entry form offers. Choosing one SHALL set it only if the 同人誌 still
has the value the editor showed. The change SHALL be sent through the write
queue, online or offline, and SHALL clear the 同人誌's "unchecked" mark. The
cover's blur on every view SHALL follow the new value as soon as it is chosen. A
value changed elsewhere SHALL be reported as needing attention, and SHALL NOT be
overwritten.

#### Scenario: Marked adult

- **WHEN** the owner opens the editor of a 同人誌 copy whose 成人指定 is
  指定なし (shown as All ages), and chooses 成人向け（性） (shown as R-18)
- **THEN** the 同人誌's 成人指定 is 成人向け（性） and no longer unchecked, and
  its cover is blurred on the market list at once

### Requirement: A card that leaves its list says where it went

When an edit means a copy no longer belongs on the list on screen, its card
SHALL leave the list, and the app SHALL announce the new status and where the
copy can be found. For example, a 同人誌 set to 購入保留中 leaves the market
list.

#### Scenario: A 同人誌 set to queued leaves the market

- **WHEN** the owner, on the market list, sets a `want` 同人誌 copy to
  購入保留中
- **THEN** its card leaves the market list, and the app announces
  「購入保留中にしました（検索で表示されます）」
