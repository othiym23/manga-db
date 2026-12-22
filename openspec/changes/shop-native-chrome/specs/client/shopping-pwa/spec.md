# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: The header names the view

The header SHALL show the name of the view shown: 買い物リスト, 検索, 会計,
購入履歴, 新刊 (with its count) or スキャン, and 「漫画女神」 only on the
sign-in views. A view's own heading SHALL stay in the page for assistive
technology and SHALL NOT be drawn.

#### Scenario: The bar follows the view

- **WHEN** the owner chooses 会計 in the menu
- **THEN** the header reads 「会計」, and no other heading reading 「会計」 is
  visible on the page

#### Scenario: The sign-in view

- **WHEN** the sign-in form is shown
- **THEN** the header reads 「漫画女神」

### Requirement: A status pill shows only what needs the owner

The header SHALL show a status pill only while one of these holds, naming the
first that does: a write refused (「要確認 N」, red), offline (「オフライン」,
with the waiting count if any), storage run out (「容量不足」), or writes or
adds waiting more than two seconds (「送信待ち N」). Otherwise no pill SHALL be
shown. Tapping the pill SHALL open the header menu.

#### Scenario: Nothing waiting

- **WHEN** the app is online, no write or add waits, and none was refused
- **THEN** no status pill is shown

#### Scenario: Offline with writes waiting

- **WHEN** every request fails and the owner puts two copies in the cart
- **THEN** the pill reads 「オフライン · 2」, and tapping it opens the menu

#### Scenario: A refused write comes first

- **WHEN** the app is offline and a write was refused
- **THEN** the pill reads 「要確認 1」 in the error colour

#### Scenario: A quick send shows nothing

- **WHEN** the owner puts a copy in the cart and the write succeeds within two
  seconds
- **THEN** no pill is shown at any time

### Requirement: The list's controls fit the first screen

The presets SHALL be one segmented control on one row, with exactly one segment
selected. The 小売店 picker and 絞り込み SHALL share one row. At a viewport 390
× 844, with nothing waiting and no filter set, the want list's first card SHALL
start within the top 300 CSS pixels.

#### Scenario: The first screen

- **WHEN** the want list is shown 390 × 844, in Japanese, with nothing waiting
- **THEN** the first card's top is less than 300 px from the top of the viewport

#### Scenario: Presets on one row at 320 px

- **WHEN** the list is shown 320 px wide, in Japanese and then in English
- **THEN** the three presets are on one row, each label on one line, and the
  selected one is marked `aria-pressed="true"`

### Requirement: The want list's sections stay in view

On the want list, each シリーズ SHALL have one section heading, 「出版社 ›
シリーズ」 (or the 出版社 and 「レーベルなし」), which SHALL stay visible under
the header while any of its cards is in view. On the used bookstore list, the
heading SHALL be the 出版社.

#### Scenario: One heading per シリーズ

- **WHEN** the want list holds copies of two シリーズ of one 出版社
- **THEN** it shows two headings, each naming the 出版社 and its シリーズ, and
  no heading names the 出版社 alone

#### Scenario: The heading sticks

- **WHEN** the want list is scrolled so that a シリーズ's first card is above
  the viewport and its last card is in view
- **THEN** that シリーズ's heading is visible directly under the header

### Requirement: The cart button is tinted until the copy is in the cart

A card's 「カゴに入れる」 SHALL be drawn outlined in the accent colour, with no
fill; 「カゴの中 ✓」 SHALL be drawn filled. No other control on a list card
SHALL be filled.

#### Scenario: Before and after

- **WHEN** the owner taps 「カゴに入れる」 on a want-list card
- **THEN** before the tap the button has no background fill, and after it the
  button reads 「カゴの中 ✓」 with a filled background

## MODIFIED Requirements

### Requirement: Cards show every value in full

Each card for a 体現形 copy SHALL show the 著作 title, 巻次, 版表示 unless it
is 通常版, 出版社 and シリーズ (as レーベル) unless its section heading names
them, and the ISBN when it has one; each card for a 同人誌 copy SHALL show its
title, サークル and event. Every value a card displays SHALL be displayed in
full, never truncated or elided at any screen width. The ISBN MAY be hyphenated.
When the 体現形 has a main 書影, the card SHALL show it small on the left; when
it has none, the card SHALL show Amazon's image in its place where there is one
(requirement "A stand-in cover from Amazon"). When it has an effective mark
(結合商標), the card SHALL show it small on the right. Tapping either image
SHALL show it full size. A missing image SHALL leave its place empty, with no
placeholder.

#### Scenario: ISBN whole on a narrow screen

- **WHEN** a card with a long title is shown 320 CSS pixels wide
- **THEN** the card's text contains all 13 digits of the ISBN, on one line, and
  no element on it is clipped or ends in an ellipsis

#### Scenario: Cover and mark

- **WHEN** a copy's 体現形 has a main 書影 and its シリーズ has a mark
- **THEN** the card shows the cover on its left and the mark on its right, and
  tapping the cover shows it full size

#### Scenario: No cover

- **WHEN** a copy's 体現形 has no 書影, and Amazon has no image for its ISBN
- **THEN** the card shows no image or placeholder on its left

#### Scenario: Under its section heading

- **WHEN** the want list shows a 通常版 copy under the heading for its 出版社
  and シリーズ
- **THEN** the card shows neither the 出版社, the シリーズ nor 「通常版」

#### Scenario: Standing alone

- **WHEN** the scan result shows a card for a 特装版 copy
- **THEN** the card shows its 出版社, its シリーズ and 「特装版」

### Requirement: Buttons share one size; statuses are labels

Buttons that share a row SHALL have the same height, padding and corner radius,
across the app. Filter chips are excluded: they wrap so that long terms are not
cut off, so a chip can be taller than its neighbours. A copy's status shown on a
card SHALL read as text, with no border or background of its own, so that it
does not look like a button. A card SHALL NOT show the status `in cart` as text,
since its cart button says it; on the list, it SHALL NOT show `want` either. The
scan result and 検索 show every other status.

#### Scenario: A card's status and its cart button

- **WHEN** the scan result shows a card for a `want` copy
- **THEN** its status 買いたい has no border and no background, and
  「カゴに入れる」 is a button

#### Scenario: No status where every copy is wanted

- **WHEN** the used bookstore list shows a `want` copy and a `queued` copy
- **THEN** the `want` copy's card shows no status, and the `queued` copy's card
  shows 「購入保留中」

#### Scenario: In the cart, said once

- **WHEN** the owner puts a want-list copy in the cart
- **THEN** its card reads 「カゴの中 ✓」 on the button and nowhere else

#### Scenario: One height per row

- **WHEN** the header, the presets, the ISBN row of the scan view and a kept
  add's rows are shown
- **THEN** the buttons within each row all have the same height

### Requirement: Image saving is shown

While the app saves covers and marks to the device for offline use, a progress
bar SHALL run along the header's lower edge, and the menu's 同期 section SHALL
say how many of the listed images are saved. N is every listed image, those
already saved included, and the count SHALL rise as each image is stored. When
all are saved, the menu SHALL say so for a few seconds, then the line and the
bar hide. When storage runs out, the status pill SHALL read 「容量不足」 and the
menu SHALL say how many were saved, until the next refresh; when some images
could not be downloaded, the menu alone SHALL say so. When no image needed
saving, nothing SHALL be shown (#259).

#### Scenario: Progress while saving

- **WHEN** a refresh lists 840 images, 120 of them already saved
- **THEN** the header's bar shows the progress, the menu shows 「画像を保存中
  120 / 840」, and the count rises as each image is stored

#### Scenario: Done, then hidden

- **WHEN** the last listed image is saved
- **THEN** the menu shows 「画像をすべて保存しました（840）」, and the line and
  the bar hide a few seconds later

#### Scenario: Storage full stays

- **WHEN** storage runs out after 300 of 840 images are saved
- **THEN** the pill reads 「容量不足」 and the menu shows
  「容量不足：画像 300 / 840 を保存」, until the next refresh

#### Scenario: Some images not downloaded

- **WHEN** a refresh ends with images that could not be downloaded, and storage
  did not run out
- **THEN** the menu shows how many of the listed images were saved until the
  next refresh, and no pill is shown for it

#### Scenario: Nothing to save shows nothing

- **WHEN** a refresh finds every listed image already saved
- **THEN** no bar and no image line are shown

### Requirement: Storage status is shown

The menu's 同期 section SHALL show a line saying whether the device's storage is
persistent and how much of it the app uses, in MB (one decimal under 10 MB):
「保存領域: 永続 · 使用 123 MB」, or 「保存領域: 永続でない · 使用 123 MB」 in a
warning colour when the browser has not granted persistence. The line SHALL
refresh after the persistence request resolves at launch, when an image run
ends, and on return to the foreground. When the browser has no storage API, the
line SHALL be hidden.

#### Scenario: Persistent and used

- **WHEN** the app has launched, the browser reports persistent storage with 123
  MB in use, and the owner opens the menu
- **THEN** the menu shows 「保存領域: 永続 · 使用 123 MB」

#### Scenario: Not persistent

- **WHEN** the browser reports storage that is not persistent
- **THEN** the menu's line shows 「保存領域: 永続でない · 使用 …」 in a warning
  colour

#### Scenario: No storage API

- **WHEN** the browser has no `navigator.storage`
- **THEN** no storage line is shown

### Requirement: The last sync's time is shown

The menu's 同期 section SHALL show the local time of the last sync that reached
the server, as 「最終同期 07:47」 ("Last sync 07:47"), with the date before the
time when it was not today. The time SHALL be kept on the device, so after a
reload, or offline, the menu still shows when the app last reached the server.
It SHALL stay on one line at a viewport 320 px wide.

#### Scenario: The last sync's time shown and kept across a reload

- **WHEN** a sync reaches the server, and the app is then reloaded with no
  answer from the server
- **THEN** the menu shows 「最終同期」 with the time of that sync, both before
  and after the reload

#### Scenario: A last sync before today

- **WHEN** the last sync that reached the server was yesterday at 07:47
- **THEN** the menu shows 「最終同期」 with yesterday's month and day, then
  07:47

### Requirement: A header menu reaches the purchase list

The header SHALL have a menu button (☰). Its menu SHALL hold, in this order:
the views 買い物リスト, 検索, 会計, 購入履歴 and 新刊, the shown one marked;
a 同期 section with each waiting count that is not zero, 最終同期, image saving,
保存領域 and 同期; the language as a segmented control (requirement "Japanese
first"); and サインアウト in the error colour. There SHALL be no bottom bar and
no other navigation between shopping and 新刊. Choosing a view SHALL show it.
The menu SHALL close when a view is chosen or the view changes.

#### Scenario: Opening the list

- **WHEN** the owner opens the menu and chooses the purchase list
- **THEN** the purchase list view is shown and the menu is closed

#### Scenario: Views from the menu

- **WHEN** the app is signed in and the owner opens the menu
- **THEN** it holds 買い物リスト, 検索, 会計, 購入履歴 and 新刊, the shown
  view's entry is marked as current, choosing 検索 or 会計 shows that view, and
  there is no bottom bar

#### Scenario: 新刊 from the menu

- **WHEN** the 会計 board is shown and the owner chooses 新刊 in the menu
- **THEN** the candidate list is shown, 新刊 is marked as current, and the menu
  is closed

#### Scenario: Back to shopping from the menu

- **WHEN** 新刊 is shown and the owner chooses 買い物リスト in the menu
- **THEN** the shopping list is shown, 買い物リスト is marked as current, and
  the menu is closed

#### Scenario: The menu's sections

- **WHEN** one add is unsent and the owner opens the menu
- **THEN** after the views it shows 「未送信の追加 1」, 「最終同期」, the
  storage line and 同期, no 「送信待ち 0」, then 日本語 | English, then
  サインアウト last

### Requirement: Scanning starts from a floating button

While the app view is shown, a round floating button with a barcode icon SHALL
sit at the bottom right, at least 56 CSS pixels across, clear of the device's
home indicator, labelled スキャン ("Scan") for assistive technology. Tapping it
SHALL open the scan view. It SHALL float above the views, fixed to the viewport,
and MAY cover content while the page scrolls; every view SHALL leave room below
its last control so that control can be scrolled clear of it. It SHALL NOT be
shown on the sign-in views, on the scan view, while 新刊 is shown, or while a
text field (an `input` taking typed text, or a `textarea`) has focus.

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

#### Scenario: Hidden on 新刊

- **WHEN** the owner chooses 新刊 in the menu
- **THEN** the floating scan button is not shown, and it is shown again when the
  owner chooses 買い物リスト

#### Scenario: Hidden while typing

- **WHEN** the owner focuses the 会計 board's レシート番号 field
- **THEN** the floating scan button is not shown, and it is shown again when the
  field loses focus

#### Scenario: A picker is not typing

- **WHEN** the owner focuses the 会計 board's 小売店 picker
- **THEN** the floating scan button is still shown

## REMOVED Requirements

### Requirement: The outbox row fits a phone

**Reason**: The outbox row is gone. Its counts, 最終同期 and 同期 are in the
menu's 同期 section, and what needs the owner is in the status pill (requirement
"A status pill shows only what needs the owner").

**Migration**: Each menu entry stays on one line at 320 px under
`client/app-design`, requirement "A label stays on one line", whose header
scenario this change extends to the menu's 同期 section.
