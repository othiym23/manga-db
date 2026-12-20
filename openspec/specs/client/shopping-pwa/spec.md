# client/shopping-pwa Specification

## Purpose

An installable app on the tailnet that the signed-in owner uses in shops, online
or offline: it lists wanted volumes in shelf order, filters them by store
section, browses doujinshi circles, records what goes in the cart and what was
bought, scans and searches, and queues untracked volumes to be added (ADR-003
§3).

## Requirements

### Requirement: Sign-in, then offline launch

The app SHALL ask for the owner's password and then a TOTP code, and SHALL show
collection data only once the session is at `aal2`. After one online session,
the app SHALL open and show its cached lists with no network. After a new
version is deployed, the app SHALL run one version: the first launch online, or
return to the foreground, that finds the new version SHALL reload into it, so
its page and its scripts are the same version (D17).

#### Scenario: Password alone shows nothing

- **WHEN** the owner signs in with the password and does not enter a TOTP code
- **THEN** the app asks for the code and shows no copies

#### Scenario: Launch with no network

- **WHEN** the app has been used online at `aal2`, and is then opened with every
  request failing
- **THEN** it shows the cached want list, and says it is offline

#### Scenario: One version after an update

- **WHEN** a new version is deployed while the app holds the old one, and the
  app is launched online, or brought back to the foreground with no new launch
- **THEN** it reloads into the new version, whose page and scripts are both new

### Requirement: Presets per kind of shopping

The app SHALL offer three presets, each listing the copies with the statuses
below, plus copies `in cart`:

- **want list:** `want`, grouped by 出版社, then シリーズ (shown as レーベル),
  then 著作, in 巻次 order;
- **used bookstore:** `want`, `queued` and `research`, grouped by 出版社, then
  著作, in 巻次 order;
- **market:** `want` and `out of print`, and the wanted 同人誌 copies grouped by
  サークル.

No preset SHALL list a copy that is `proxy request` or `ordered`.

#### Scenario: Committed copies never listed

- **WHEN** one copy is `want`, one is `proxy request` and one is `ordered`
- **THEN** every preset lists the `want` copy, and none lists the other two

#### Scenario: Want list in shelf order

- **WHEN** wanted copies belong to two 出版社, and one 出版社's copies are in
  two シリーズ
- **THEN** the want list groups them by 出版社, then by シリーズ, with each
  著作's copies in 巻次 order

#### Scenario: Out of print only at the market

- **WHEN** a copy is `out of print`
- **THEN** the market preset lists it, and the want list and used bookstore
  presets do not

#### Scenario: Queued at the used bookstore

- **WHEN** a copy is `queued`
- **THEN** the used bookstore preset lists it, and the want list does not

#### Scenario: Wanted doujinshi at the market

- **WHEN** a 同人誌 has a `want` copy
- **THEN** the market preset lists it under its サークル, and the want list does
  not

### Requirement: Browse circles

The app SHALL find サークル by name, reading or romanized name (spec
catalog/doujinshi, the lookup), and SHALL list a chosen サークル's 同人誌, each
shown as owned, wanted (with its status) or neither. Where a placement is
recorded for the サークル at an event, the app SHALL show its 参加日 and
配置場所. Browsing SHALL work offline from the cached data.

#### Scenario: A circle's books

- **WHEN** the owner searches a サークル's romanized name, and it has one
  `shelved` 同人誌 and one `want` 同人誌
- **THEN** the app lists both, one as owned and one as wanted

#### Scenario: Placement shown

- **WHEN** the chosen サークル has a placement at コミックマーケット 109 on
  2026-12-30 at `め-01a`
- **THEN** the app shows that day and 配置場所

#### Scenario: Circles offline

- **WHEN** the owner searches a cached サークル with no network
- **THEN** the app lists its 同人誌 from the cached data

### Requirement: Store filter layer

Over any preset, the owner SHALL be able to choose a 小売店 section, and the
list SHALL then show only the copies that section matches (spec
catalog/store-layout). For a store with no recorded layout, the owner SHALL be
able to filter by any chosen classification terms, 出版社 and シリーズ instead.
Clearing the filter SHALL restore the preset's full list.

#### Scenario: A reference store's section

- **WHEN** the owner chooses a section of 書泉ブックタワー that lists 百合,
  while wanted copies of a 百合 著作 and of a 少年 著作 are on the want list
- **THEN** only the 百合 著作's copies are shown

#### Scenario: An ad-hoc filter for an unknown store

- **WHEN** the owner, with no store chosen, filters the used bookstore preset by
  対象利用者 青年 and one 出版社
- **THEN** only copies with that effective term and that 出版社 are shown

#### Scenario: Clearing the filter

- **WHEN** the owner clears the store filter
- **THEN** the preset's full list is shown again

### Requirement: Cards show every value in full

Each card for a 体現形 copy SHALL show the 著作 title, 巻次, 版表示, 出版社,
シリーズ (as レーベル) and the ISBN when it has one; each card for a 同人誌 copy
SHALL show its title, サークル and event. No value SHALL be truncated or elided
at any screen width; the ISBN MAY be hyphenated. When the 体現形 has a
main 書影, the card SHALL show it small on the left; when it has an effective
mark (結合商標), the card SHALL show it small on the right. Tapping either SHALL
show it full size. A missing image SHALL leave its place empty, with no
placeholder.

#### Scenario: ISBN whole on a narrow screen

- **WHEN** a card with a long title is shown 320 CSS pixels wide
- **THEN** the card's text contains all 13 digits of the ISBN, and no element on
  it is clipped or ends in an ellipsis

#### Scenario: Cover and mark

- **WHEN** a copy's 体現形 has a main 書影 and its シリーズ has a mark
- **THEN** the card shows the cover on its left and the mark on its right, and
  tapping the cover shows it full size

#### Scenario: No cover

- **WHEN** a copy's 体現形 has no 書影
- **THEN** the card shows no image or placeholder on its left

### Requirement: Image saving is shown

While the app saves covers and marks to the device for offline use, the header
SHALL show a status line beside the offline badge with how many of the listed
images are saved and a progress bar. N is every listed image, those already
saved included, and the count SHALL rise as each image is stored. When all are
saved, the line SHALL say so for a few seconds, then hide. When storage runs
out, or some images could not be downloaded, the line SHALL say how many were
saved until the next refresh. When no image needed saving, nothing SHALL be
shown (#259).

#### Scenario: Progress while saving

- **WHEN** a refresh lists 840 images, 120 of them already saved
- **THEN** the header shows 「画像を保存中 120 / 840」 with a progress bar, and
  the count rises as each image is stored

#### Scenario: Done, then hidden

- **WHEN** the last listed image is saved
- **THEN** the header shows 「画像をすべて保存しました（840）」 without the bar,
  and the line hides a few seconds later

#### Scenario: Storage full stays

- **WHEN** storage runs out after 300 of 840 images are saved
- **THEN** the header shows 「容量不足：画像 300 / 840 を保存」 until the next
  refresh

#### Scenario: Some images not downloaded

- **WHEN** a refresh ends with images that could not be downloaded, and storage
  did not run out
- **THEN** the header shows how many of the listed images were saved until the
  next refresh

#### Scenario: Nothing to save shows nothing

- **WHEN** a refresh finds every listed image already saved
- **THEN** no image status line is shown

### Requirement: Storage status is shown

A line above the footer credit SHALL show a status line saying whether the
device's storage is persistent and how much of it the app uses, in MB (one
decimal under 10 MB):
「保存領域: 永続 · 使用 123 MB」, or 「保存領域: 永続でない · 使用 123 MB」 in a
warning colour when the browser has not granted persistence. The line SHALL
refresh after the persistence request resolves at launch, when an image run
ends, and on return to the foreground. When the browser has no storage API, the
line SHALL be hidden.

#### Scenario: Persistent and used

- **WHEN** the app has launched and the browser reports persistent storage with
  123 MB in use
- **THEN** the line shows 「保存領域: 永続 · 使用 123 MB」

#### Scenario: Not persistent

- **WHEN** the browser reports storage that is not persistent
- **THEN** the line shows 「保存領域: 永続でない · 使用 …」 in a warning colour

#### Scenario: No storage API

- **WHEN** the browser has no `navigator.storage`
- **THEN** no storage line is shown

### Requirement: Putting a copy in the cart

Each card SHALL have a 「カゴに入れる」 button. It SHALL set the copy to
`in cart` only if the copy still has the status the card showed, and the card
SHALL then show 「カゴの中 ✓」 as pressed. Tapping it again SHALL return the
copy to that earlier status, under the same condition. Both SHALL work offline,
through the write queue. A copy whose status changed elsewhere SHALL be reported
as needing attention, and SHALL NOT be changed. A `pending` copy SHALL be able
to go in the cart like any other uncommitted copy (#278): its scan result SHALL
show its card with 「カゴに入れる」, online and offline, while the copy stays on
no list until it is put in the cart.

#### Scenario: Into the cart

- **WHEN** the owner taps 「カゴに入れる」 on a `want` copy
- **THEN** the copy's status is `in cart`, and the card shows 「カゴの中 ✓」

#### Scenario: Out of the cart again

- **WHEN** the owner taps 「カゴの中 ✓」 on a copy that was `queued` before
- **THEN** the copy's status is `queued` again

#### Scenario: Pending copy into the cart

- **WHEN** the owner scans or types the ISBN of a 体現形 whose copy is
  `pending`, online, and taps 「カゴに入れる」 on the result
- **THEN** the copy's status is `in cart`, and the result and the list both
  show 「カゴの中 ✓」

#### Scenario: Pending copy into the cart offline

- **WHEN** the owner, offline, scans or types the ISBN of a 体現形 whose copy is
  `pending` and taps 「カゴに入れる」 on the result
- **THEN** the result and the list both show 「カゴの中 ✓」, the write waits in
  the queue, and the copy's status is `in cart` once the queue is sent

#### Scenario: Changed elsewhere

- **WHEN** the owner taps 「カゴに入れる」 on a card showing `want`, but the
  copy is already `purchased` in the database
- **THEN** the copy stays `purchased`, and the write is listed as needing
  attention

### Requirement: Checkout records the purchase

The 会計 board SHALL list the copies `in cart` and any ISBN-only lines, with the
store (prefilled from the store filter, if one is chosen) and the date and time
(prefilled with now). Each line SHALL take an optional price, as on the receipt.
The board SHALL take an optional receipt total and an optional tax amount, and
SHALL show the sum of the entered line prices beside the receipt total.
「購入を記録」 SHALL be possible with any money field blank. It SHALL record one
purchase (spec catalog/purchases), and work offline through the write queue. A
line SHALL be removable from the board with 「カゴから外す」, which returns the
copy to its earlier status.

The board's store menu SHALL offer 「新しい店…」 (English "New store…"), which
takes a name (required) and a branch or location (optional). The new store SHALL
be kept on the device and SHALL appear at once in the board's store menu and in
the store filter, online or offline, with no floor sections (so the filter
offers its free filter, as for any store without a layout). The purchase SHALL
carry the new store, and the 小売店 SHALL be created when the purchase is
recorded (spec catalog/purchases). Once the purchase is recorded and the cached
data is refreshed, the device's store SHALL give way to the recorded 小売店, so
the store is listed once. The app SHALL NOT rename or delete stores.

#### Scenario: Recording with blank prices

- **WHEN** two copies are in the cart, the owner enters a price for one, leaves
  the other price, the total and the tax blank, chooses a store and taps
  「購入を記録」
- **THEN** both copies are `purchased`, in one purchase at that store, with the
  one price recorded and no other money values

#### Scenario: Totals compared

- **WHEN** the owner enters line prices of ¥660 and ¥770 and a receipt total of
  ¥1,430
- **THEN** the board shows 明細の合計 ¥1,430 beside レシートの合計 ¥1,430

#### Scenario: Checkout offline

- **WHEN** the owner taps 「購入を記録」 with no network, and the network
  returns later
- **THEN** the purchase is recorded once, after the network returns

#### Scenario: New store at checkout, offline

- **WHEN** the owner, with no network, adds 「新しい店…」 まんが新店 on the 会計
  board, records two purchases there, and the network returns later
- **THEN** the new store is in the store menu at once; after the network
  returns, one 小売店 まんが新店 exists with both purchases at it, and the store
  menu lists it once

### Requirement: Offline write queue

Every write the app makes, except adds, SHALL go through a queue stored on the
device. The queue SHALL survive closing the app and signing in again. It SHALL
be sent in the order written, whenever the app is opened or returns to the
foreground, after any successful request, and when the owner asks. Each item
SHALL be removed only after its own success. A serialization failure (40001)
SHALL be retried. A refusal that retrying cannot fix SHALL move the item to a
list of writes needing attention, with the reason, and SHALL NOT be dropped. The
app SHALL show how many writes are waiting.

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

### Requirement: Search by title

The app SHALL search the cached titles of listed copies, pending copies, owned
copies, 同人誌 and adds, and SHALL show each match's status. A listed or pending
copy's result SHALL be its card, as the lists show it, with
「カゴに入れる」 (#268; pending copies D17); a pending copy put in the cart
SHALL be shown once. With no match, it SHALL offer to add a volume with the
searched title.

#### Scenario: Title found

- **WHEN** the owner searches part of the title of a 著作 with a `queued` copy
- **THEN** the results include that copy, shown as `queued`

#### Scenario: Wanted copy put in the cart from a title search

- **WHEN** the owner searches part of the title of a 著作 with a listed copy and
  taps 「カゴに入れる」 on that copy's result
- **THEN** the copy is `in cart`, and the result and the list both show
  「カゴの中 ✓」

#### Scenario: Pending copy put in the cart from a title search

- **WHEN** the owner searches part of the title of a 著作 with a `pending` copy
  and, with no network, taps 「カゴに入れる」 on that copy's result
- **THEN** the result shows that copy once, as 「カゴの中 ✓」, the list shows it
  in the cart, and once online the copy is `in cart`

#### Scenario: Nothing found

- **WHEN** the owner searches a title nothing matches
- **THEN** the app offers to add a volume with that title

### Requirement: Adds wait on the device until the app is online

Adding a volume that no list knows SHALL save it on the device, with the ISBN, a
title, or both, and an optional note, under a new operation id. Adds SHALL be
sent to the server's add queue (spec catalog/volume-drafts) whenever the app is
online, on the same triggers as the offline write queue, and when the owner taps
the 同期 button; each SHALL leave the device only after the server has it. The
app SHALL show how many adds are unsent, and, for each sent add, its outcome:
queued, added to the want list, or kept with its reason. A volume added while
checking out SHALL become an ISBN-only line on the 会計 board, recorded with the
purchase instead.

#### Scenario: Add saved offline, sent when back online

- **WHEN** the owner adds a scanned, untracked ISBN with no network, and later
  returns to the app with a network
- **THEN** one `queued` add with that ISBN exists on the server, and the app
  shows no unsent adds

#### Scenario: Add made online is sent at once

- **WHEN** the owner adds an untracked ISBN while online
- **THEN** the server has one `queued` add for it, and the app shows no unsent
  adds

#### Scenario: Manual sync

- **WHEN** an add is unsent after a failed send and the owner taps 同期 with a
  network
- **THEN** the add is sent, and the app shows no unsent adds

#### Scenario: Outcome shown

- **WHEN** a sent add has been kept with reason "not found"
- **THEN** the app shows that add as kept, with reason "not found"

#### Scenario: Scanned into the checkout

- **WHEN** the owner chooses 「＋ スキャンして追加」 on the 会計 board and scans
  an untracked ISBN
- **THEN** the board lists an ISBN-only line for it, with its price blank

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

### Requirement: The app follows the system theme

The app SHALL follow the device's light or dark setting
(`prefers-color-scheme`), with the palette it shares with the triage page (owner
decision 2026-12-18, #276):

| Surface         | Light     | Dark      |
| --------------- | --------- | --------- |
| Page background | `#f6f5f2` | `#111113` |
| Card            | `#ffffff` | `#1c1c1f` |
| Text            | `#1d1d1f` | `#ececef` |

Muted text and error text SHALL each have a contrast ratio of at least 4.5:1
against the page background and the card, in both themes. The browser's theme
colour SHALL be the page background of the theme in use.

#### Scenario: Light theme

- **WHEN** the app is opened with `prefers-color-scheme: light` and shows the
  want list
- **THEN** the page background is `#f6f5f2`, a card's background is `#ffffff`,
  and a card's title text is `#1d1d1f`

#### Scenario: Dark theme

- **WHEN** the app is opened with `prefers-color-scheme: dark` and shows the
  want list
- **THEN** the page background is `#111113`, a card's background is `#1c1c1f`,
  and a card's title text is `#ececef`

#### Scenario: Muted and error text legible in both themes

- **WHEN** the app shows a card and the attention list, under each of
  `prefers-color-scheme: light` and `dark`
- **THEN** a card's muted text and the attention list's error heading each have
  a contrast ratio of at least 4.5:1 against the surface behind them

#### Scenario: Theme colour per scheme

- **WHEN** the app's head is read
- **THEN** it has a `theme-color` of `#f6f5f2` for
  `(prefers-color-scheme: light)` and one of `#111113` for
  `(prefers-color-scheme: dark)`

### Requirement: Pastel accent buttons

Buttons with an accent fill SHALL use exactly `#5BCEFA` (primary) or `#F5A9B8`
(secondary) with text `#1d1d1f`, in both themes (owner decision 2026-12-18,
#276). A card's カゴに入れる button SHALL use the primary style shared with the
triage page's 「買いたい」 button; once the copy is in the cart, the same button
(「カゴの中 ✓」) SHALL use the secondary style. The sign-in submit buttons
and 購入を記録 SHALL use the primary style.

#### Scenario: カゴに入れる in both themes

- **WHEN** a `want` copy's card is shown, under each of
  `prefers-color-scheme: light` and `dark`
- **THEN** its カゴに入れる button's background is `#5BCEFA` and its text is
  `#1d1d1f`

#### Scenario: In the cart

- **WHEN** the owner puts a copy in the cart
- **THEN** its card's button reads 「カゴの中 ✓」, with background `#F5A9B8` and
  text `#1d1d1f`

#### Scenario: 購入を記録

- **WHEN** the 会計 board shows a copy in the cart, under each of
  `prefers-color-scheme: light` and `dark`
- **THEN** the 購入を記録 button's background is `#5BCEFA` and its text is
  `#1d1d1f`

### Requirement: Accent text is legible in both themes

Text and outlines drawn in an accent colour (the レーベル headings, status
chips, the オフライン badge, 所蔵済み, the 会計 board's 「複本」 mark, pressed
preset and filter buttons) SHALL use, in the dark theme, the exact accent
(`#5BCEFA` or `#F5A9B8`), and in the light theme that accent's text shade
(`#4CADD2` or `#D3919E`). In the dark theme such text SHALL have a contrast
ratio of at least 4.5:1 against the surface behind it; in the light theme at
least 2.5:1 against `#ffffff` and 2.3:1 against `#f6f5f2` (the owner's choice,
below WCAG AA).

#### Scenario: Accent text in the light theme

- **WHEN** the app is opened with `prefers-color-scheme: light`, shows the want
  list with a レーベル heading and a status chip, and is offline
- **THEN** the heading, the chip and the オフライン badge are each drawn in
  `#4CADD2` or `#D3919E`, with a contrast ratio of at least 2.5:1 against a card
  (`#ffffff`) and 2.3:1 against the page (`#f6f5f2`)

#### Scenario: Accent text in the dark theme

- **WHEN** the same list is shown with `prefers-color-scheme: dark`
- **THEN** the heading, the chip and the オフライン badge are each drawn in
  `#5BCEFA` or `#F5A9B8`

### Requirement: Installed with the owner's icon

The manifest SHALL list a 192×192 and a 512×512 PNG icon and a 512×512 PNG icon
with purpose `maskable`, and the app SHALL link a 180×180 PNG
`apple-touch-icon`. The committed icons SHALL be placeholders, each generated
from one committed square placeholder source image, and SHALL be precached. When
the owner's square source image for the app is present on the Mac at deploy
time, the deployed icons SHALL be generated from it under the same file names,
in place of the placeholders; otherwise the deployed icons SHALL be the
committed placeholders. The owner's source image and the icons generated from it
SHALL NOT be committed. The deployed service worker's version SHALL be the
content hash of the deployed files, so it changes whenever the deployed icons
do. No source image SHALL be precached or served under `/shop/`.

#### Scenario: Manifest icons at their declared sizes

- **WHEN** the shop app's manifest is read
- **THEN** it lists icons of 192×192, 512×512 and 512×512 `maskable`, and each
  file exists and is a PNG of exactly its declared size

#### Scenario: Home Screen icon

- **WHEN** the app's head is read
- **THEN** it links an `apple-touch-icon` that is a 180×180 PNG

#### Scenario: Icons precached, source not

- **WHEN** the service worker's precache list is compared with the icon files
- **THEN** every icon the manifest or the head names is precached, and the
  placeholder source image is neither precached nor under `app/shop/`

#### Scenario: Deployed with the owner's icons

- **WHEN** the shop app is staged for deployment with an owner's source image
  present
- **THEN** each staged icon is the one generated from that source at its
  declared size, the staged precache list still names exactly the staged files
  plus `config.js`, the staged `VERSION` is the content hash of the staged files
  and differs from the committed `VERSION`, and no staged file is the owner's
  source image

#### Scenario: Deployed with the placeholders

- **WHEN** the shop app is staged for deployment with no owner's source image
- **THEN** every staged file is byte for byte the committed file of the same
  name, and no other file is staged

#### Scenario: The owner's icons are never tracked

- **WHEN** a path in the staging folder is checked against the repository's
  ignore rules, and the tracked files are listed
- **THEN** the path is ignored, and no tracked file is in the staging folder

### Requirement: An add says which status its copy gets

The add form, from a title search and from a scan, SHALL offer the three
statuses an add may carry (spec `catalog/volume-drafts`): `want`, `queued` and
`research`, labelled as the app labels those statuses elsewhere, with `want`
chosen until the owner picks another. The chosen status SHALL be saved with the
add on the device and sent with it. A volume added while checking out SHALL NOT
offer the choice: it is bought. Each add that is not bought, `added` or
`withdrawn` SHALL show its status, and the owner SHALL be able to change it; the
change SHALL go through the offline write queue.

#### Scenario: Default is want

- **WHEN** the owner adds an untracked ISBN without touching the status
- **THEN** the add the server receives has status `want`

#### Scenario: Added for research

- **WHEN** the owner picks `research` in the add form and adds an untracked ISBN
- **THEN** the add the server receives has status `research`, and the add is
  listed with that status

#### Scenario: Chosen offline

- **WHEN** the owner adds an ISBN with status `queued` with no network, and
  later returns to the app with a network
- **THEN** one add with that ISBN and status `queued` exists on the server

#### Scenario: A kept add's status set to research

- **WHEN** the owner sets a kept "not found" add's status to `research`
- **THEN** the add's status on the server is `research`, and it is still kept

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
