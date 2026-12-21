# Spec Delta: client/shopping-pwa

Gate 1 approved 2026-12-20; the owner's answers are in the proposal.

## ADDED Requirements

### Requirement: A header menu reaches the purchase list

The shop app's header SHALL have a menu button (a kebab or burger). Its menu
SHALL hold the app's views, 買い物リスト, 検索, 会計 and 購入履歴 (the purchase
list, as its own view), and the language entries (requirement "Japanese first"),
with the current view marked. There SHALL be no bottom bar of
buttons: 検索 and 会計 are reached from the menu, and scanning from a floating
button (requirement "Scanning starts from a floating button"; owner, Gate 4,
2026-12-20). The menu SHALL close when an entry is chosen or the view changes.

#### Scenario: Opening the list

- **WHEN** the owner opens the menu and chooses the purchase list
- **THEN** the purchase list view is shown and the menu is closed

#### Scenario: Views from the menu

- **WHEN** the app is signed in and the owner opens the menu
- **THEN** it holds 買い物リスト, 検索, 会計 and 購入履歴, the shown view's
  entry is marked as current, choosing 検索 or 会計 shows that view, and there
  is no bottom bar

### Requirement: Scanning starts from a floating button

While the app view is shown, a round floating button with a barcode icon SHALL
sit at the bottom right, at least 56 CSS pixels across, clear of the device's
home indicator, labelled スキャン ("Scan") for assistive technology. Tapping it
SHALL open the scan view to look a volume up, as the bottom bar's スキャン did.
It SHALL float on its own layer above the views, fixed to the viewport, and MAY
cover content beneath it while the page scrolls; every view SHALL leave room
below its last control (the button's size, its margin and the safe area) so that
control can always be scrolled clear of it (owner, Gate 4, 2026-12-20). It SHALL
be shown on the 会計 board, and SHALL NOT be shown on the sign-in views or on
the scan view.

#### Scenario: Scan from the floating button

- **WHEN** the owner taps the floating scan button on the list
- **THEN** the scan view is shown, the camera is asked for, and the button is
  hidden while the scan view shows

#### Scenario: Clear of the content's end

- **WHEN** the app is shown 320 CSS pixels wide and scrolled to its end, on the
  list and on the 会計 board
- **THEN** the floating button is at least 56 px across and inside the viewport,
  it covers no card, and neither the board's last control nor the page's last
  line intersects it

### Requirement: Recorded purchases are listed on their own view

The purchase list view SHALL list every recorded purchase on the device, newest
first, with no age limit. Each row SHALL show the store's name, the date and
time on the store's clock, the printed total in the purchase's currency, the tax
and the discounts when they are not zero, and the purchase's status
(`in luggage` or `brought home`) in Japanese first. The tax SHALL be labelled
「消費税」 ("Tax"), here and in the detail. Every row SHALL be laid out alike
(owner, Gate 4): the store (with a queued, sent or refused row's mark), then one
line with the date and time and the total, then one line with the tax, the
discounts and the status, where a value left out leaves no gap. Each of those
two lines SHALL stay one line. The status SHALL never be shortened, since
「持ち帰り中」 and 「持ち帰り済み」 differ only at the end; when the second line
has no room, the tax or the discounts MAY be shortened with an ellipsis instead,
with their full text kept in a title. A row whose printed total differs from the
total derived from its lines (`total_differs`) SHALL carry a warning. The list
SHALL only read: no row, and nothing in its detail, changes a purchase.

#### Scenario: A recorded purchase appears

- **WHEN** the owner has recorded a purchase at a store, the app has synced, and
  the owner opens the purchase list
- **THEN** the list's first row shows that store, the purchase's local date and
  time, and its total in its currency, above any older purchase

#### Scenario: Every row laid out alike

- **WHEN** the list holds purchases with four-digit tax and discount amounts and
  either status, one with only a status, and queued ones with a mark, shown 320
  or 390 CSS pixels wide, in either language
- **THEN** on each row the date and time and the total share one line, and the
  tax, the discount and the status share the next one, each line one line high
- **AND** the status is shown whole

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
shown as unpriced, not as zero. A line whose title is not known (an ISBN-only
line not yet looked up) SHALL show 「-」 as its title, and its ISBN once. An
open purchase's lines SHALL be set off from the list (a background of their own,
in both themes), so it is clear where they end. A tap on a row SHALL open it
even when the list is redrawn at that moment (a sync).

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

#### Scenario: A line with no title

- **WHEN** a purchase holds an ISBN-only line whose title is not known
- **THEN** its line's title reads 「-」, and its ISBN is shown once, on its own
  line

#### Scenario: An open purchase set off

- **WHEN** the owner opens a purchase
- **THEN** its lines are drawn on a background unlike the list's, in the light
  and the dark theme

#### Scenario: A tap during a sync

- **WHEN** the owner taps a row while the list is being redrawn by a sync
- **THEN** the row opens, shows its lines, and stays open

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

## MODIFIED Requirements

### Requirement: Japanese first

The app's labels SHALL be Japanese, using the glossary's terms where it has
them, with English available on the same screen. In either language, an add's
state SHALL NOT share its label with a copy status. The language SHALL be chosen
from two entries of the header menu, 「日本語」 and "English", each always
written in its own language, with the active one marked as current and
highlighted; choosing one SHALL switch the app to it and close the menu (owner,
Gate 4, 2026-12-20: this replaces the language toggle).

#### Scenario: Language toggle

- **WHEN** the owner chooses "English" in the menu
- **THEN** the menu's 検索 and 会計 and the scan button's label are shown in
  English, "English" is marked current, and 「日本語」 still reads 「日本語」

#### Scenario: Back to Japanese

- **WHEN** the language is English and the owner chooses 「日本語」 in the menu
- **THEN** the labels are Japanese again, 「日本語」 is marked current, and the
  menu is closed

#### Scenario: An add waiting for the worker, in English

- **WHEN** the language is English and a sent add waits for the processor
- **THEN** the add reads "Waiting for lookup", and its status choice reads
  "Want", "Queued" and "Research"
