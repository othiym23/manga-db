# Spec Delta: client/shopping-pwa

Written to the recommendations in the proposal's Gate 1 questions; the owner's
answers may change the retention window (Q1), whether refused purchases show
(Q2) and where the list sits (Q3).

## ADDED Requirements

### Requirement: Recent purchases are listed on the 会計 view

The 会計 view SHALL list the recorded purchases of the last 30 days, at most
200, newest first, under the board. Each row SHALL show the store's name, the
date and time on the store's clock, the printed total in the purchase's
currency, the tax and the discounts when they are not zero, and the purchase's
status (`in luggage` or `brought home`) in Japanese first. A row whose printed
total differs from the total derived from its lines (`total_differs`) SHALL
carry a warning. The list SHALL show the newest 10, with 「もっと見る」 for the
rest. The list SHALL only read: no row, and nothing in its detail, changes a
purchase.

#### Scenario: A recorded purchase appears

- **WHEN** the owner has recorded a purchase at a store, the app has synced, and
  the owner opens 会計
- **THEN** the list's first row shows that store, the purchase's local date and
  time, and its total in its currency, above any older purchase

#### Scenario: A total that does not match its lines

- **WHEN** a purchase's printed total differs from the sum of its lines
- **THEN** its row shows a warning, and its detail shows both totals

#### Scenario: Nothing recorded

- **WHEN** no purchase falls in the window
- **THEN** the list says so, and the board above it is unchanged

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
with no network. The 会計 view SHALL show when the snapshot was last synced.
Purchases older than the window SHALL NOT be kept on the device after a sync.

#### Scenario: Offline review

- **WHEN** the device is offline after a sync, and the owner opens 会計 and taps
  a purchase
- **THEN** the list and the purchase's lines show, with the time of the last
  sync

#### Scenario: Old purchases fall out

- **WHEN** a sync runs and a purchase is older than 30 days
- **THEN** the device no longer lists it

### Requirement: Purchases waiting to be sent are listed as queued

A purchase in the outbox SHALL be listed above the recorded ones, marked
「送信待ち」, with its store, time, currency and lines as the board recorded
them. It SHALL NOT appear twice: once the sync has been accepted and the
refreshed snapshot holds the purchase, only the recorded row SHALL remain. A
purchase queued offline SHALL show here at once.

#### Scenario: Recorded offline

- **WHEN** the owner, offline, records a purchase on the board
- **THEN** the list shows it as 「送信待ち」 with its store, time and lines

#### Scenario: Sent

- **WHEN** the outbox is sent and the snapshot refreshed
- **THEN** the purchase appears once, as a recorded row, and the 「送信待ち」
  row is gone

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
