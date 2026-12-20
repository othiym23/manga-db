# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: Sync repeats while an add waits for the worker

While the app is shown and visible, and at least one add the server has is
waiting for the processor (処理待ち), the app SHALL sync again by itself every
30 seconds, in the same way as 同期. It SHALL stop when no add waits, when the
app is hidden, or when the app leaves its signed-in view. It SHALL start again
on the next sync that finds an add waiting.

#### Scenario: Answer shown without 同期

- **WHEN** an add has been sent and reads 処理待ち, the server then keeps it as
  "not found", and 30 seconds pass with the app visible
- **THEN** the add reads 要確認 with reason 該当なし, and the owner tapped
  nothing

#### Scenario: Nothing waits, nothing repeats

- **WHEN** no add reads 処理待ち and 60 seconds pass with the app visible
- **THEN** the app sends no request in that time

#### Scenario: Hidden, no repeat

- **WHEN** an add reads 処理待ち and the app is hidden for 60 seconds
- **THEN** the app sends no request in that time

### Requirement: Pull down to sync

Pulling the page down from its top, past a threshold, and letting go SHALL run
the same sync as 同期. While pulling, an indicator SHALL show at the top saying
whether letting go will sync. The gesture SHALL do nothing while the scan view
is shown, while a dialog is open, or when the page is not scrolled to its top.

A sync the owner starts, by letting go past the threshold or by tapping 同期,
SHALL show its progress in that indicator: a spinner and 「同期中…」
("Syncing…") until the sync ends, then 「同期しました」 ("Synced") for about a
second, after which the indicator closes. A sync that fails, offline or with an
error, SHALL show that it failed in place of 「同期しました」, and then close.
The indicator is announced to assistive technology, so its text SHALL be written
only when its state changes (pull, release, syncing, done or failed). The
spinner SHALL NOT turn when the system asks for reduced motion. Syncs the app
starts by itself SHALL show no indicator.

#### Scenario: Pulled on the list

- **WHEN** an add is unsent after a failed send, and the owner pulls the list
  down past the threshold and lets go, with a network
- **THEN** the add is sent, and the app shows no unsent adds

#### Scenario: Not on the scan view

- **WHEN** an add is unsent after a failed send, and the owner makes the same
  pull on the scan view
- **THEN** nothing is sent, and the app still shows one unsent add

#### Scenario: Feedback after a pull

- **WHEN** the owner pulls the list down past the threshold and lets go, with a
  network
- **THEN** the indicator
  reads 「引っぱって同期」, 「離して同期」, 「同期中…」 and
  「同期しました」, each written once and in that order, and then closes

#### Scenario: Feedback after 同期

- **WHEN** the owner taps 同期 with a network
- **THEN** the indicator reads 「同期中…」 then 「同期しました」, and then
  closes

#### Scenario: A failed sync

- **WHEN** the owner taps 同期 and the server does not answer
- **THEN** the indicator
  reads 「同期中…」 then 「同期できませんでした（オフライン）」, and then
  closes, and the last sync's time is unchanged

### Requirement: The last sync's time is shown

The outbox row SHALL show the local time of the last sync that reached the
server, as 「最終同期 07:47」 ("Last sync 07:47"), with the date before the time
when it was not today. The time SHALL be kept on the device, so after a reload,
or offline, the row still shows when the app last reached the server. It SHALL
stay on one line at a viewport 320 px wide.

#### Scenario: The last sync's time shown and kept across a reload

- **WHEN** a sync reaches the server, and the app is then reloaded with no
  answer from the server
- **THEN** the row shows 「最終同期」 with the time of that sync, both before
  and after the reload

#### Scenario: A last sync before today

- **WHEN** the last sync that reached the server was yesterday at 07:47
- **THEN** the row shows 「最終同期」 with yesterday's month and day, then 07:47

### Requirement: The outbox row fits a phone

The row above every view that
shows 送信待ち, 未送信の追加, 要確認の追加, 最終同期 and 同期
SHALL keep each label on one line with its count or time, and SHALL show 同期 on
one line, at a viewport 320 px wide; it MAY wrap between its items.

#### Scenario: Outbox row at 320 px

- **WHEN** the app is shown 320 px wide with a kept add
- **THEN** each of the row's labels is on one line with its count, and 同期 is
  on one line

### Requirement: Buttons share one size; statuses are labels

Buttons that share a row SHALL have the same height, padding and corner radius,
across the app. Filter chips are excluded: they wrap so that long terms are not
cut off, so a chip can be taller than its neighbours. A copy's status shown on a
card SHALL read as text, with no border or background of its own, so that it
does not look like a button.

#### Scenario: A card's status and its cart button

- **WHEN** the scan result shows a card for a `want` copy
- **THEN** its status 買いたい has no border and no background, and
  「カゴに入れる」 is a button

#### Scenario: One height per row

- **WHEN** the header, the outbox row, the ISBN row of the scan view and a kept
  add's rows are shown
- **THEN** the buttons within each row all have the same height

### Requirement: An add's cover, when shown, is never stored

The app MAY show a cover image on an add's card. If it does, the image SHALL be
loaded only while the app is online, straight from its source by the add's ISBN,
and SHALL NOT be stored by the app (neither precached nor kept by the service
worker). The card SHALL keep the same layout whether or not the image loads, and
SHALL show no image when it fails or is a placeholder.

#### Scenario: No cover offline

- **WHEN** an add with an ISBN is listed while the app is offline
- **THEN** no image request is made, and the card has no image

#### Scenario: A placeholder is no cover

- **WHEN** the cover source answers an add's ISBN with a 1 × 1 placeholder
- **THEN** the card shows no image, and its height is the same as with a cover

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
names several 出版社: then the detail SHALL NOT be shown.

For each kept add the owner SHALL be able to retry it, withdraw it unless it was
bought, and, when it names several 出版社, to choose one of them (spec
`catalog/volume-drafts`). The 出版社 to choose from SHALL be in a row of their
own under 「出版社を選ぶ」, and retrying and withdrawing in a separate row, not
drawn as choices. These writes SHALL go through the offline write queue, and the
add SHALL show the owner's action until the server's state replaces it.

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

### Requirement: Scan a barcode

The app SHALL read an ISBN from the camera, accepting EAN-13 codes starting 978
or 979, and SHALL ignore codes starting 192 or 491. When only a 192 code is
read, it SHALL show 「上段のバーコードをスキャンしてください」. The ISBN SHALL
also be typeable. The result SHALL say whether the volume is owned, on a list
(with its status), waiting to be added, or not tracked: from the API when
online, from the cached data when offline. For a volume not tracked, the app
SHALL offer to add it. For an owned volume, it SHALL offer to put another copy
in the cart, behind a confirmation (requirement "An owned volume can be put in
the cart again"). A listed copy's result SHALL be its card, as the lists show
it, with 「カゴに入れる」 (#268): one card per listed copy of the volume. The
result SHALL show its ISBN once: in the card, when a card follows.

The camera SHALL be on only while the scan view is shown: leaving the scan view
SHALL release the camera at once, and opening the scan view again SHALL ask for
it again, which may show the system's permission prompt (#332; this replaces
#277's one request per launch). The ISBN field SHALL start as `9784` with the
caret after it, SHALL be back at `9784` after each lookup, and SHALL have a
clear button (×) that empties it, so a 979 ISBN or a magazine code can be typed
whole (#279).

#### Scenario: Wanted volume scanned online

- **WHEN** the owner scans the ISBN of a 体現形 with a `want` copy, online
- **THEN** the app reports it as on the want list

#### Scenario: Owned volume checked offline

- **WHEN** the owner types the ISBN of a 体現形 with a `shelved` copy, with no
  network
- **THEN** the app reports it as owned, from the cached data

#### Scenario: Price barcode

- **WHEN** only a code starting 192 is read
- **THEN** the app shows 「上段のバーコードをスキャンしてください」 and reports
  no volume

#### Scenario: Untracked volume

- **WHEN** the owner scans an ISBN that no 体現形 or add has
- **THEN** the app reports it as not tracked and offers to add it

#### Scenario: Wanted volume put in the cart from a scan

- **WHEN** the owner scans the ISBN of a 体現形 with a `want` copy and taps
  「カゴに入れる」 on the result
- **THEN** the copy is `in cart`, and the result and the list both show
  「カゴの中 ✓」

#### Scenario: Camera asked for once

- **WHEN** the owner opens the scan view, goes to another view, and opens the
  scan view again
- **THEN** the camera is asked for once for each opening of the scan view, and
  is released (its tracks have ended) as soon as the other view is shown

#### Scenario: One ISBN on a scan result

- **WHEN** the owner scans the ISBN of a 体現形 with a `want` copy
- **THEN** the result shows the ISBN once, in the copy's card

#### Scenario: ISBN field ready for the next ISBN

- **WHEN** the owner opens the scan view and types an ISBN after the `9784`
  already in the field
- **THEN** the result is shown, and the field reads `9784` again with the caret
  after it; the clear button empties it

#### Scenario: Owned volume scanned

- **WHEN** the owner scans the ISBN of a 体現形 with a `shelved` copy
- **THEN** the result reports it as owned, with 「カゴに入れる」, which asks for
  confirmation before anything goes on the board

### Requirement: Japanese first

The app's labels SHALL be Japanese, using the glossary's terms where it has
them, with English available on the same screen. In either language, an add's
state SHALL NOT share its label with a copy status.

#### Scenario: Language toggle

- **WHEN** the owner switches the language to English
- **THEN** the bottom bar's labels スキャン, 検索 and 会計 are shown in English

#### Scenario: An add waiting for the worker, in English

- **WHEN** the language is English and a sent add waits for the processor
- **THEN** the add reads "Waiting for lookup", and its status choice reads
  "Want", "Queued" and "Research"
