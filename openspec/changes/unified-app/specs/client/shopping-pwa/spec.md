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
list, as its own view) and 新刊候補 (the discovered copies, the adds and the
unlinked 出版社 names: spec `client/triage-page`; Gate 2), and the language
entries (requirement "Japanese first"), with the current view marked. There
SHALL be no bottom bar of buttons: 検索 and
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

### Requirement: Kept adds ask for the owner

The app SHALL show, beside the unsent count, how many adds are kept for a reason
other than "already tracked", plus the unlinked 出版社 names no kept add names
(requirement "Unlinked 出版社 names ask for the owner"), and the list of adds
SHALL show those adds first. The list of adds and the unlinked 出版社 names
SHALL be shown in 新刊候補, above its candidates (spec `client/triage-page`),
and not in 検索 (owner, Gate 2, 2026-12-21). Tapping the count SHALL show
新刊候補 at the unlinked 出版社 names when any is listed, else at the list of
adds. Both SHALL work with no network. Each add SHALL show what its record said
when the server has it (spec `catalog/volume-drafts`, "A kept add carries what
its record said"): the title with its volume, the creators and the 出版者, below
the add's own ISBN, title and note, which stay as the owner gave them. A record
title that repeats the owner's title SHALL NOT be shown twice. Each kept add
SHALL show its reason, the 出版社 it names when several matched, and, for a "not
found" add, the date of its next lookup. It SHALL show the processor's detail,
except when the add names several 出版社: then the detail SHALL NOT be shown. An
added add whose 体現形 awaits NDL SHALL say so.

For each kept add the owner SHALL be able to retry it, withdraw it unless it was
bought, and, when it names several 出版社, to choose one of them (spec
`catalog/volume-drafts`). The 出版社 to choose from SHALL be in a row of their
own under 「出版社を選ぶ」, and retrying and withdrawing in a separate row, not
drawn as choices. The owner SHALL also be able:

- for an add kept as "unknown publisher", to link the printed name it names to
  any 出版社 the app holds, in one tap, or to create a 出版社 for it with its
  native name, prefilled with the printed name, and its English name, both
  required;
- for an add kept as "ambiguous" for several 著作, no volume number, an
  unconfirmed 著作 or a spin-off subtitle, to choose a separate work;
- for an add kept as "ambiguous" for an edition marker, to choose a 著作 and
  file the add under its run of the marker's edition type: the card SHALL offer
  "add to the existing run" when the chosen 著作 has that run, and "start a new
  run" when it has none, with an optional 巻次;
- for an add with an ISBN beginning 9784 kept as "not found", or as "ambiguous"
  for several 著作, no volume number, an unconfirmed 著作, an unclear volume or
  several records, to make it from the book (requirement "A kept add is made
  from the book in the app").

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

#### Scenario: Printed name linked offline

- **WHEN** an add is kept as "unknown publisher" naming the variant
  「ＫＡＤＯＫＡＷＡ」, and the owner, with no network, links it to 角川書店 on
  the add's card, then returns to the app with a network
- **THEN** the server's variant is linked to 角川書店, no 出版社 is created, and
  the add is `queued`

#### Scenario: A 出版社 created for the printed name

- **WHEN** an add is kept as "unknown publisher" naming the variant 「新星社」,
  and the owner creates the 出版社 from the prefilled native name with the
  English name "Shinseisha"
- **THEN** the server has one 出版社 「新星社」, the variant is linked to it,
  and the add is `queued`

#### Scenario: An existing edition run offered

- **WHEN** an add is kept as "ambiguous" with detail "edition 新装版", and the
  owner chooses a 著作 that has a 新装版 run
- **THEN** the card offers to add it to the existing 新装版 run, and once chosen
  the server's add is `queued` with that 著作 and run

#### Scenario: A new edition run offered

- **WHEN** an add is kept as "ambiguous" with detail "edition 文庫版", and the
  owner chooses a 著作 with no 文庫版 run
- **THEN** the card offers to start a new 文庫版 run, not to add to an existing
  one

#### Scenario: A separate work from the app

- **WHEN** the owner chooses a separate work for an add kept as "ambiguous" with
  detail "several works"
- **THEN** the server's add is `queued` with a separate work chosen

#### Scenario: No making from the book for a non-Japanese ISBN

- **WHEN** an add whose ISBN begins 9798 is kept as "not found"
- **THEN** its card offers retry and withdraw, and does not offer to make it
  from the book

#### Scenario: A warning shown on the settled add

- **WHEN** an add is `added` and has a warning
- **THEN** its card shows the warning's text, offline from the snapshot, and the
  count of adds needing the owner is unchanged

#### Scenario: Awaiting NDL shown

- **WHEN** an add was made from the book and its 体現形 awaits NDL
- **THEN** the app shows the add as added, and says its volume awaits NDL

#### Scenario: The count opens 新刊候補

- **WHEN** the app is shown 390 px wide on 買い物リスト with every request
  failing, one add is kept as "not found", and the owner taps the count of adds
  needing the owner
- **THEN** 新刊候補 is shown at the list of adds, that add's retry and withdraw
  are offered, and 検索 lists no adds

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
