# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: The app reopens on 新刊候補 when it was shown last

The app SHALL remember, on the device, whether 新刊候補 was the view last shown,
and if so SHALL open on 新刊候補 at the next launch. Otherwise it SHALL open on
買い物リスト, as before this change. Opening `/shop/#triage` SHALL show
新刊候補, whatever was last shown.

#### Scenario: The iPad reopens on 新刊候補

- **WHEN** the owner shows 新刊候補, closes the app and launches it again
- **THEN** 新刊候補 is shown

#### Scenario: The address names 新刊候補

- **WHEN** 買い物リスト was last shown and the app is opened at `/shop/#triage`
- **THEN** 新刊候補 is shown

#### Scenario: Otherwise the app opens on the shopping list

- **WHEN** the 会計 board was last shown and the app is opened at `/shop/`
- **THEN** 買い物リスト is shown

## MODIFIED Requirements

### Requirement: A header menu reaches the purchase list

The shop app's header SHALL have a menu button (a kebab or burger). Its menu
SHALL hold the app's views, 買い物リスト, 検索, 会計, 購入履歴 (the purchase
list, as its own view) and 新刊候補 (the list of discovered copies, spec
`client/triage-page`), and the language entries (requirement "Japanese first"),
with the current view marked. There SHALL be no bottom bar of buttons: 検索 and
会計 are reached from the menu, and scanning from a floating button (requirement
"Scanning starts from a floating button"; owner, Gate 4, 2026-12-20). There
SHALL be no other navigation between shopping and 新刊候補
(owner, Gate 1, 2026-12-21). Choosing 新刊候補 SHALL show its list; choosing a
shopping view while 新刊候補 is shown SHALL show that view. The menu SHALL close
when an entry is chosen or the view changes.

#### Scenario: Opening the list

- **WHEN** the owner opens the menu and chooses the purchase list
- **THEN** the purchase list view is shown and the menu is closed

#### Scenario: Views from the menu

- **WHEN** the app is signed in and the owner opens the menu
- **THEN** it holds 買い物リスト, 検索, 会計, 購入履歴 and 新刊候補, the shown
  view's entry is marked as current, choosing 検索 or 会計 shows that view, and
  there is no bottom bar

#### Scenario: 新刊候補 from the menu

- **WHEN** the 会計 board is shown and the owner chooses 新刊候補 in the menu
- **THEN** the candidate list is shown, 新刊候補 is marked as current, and the
  menu is closed

#### Scenario: Back to shopping from the menu

- **WHEN** 新刊候補 is shown and the owner chooses 買い物リスト in the menu
- **THEN** the shopping list is shown, 買い物リスト is marked as current, and
  the menu is closed

### Requirement: Offline write queue

Every write the app makes, except adds, SHALL go through a queue stored on the
device. 新刊候補's decisions (spec `client/triage-page`, requirement "A
candidate can be kept or dismissed") SHALL go through it like every other write.
The queue SHALL survive closing the app and signing in again. It SHALL be sent
in the order written, whenever the app is opened or returns to the foreground,
after any successful request, and when the owner asks. Each item SHALL be
removed only after its own success. A serialization failure (40001) SHALL be
retried. A refusal that retrying cannot fix SHALL move the item to a list of
writes needing attention, with the reason, and SHALL NOT be dropped. The app
SHALL show how many writes are waiting.

#### Scenario: Queue survives a relaunch

- **WHEN** the owner puts two copies in the cart offline, closes the app, and
  opens it again online
- **THEN** both copies are `in cart`, and no write is waiting

#### Scenario: Partial failure keeps the rest

- **WHEN** three writes are queued and the network fails after the first is sent
- **THEN** the first is not sent again, and the other two stay queued in order

#### Scenario: Serialization failure retried

- **WHEN** a queued write fails with SQLSTATE `40001` and then succeeds
- **THEN** the write takes effect once, and leaves the queue

#### Scenario: Refused write kept for attention

- **WHEN** the API refuses a queued write with a data error
- **THEN** the write leaves the queue, and is listed as needing attention with
  the reason

#### Scenario: A 新刊候補 decision made offline is queued

- **WHEN** 新刊候補 lists a candidate, every request then fails, and the owner
  marks the candidate `queued`
- **THEN** the candidate leaves the list, one more write is waiting, and once
  requests succeed again the copy is `queued` and no write is waiting

### Requirement: Scanning starts from a floating button

While the app view is shown, a round floating button with a barcode icon SHALL
sit at the bottom right, at least 56 CSS pixels across, clear of the device's
home indicator, labelled スキャン ("Scan") for assistive technology. Tapping it
SHALL open the scan view to look a volume up, as the bottom bar's スキャン did.
It SHALL float on its own layer above the views, fixed to the viewport, and MAY
cover content beneath it while the page scrolls; every view SHALL leave room
below its last control (the button's size, its margin and the safe area) so that
control can always be scrolled clear of it (owner, Gate 4, 2026-12-20). It SHALL
be shown on the 会計 board, and SHALL NOT be shown on the sign-in views, on the
scan view, or while 新刊候補 is shown.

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

#### Scenario: Hidden on 新刊候補

- **WHEN** the owner chooses 新刊候補 in the menu
- **THEN** the floating scan button is not shown, and it is shown again when the
  owner chooses 買い物リスト
