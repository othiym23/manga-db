# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: Shopping and 新刊候補 are two sections of one app

The app at `/shop/` SHALL hold two top-level sections: 買い物 ("Shopping"),
which is every view the shop app had, and 新刊候補 ("New candidates"), the list
of discovered copies (spec `client/triage-page`). While the app view is shown,
the header SHALL always offer both sections, each reachable in one tap from any
view, with the current section marked as current for assistive technology.
Choosing 新刊候補 SHALL show its list; choosing 買い物 SHALL show the shopping
view last shown, or 買い物リスト if none was. The ☰ menu SHALL keep the
shopping views, the language entries and sign-out; choosing a shopping view from
it while 新刊候補 is shown SHALL switch to 買い物 and show that view. The
section switch SHALL NOT be shown on the sign-in views. The labels' final
wording follows the design audit (#335).

#### Scenario: Switching to 新刊候補

- **WHEN** the owner is signed in, the 会計 board is shown, and the owner
  chooses 新刊候補 in the header
- **THEN** the candidate list is shown, 新刊候補 is marked as the current
  section, and 買い物 is not

#### Scenario: Back to shopping where it was

- **WHEN** the owner switches from the 会計 board to 新刊候補 and then chooses
  買い物
- **THEN** the 会計 board is shown again, and 買い物 is marked as the current
  section

#### Scenario: A shopping view from the menu while on 新刊候補

- **WHEN** 新刊候補 is shown and the owner chooses 購入履歴 in the ☰ menu
- **THEN** the purchase list is shown, 買い物 is marked as the current section,
  and the menu is closed

#### Scenario: No switch before sign-in

- **WHEN** the app shows the sign-in or TOTP form
- **THEN** neither section's entry is shown

### Requirement: The app reopens on the section last shown

The app SHALL remember, on the device, which section it last showed, and SHALL
open on that section at the next launch. Opening `/shop/#triage` SHALL show
新刊候補, whatever was last shown. Opening `/shop/` on a device that has never
shown 新刊候補 SHALL show 買い物リスト, as before this change.

#### Scenario: The iPad reopens on 新刊候補

- **WHEN** the owner shows 新刊候補, closes the app and launches it again
- **THEN** 新刊候補 is shown

#### Scenario: The address names the section

- **WHEN** 買い物リスト was last shown and the app is opened at `/shop/#triage`
- **THEN** 新刊候補 is shown

#### Scenario: A first launch opens on the shopping list

- **WHEN** the app is opened at `/shop/` with no section remembered
- **THEN** 買い物リスト is shown

## MODIFIED Requirements

### Requirement: Offline write queue

Every write the app makes, except adds and 新刊候補's decisions (spec
`client/triage-page`, which are made online only), SHALL go through a queue
stored on the device. The queue SHALL survive closing the app and signing in
again. It SHALL be sent in the order written, whenever the app is opened or
returns to the foreground, after any successful request, and when the owner
asks. Each item SHALL be removed only after its own success. A serialization
failure (40001) SHALL be retried. A refusal that retrying cannot fix SHALL move
the item to a list of writes needing attention, with the reason, and SHALL NOT
be dropped. The app SHALL show how many writes are waiting.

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

#### Scenario: A 新刊候補 decision is not queued

- **WHEN** the owner marks a candidate `queued` in 新刊候補, online
- **THEN** the write is sent at once, and the count of waiting writes does not
  change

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

- **WHEN** the owner switches to 新刊候補
- **THEN** the floating scan button is not shown, and it is shown again when the
  owner switches back to 買い物リスト
