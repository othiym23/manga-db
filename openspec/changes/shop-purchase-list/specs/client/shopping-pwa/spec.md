# Spec Delta: client/shopping-pwa

Gate 1 approved 2026-12-20; the owner's answers are in the proposal.

## ADDED Requirements

### Requirement: A header menu reaches the purchase list

The shop app's header SHALL have a menu button (a kebab or burger). Its menu
SHALL have an entry that opens the purchase list as its own view, and the bottom
bar SHALL keep its three buttons (スキャン, 検索, 会計). The menu SHALL close
when an entry is chosen or the view changes.

#### Scenario: Opening the list

- **WHEN** the owner opens the menu and chooses the purchase list
- **THEN** the purchase list view is shown and the menu is closed

#### Scenario: Bottom bar unchanged

- **WHEN** the app is signed in
- **THEN** the bottom bar has three buttons, and no button for the list

### Requirement: Recorded purchases are listed on their own view

The purchase list view SHALL list every recorded purchase on the device, newest
first, with no age limit. Each row SHALL show the store's name, the date and
time on the store's clock, the printed total in the purchase's currency, the tax
and the discounts when they are not zero, and the purchase's status
(`in luggage` or `brought home`) in Japanese first. A row whose printed total
differs from the total derived from its lines (`total_differs`) SHALL carry a
warning. The list SHALL only read: no row, and nothing in its detail, changes a
purchase.

#### Scenario: A recorded purchase appears

- **WHEN** the owner has recorded a purchase at a store, the app has synced, and
  the owner opens the purchase list
- **THEN** the list's first row shows that store, the purchase's local date and
  time, and its total in its currency, above any older purchase

#### Scenario: A total that does not match its lines

- **WHEN** a purchase's printed total differs from the sum of its lines
- **THEN** its row shows a warning, and its detail shows both totals

#### Scenario: Old purchases stay

- **WHEN** a purchase was loaded from Airtable and is years old
- **THEN** it is in the list, below newer ones

#### Scenario: Nothing recorded

- **WHEN** no purchase is recorded or queued
- **THEN** the list says so

### Requirement: A purchase's lines are shown on tap

Tapping a purchase's row SHALL show its lines in receipt order. Each line SHALL
show its title (a copy's work, 巻次 and publisher, or the label of a line not in
the catalogue), its price, and its discount when it has one. A line that is a
copy SHALL also show the copy's ISBN, its status now, and the status it had when
the purchase was recorded, when that was captured. A line with no price SHALL be
shown as unpriced, not as zero.

#### Scenario: A copy line

- **WHEN** the owner taps a purchase holding a bought 巻 of a followed series
- **THEN** the line shows its title and 巻次, its price, its ISBN, the copy's
  status now, and the status it had before purchase (such as `want`)

#### Scenario: A line not in the catalogue

- **WHEN** a purchase holds a bag as an uncatalogued line
- **THEN** its line shows the bag's label and price, and no ISBN

#### Scenario: A discounted line

- **WHEN** a line has a discount
- **THEN** the line shows the discount's amount beside its price

### Requirement: The purchase list works offline from the snapshot

The purchases and their lines SHALL be fetched with the snapshot and replaced
with it, in the same transaction, so the list and each row's lines are readable
with no network. The purchase list view SHALL show when the snapshot was last
synced.

#### Scenario: Offline review

- **WHEN** the device is offline after a sync, and the owner opens the purchase
  list and taps a purchase
- **THEN** the list and the purchase's lines show, with the time of the last
  sync

### Requirement: Purchases waiting to be sent are listed as queued

A purchase in the outbox SHALL be listed above the recorded ones, marked
「送信待ち」, with its store, time, currency and lines as the board recorded
them. It SHALL NOT appear twice: once the sync has been accepted and the
refreshed snapshot holds the purchase, only the recorded row SHALL remain. A
purchase queued offline SHALL show here at once. A purchase the server has
accepted, and that the snapshot does not yet hold (the refresh after the send
failed), SHALL stay listed once, marked 「同期待ち」, until a refreshed snapshot
holds it.

#### Scenario: Recorded offline

- **WHEN** the owner, offline, records a purchase on the board
- **THEN** the list shows it as 「送信待ち」 with its store, time and lines, and
  its 持ち帰り status (「持ち帰り中」 or 「持ち帰り済み」) beside the mark

#### Scenario: Sent

- **WHEN** the outbox is sent and the snapshot refreshed
- **THEN** the purchase appears once, as a recorded row, and the 「送信待ち」
  row is gone

#### Scenario: Sent, not yet refreshed

- **WHEN** the outbox is sent, and the snapshot refresh after it fails
- **THEN** the purchase is listed once, marked 「同期待ち」; after the next
  successful sync it appears once, as a recorded row

### Requirement: A refused purchase is shown in the list

A purchase the server refused SHALL be listed in the purchase list, marked
「要確認」, above the queued and recorded rows, with 「ボードに戻す」 as in the
attention list. Dismissing it in the attention list SHALL remove it here.

#### Scenario: Refused

- **WHEN** a queued purchase is refused for a reason a retry can't fix
- **THEN** the list shows it as 「要確認」, and the attention list shows it too

#### Scenario: Dismissed

- **WHEN** the owner dismisses it in the attention list
- **THEN** the list no longer shows it
