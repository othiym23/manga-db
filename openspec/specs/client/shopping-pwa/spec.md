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

### Requirement: Putting a copy in the cart

Each card SHALL have a 「カゴに入れる」 button. It SHALL set the copy to
`in cart` only if the copy still has the status the card showed, and the card
SHALL then show 「カゴの中 ✓」 as pressed. Tapping it again SHALL return the
copy to that earlier status, under the same condition. Both SHALL work offline,
through the write queue. A copy whose status changed elsewhere SHALL be reported
as needing attention, and SHALL NOT be changed. A `pending` copy SHALL be able
to go in the cart like any other uncommitted copy (#278): its scan result SHALL
show its card with 「カゴに入れる」, online and offline, while the copy stays on
no list until it is put in the cart. A tap SHALL count when a sync pass redraws
the list between its press and its release.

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

#### Scenario: A tap that spans a redraw

- **WHEN** the owner presses 「カゴに入れる」 on a `want` copy, a sync pass's
  redraw of the list comes due while the owner holds the press, and the owner
  then lets go
- **THEN** the card shows 「カゴの中 ✓」, and the copy's status is `in cart`

### Requirement: Checkout records the purchase

The 会計 board SHALL list the copies `in cart` and any ISBN-only lines, with the
store (prefilled from the store filter, if one is chosen) and the date and time
(prefilled with now, and editable, so a receipt can be entered later). The date
and time SHALL be read on the chosen store's clock (its time zone), not the
device's, and the prefilled now SHALL be shown on that clock; with no store
chosen, the device's clock. The board SHALL take the receipt's currency, yen or
dollars: when a store is chosen, dollars for a store in the United States and
yen for any other, unless the owner has switched it for this receipt. Every
amount on the board SHALL be in that currency, and every price field SHALL be
labelled with it. The board SHALL take one discount program for the whole
purchase, shown as 「割引プラン」 (English "Discount plan"), chosen from the
defined programs or none (owner, 2026-12-20, #341). When a store is chosen, the
program SHALL default to the one program that covers the store, or none when no
program or several cover it, unless the owner has chosen one for this receipt.
Each line SHALL take an optional price, as on the receipt, and an optional
discount amount, with no name. The board SHALL offer to apply a percentage
discount to every priced line at once, prefilled with the chosen program's rate
when it has one and editable, rounding each amount half up to the currency's
unit, after which each line's discount stays editable. The purchase SHALL be
recorded under the chosen program, and a purchase under none SHALL have its
discounts outside any program (spec catalog/purchases). The board SHALL let the
owner add an uncatalogued line with a kind (a magazine, a 同人誌, goods, a bag,
or other), a label, an optional code, a quantity and a price (spec
catalog/purchases). The board SHALL take an optional receipt total, an optional
tax amount with its rate, whether the line prices exclude tax (no by default in
yen, yes in dollars), whether the sale was tax-free (免税), and whether the
books are already home (yes by default in dollars, no in yen, unless the owner
has set it for this receipt; owner, 2026-12-20). When the prices exclude tax, a
receipt total is entered and every line has a price, the board SHALL prefill the
tax, while the owner has not typed in it, with the total less the lines' net
(prices less discounts), and SHALL prefill nothing when that is not above zero.
When a tax is known, every line has a price, and the rate is blank or was itself
calculated, the board SHALL calculate the rate as the tax over the lines' net
(less the tax, when the prices include it) × 100, rounded to three decimal
places, and show it marked as calculated; the purchase SHALL record it as
calculated (spec catalog/purchases). A rate the owner types SHALL replace it,
unmarked, and be recorded as printed. A tax with a blank rate that can't be
calculated SHALL NOT block recording: the purchase SHALL be recorded without
that tax, and the board SHALL say so beside the rate (owner, 2026-12-20: "not
entering a tax rate shouldn't block checkout"). The board SHALL remember a
store's last dollar rate on the device only when the owner typed it. Beside the
receipt total it SHALL show 明細の合計: the sum of the entered line prices less
their discounts, plus the tax when the prices exclude it. 「購入を記録」 SHALL
be possible with any money field blank. It SHALL record one purchase (spec
catalog/purchases), `brought home` when the board says the books are already
home and `in luggage` otherwise, and work offline through the write queue.
After 「購入を記録」 the board SHALL show, for a few seconds and as a polite
status announcement, that the purchase is queued to send, and once the server
has accepted it, while the board is open, that it was recorded, with its store,
its time on the store's clock and its total (owner, 2026-12-20). A line SHALL be
removable from the board with 「カゴから外す」, which returns the copy to its
earlier status. An ISBN SHALL be able to go on the board more than once, to buy
several copies of one volume (owner, 2026-12-18): the first time it is added the
board SHALL ask nothing, and each time it is added after that, whether scanned
or typed, and whether the first is an ISBN line or an `in cart` copy, the board
SHALL ask for confirmation, saying how many are already in the purchase, that
the owner wants to record multiple copies in this purchase. Cancelling SHALL add
nothing. Each confirmed line SHALL be a copy of its own, with its own price and
discount (spec catalog/purchases). A line SHALL be marked 「複本」 when the
device's data shows an owned copy of its ISBN, or when it is a further line of
an ISBN already on the board, with no dialog: the purchase records it as a
`duplicate` (spec catalog/purchases), and the mark is only a hint.

「＋ スキャンして追加」 on an ISBN of which the device's data holds a listed
copy not yet `in cart` SHALL put that copy in the cart, as 「カゴに入れる」
does, so the board lists it as a copy line; otherwise it SHALL add an ISBN-only
line (owner, 2026-12-20). An ISBN-only line SHALL show the volume's title and
巻次 when the device's data knows the ISBN, its cover when online, and
「シリーズ新刊」 (English "New in series") when it is a new volume of a followed
series not yet on a list, or 「新規」 (English "New") when the collection
doesn't hold it; an owned volume is marked 「複本」 as above. The board SHALL
offer 「会計をクリア」 (English "Clear checkout"), which, once the owner
confirms, SHALL remove every line, each copy going back to its earlier status as
with 「カゴから外す」, and reset every other field as after a recording, keeping
the chosen store and discount plan; it SHALL record nothing. Cancelling SHALL
change nothing. The board SHALL list its lines, of every kind, in the order each
was put on it, the newest at the bottom, and the purchase's line numbers SHALL
follow that order, so the board can be compared with the receipt line by line
(owner, 2026-12-20); a copy whose time in the cart the device doesn't hold (put
in the cart on another device, or before the board kept times) SHALL come first,
and a line put back by 「ボードに戻す」 SHALL keep its place in the receipt.

The board's store menu SHALL offer 「新しい店…」 (English "New store…"), which
takes an English name (required), a Japanese name (optional), a branch or
location (optional) and a country (Japan by default). The store menus SHALL show
a store as its English name, its Japanese name in brackets when it has one, and
its location. A purchase queued by an earlier version of the app SHALL still be
recorded after the app is updated. The new store SHALL be kept on the device and
SHALL appear at once in the board's store menu and in the store filter, online
or offline, with no floor sections (so the filter offers its free filter, as for
any store without a layout). The purchase SHALL carry the new store, and
the 小売店 SHALL be created when the purchase is recorded (spec
catalog/purchases). Once the purchase is recorded and the cached data is
refreshed, the device's store SHALL give way to the recorded 小売店, so the
store is listed once. The app SHALL NOT rename or delete stores.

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

#### Scenario: Dollar receipt totals compared

- **WHEN** the owner chooses Kinokuniya SF, enters receipt A's five line prices
  and discounts ($89.95 less $9.00), a tax of $6.98 at 8.625% and a total of
  $87.93
- **THEN** the board shows 明細の合計 $87.93 beside レシートの合計 $87.93

#### Scenario: A bag on the board

- **WHEN** the owner adds an uncatalogued line 「レジ袋（中）」 at ¥11 beside a
  book line at ¥660, prices including tax
- **THEN** the board shows 明細の合計 ¥671, and the purchase records both lines

#### Scenario: A receipt entered later

- **WHEN** the owner sets the date and time to 2026-12-04 13:00 before tapping
  「購入を記録」
- **THEN** the purchase's time is 2026-12-04 13:00, not the time of entry

#### Scenario: Time on the store's clock

- **WHEN** on a phone set to Japan time, the owner chooses Kinokuniya SF (time
  zone `America/Los_Angeles`) and sets the date and time to 2026-12-04 13:00
- **THEN** the purchase's time is 2026-12-04 13:00 in San Francisco (21:00 UTC),
  and its label is `2026-12-04 13:00 Kinokuniya SF`

#### Scenario: Currency follows the store

- **WHEN** the owner chooses a store in the United States on the 会計 board
- **THEN** the board is in dollars, and each price field is labelled with $

#### Scenario: Currency switched for one receipt

- **WHEN** the owner chooses a store in Japan and switches the board to dollars
- **THEN** the board stays in dollars for that receipt, and is in yen again
  after the purchase is recorded

#### Scenario: Discount on every line

- **WHEN** the owner chooses Kinokuniya SF, whose one program is the Kinokuniya
  member program at 10%, and applies the discount to every line with lines
  priced $44.99 and $13.99
- **THEN** the plan shows the Kinokuniya member program, the percentage was
  prefilled with 10, the lines' discounts are $4.50 and $1.40, either can still
  be changed, and the recorded purchase is under that program

#### Scenario: No program covers the store

- **WHEN** the owner chooses a store no program covers, enters a discount of ¥64
  on one line by hand and records the purchase
- **THEN** the plan shows none, the line's discount is ¥64, and the purchase is
  under no program

#### Scenario: The plan chosen by hand

- **WHEN** the owner chooses Kinokuniya SF, changes the plan to none, and then
  changes the date
- **THEN** the plan stays none, and the purchase is recorded under no program

#### Scenario: A program with no rate

- **WHEN** the chosen program has no rate and the owner applies the discount to
  every line with the percentage blank
- **THEN** no line's discount changes, and the board asks for the percentage

#### Scenario: An old queued purchase

- **WHEN** a purchase in yen was queued offline by the earlier version of the
  app, and the app is updated before the network returns
- **THEN** the purchase is recorded once, in yen, after the network returns

#### Scenario: A second copy of an ISBN asks first

- **WHEN** the owner scans an ISBN, adds it to the board, scans it again and
  cancels the confirmation, then scans it a third time and confirms
- **THEN** the first add asked nothing, the second added no line, the third
  asked "already in this purchase (1)" and added a second line, and recording
  the purchase makes the first copy `purchased` and the second `duplicate`

#### Scenario: A carted copy counts

- **WHEN** a copy of an ISBN is `in cart` and the owner types that ISBN to add
  it to the board
- **THEN** the board asks for confirmation before adding the line

#### Scenario: An owned volume is marked 複本

- **WHEN** the owner adds an ISBN-only line for a volume the device's data shows
  as owned
- **THEN** the board marks the line 「複本」 and asks nothing, and recording the
  purchase makes its copy `duplicate`

#### Scenario: Checkout offline

- **WHEN** the owner taps 「購入を記録」 with no network, and the network
  returns later
- **THEN** the purchase is recorded once, after the network returns

#### Scenario: New store at checkout, offline

- **WHEN** the owner, with no network, adds 「新しい店…」 Manga Shinten
  (まんが新店) on the 会計 board, records two purchases there, and the network
  returns later
- **THEN** the new store is in the store menu at once; after the network
  returns, one 小売店 Manga Shinten exists with both purchases at it, and the
  store menu lists it once

#### Scenario: Tax prefilled from the total

- **WHEN** at Kinokuniya SF, in dollars with prices excluding tax, the owner
  enters lines of $11.99 less $1.20 and $8.99 less $0.90 and a receipt total of
  $20.51, and types no tax
- **THEN** the tax shows $1.63

#### Scenario: Rate calculated and marked

- **WHEN** the tax is $1.63 on lines netting $18.88 and the rate is blank
- **THEN** the rate shows 8.633, marked 「計算値」 ("calculated"), and the
  purchase records 8.633 as a calculated rate

#### Scenario: A typed rate replaces the calculated one

- **WHEN** the board shows a calculated rate and the owner types 8.625
- **THEN** the mark is gone, and the purchase records 8.625 as printed

#### Scenario: Recording without a rate

- **WHEN** the owner enters a tax of ¥60, empties the rate, and one line has no
  price
- **THEN** 「購入を記録」 stays enabled, the board says the tax isn't recorded
  without a rate, and the purchase is recorded with no tax

#### Scenario: A calculated rate isn't remembered for the store

- **WHEN** the owner, whose last typed rate at Kinokuniya SF was 8.625, records
  a purchase there with a calculated rate of 8.633, then chooses Kinokuniya SF
  again
- **THEN** the rate is prefilled with 8.625

#### Scenario: Recorded as home

- **WHEN** the owner records a purchase in dollars, leaving 「持ち帰り済み」
  ("Already home") as it was
- **THEN** it was ticked, and the 購入 is `brought home`

#### Scenario: Recorded in luggage

- **WHEN** the owner records a purchase in yen leaving 「持ち帰り済み」 as it
  was, and one in dollars after unticking it
- **THEN** it was unticked in yen, and both 購入 are `in luggage`

#### Scenario: An old queued purchase stays in luggage

- **WHEN** a purchase queued by the earlier version of the app, which says
  nothing of where the books are, is recorded after the update
- **THEN** its 購入 is `in luggage`

#### Scenario: Recorded online shows a confirmation

- **WHEN** online, the owner records receipt A at Kinokuniya SF, dated
  2026-12-04 13:00, with a total of $87.93
- **THEN** the board shows 「記録しました：Kinokuniya SF 12/4 13:00 · $87.93」
  ("Recorded: …") as a status, and it goes away after a few seconds

#### Scenario: Queued shows queued

- **WHEN** the owner records a purchase with no network
- **THEN** the board shows 「送信待ちに入れました」 ("Queued to send"), and once
  the network returns and the purchase is accepted with the board open, it shows
  that the purchase was recorded

#### Scenario: A listed volume scanned onto the board

- **WHEN** the owner taps 「＋ スキャンして追加」 and scans the ISBN of a volume
  whose copy is `want`
- **THEN** that copy is `in cart` and on the board as a copy line with its
  title, and no ISBN-only line is added

#### Scenario: An ISBN-only line shows what's known

- **WHEN** the owner scans onto the board an ISBN no record has, and the ISBN of
  a followed series' new volume whose copy is `pending`
- **THEN** the unknown ISBN's line shows its ISBN and 「新規」, and the new
  volume's line shows its title and 巻次, 「シリーズ新刊」 and, online, its
  cover

#### Scenario: Clearing the checkout

- **WHEN** at a chosen store, with a copy line, an ISBN-only line, an
  uncatalogued line, a receipt total and a tax on the board, the owner taps
  「会計をクリア」, cancels, taps it again and confirms
- **THEN** after cancelling the board is unchanged; after confirming it has no
  lines, the total and tax are blank, the store is still chosen, and the copy is
  back in its earlier status

#### Scenario: Lines in the order put on the board

- **WHEN** the owner puts on the board a copy, an ISBN-only line, a second copy
  that sorts earlier on the shelf, and an uncatalogued line, in that order, and
  records the purchase
- **THEN** the board lists them in that order, the newest at the bottom, and the
  purchase's lines are numbered in the same order

### Requirement: Offline write queue

Every write the app makes, except adds, SHALL go through a queue stored on the
device. 新刊's decisions (spec `client/triage-page`, requirement "A candidate
can be kept or dismissed") SHALL go through it like every other write. The queue
SHALL survive closing the app and signing in again. It SHALL be sent in the
order written, whenever the app is opened or returns to the foreground, after
any successful request, and when the owner asks. Each item SHALL be removed only
after its own success. A serialization failure (40001) SHALL be retried. A
refusal that retrying cannot fix SHALL move the item to a list of writes needing
attention, with the reason, and SHALL NOT be dropped. A refusal SHALL NOT be
taken for the network failing, whatever language its text is in (#488): it SHALL
NOT leave the item queued, holding the writes after it. The app SHALL show how
many writes are waiting.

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

#### Scenario: A refused purchase reaches 要確認, not offline

- **WHEN** a queued purchase names a copy that is already on another purchase
  line, a later write is queued behind it, and the app syncs online
- **THEN** `record_purchase`'s refusal (SQLSTATE `55000`, Japanese in its
  DETAIL) moves the purchase to the writes needing attention, listed with code
  `55000`, the bar shows 「要確認 1」 and not 「オフライン」, and the later
  write is sent

#### Scenario: A 新刊 decision made offline is queued

- **WHEN** 新刊 lists a candidate, every request then fails, and the owner marks
  the candidate `queued`
- **THEN** the candidate leaves the list, one more write is waiting, and once
  requests succeed again the copy is `queued` and no write is waiting

### Requirement: Scan a barcode

The app SHALL read an ISBN or a magazine's 491 code from the camera, accepting
EAN-13 codes starting 978, 979 or 491 with a valid check digit, and SHALL ignore
codes starting 192. When a frame holds an ISBN, its other codes SHALL be left
out. When only a 192 code is read, it SHALL show
「上段のバーコードをスキャンしてください」. The ISBN or code SHALL also be
typeable. The result SHALL say whether the volume or issue is owned, on a list
(with its status), waiting to be added, or not tracked: from the API when
online, from the cached data when offline. For a volume not tracked, the app
SHALL offer to add it. For an owned volume or issue, it SHALL offer to put
another copy in the cart, behind a confirmation (requirement "An owned volume
can be put in the cart again"). A listed copy's result SHALL be its card, as the
lists show it, with 「カゴに入れる」 (#268): one card per listed copy of the
volume or issue. The result SHALL show its ISBN or code once: in the card, when
a card follows.

For a 491 code (spec catalog/magazines, "Lookup by magazine code"):

- each catalogued issue with that code SHALL be shown as a volume's result is;
- an issue of a known magazine that is not catalogued SHALL be shown as that
  magazine's 月号 and year, not in the database (with the year stated as read
  for a code made before 2026). When it can be created, it SHALL have
  「欲しい」, which creates it (spec catalog/magazines, "Acting on an
  uncatalogued issue creates it"), and 「カゴに入れる」, which puts it on the
  会計 board as a line of its own, created when the purchase is recorded (spec
  catalog/purchases, "Lines that give a magazine code"); otherwise (a magazine
  numbered by 通巻) it SHALL have no button;
- any other 491 code SHALL be shown as 「データベースにありません」 (English
  "Not in the database"), with no add: adds use NDL's ISBN search, which does
  not cover magazine issues.

When the code matches more than one issue, 「カゴに入れる」 on any of its
results SHALL put an uncatalogued line of kind `magazine` on the 会計 board,
with the code filled in and its label the issue that result named (requirement
"Magazine codes on the 会計 board"). This SHALL hold even when one of the
readings is an issue that could be created.

The camera SHALL be on only while the scan view is shown: leaving the scan view
SHALL release the camera at once, and opening the scan view again SHALL ask for
it again, which may show the system's permission prompt (#332; this replaces
#277's one request per launch). The ISBN field SHALL start as `9784` with the
caret after it, SHALL be back at `9784` after each lookup, and SHALL have a
clear button (×) that empties it, so a 979 ISBN or a magazine code can be typed
whole (#279). A typed 13-digit entry SHALL be read as typed, so a 491 code SHALL
be accepted there. There SHALL be no toggle and no special reading of `9784`
followed by a code.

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

#### Scenario: Owned magazine issue scanned

- **WHEN** the owner scans `4912137390465`, the code of コミック百合姫
  2026年4月号, which has a `purchased` copy
- **THEN** the result shows コミック百合姫 2026年4月号 as owned, with
  「カゴに入れる」, which asks for confirmation before anything goes on the
  board

#### Scenario: Wanted magazine issue scanned offline

- **WHEN** an issue has a `want` copy and the owner scans its 491 code with no
  network
- **THEN** the result is that copy's card, from the cached data, with
  「カゴに入れる」

#### Scenario: Issue of a known magazine, not catalogued

- **WHEN** the owner scans `4912186330177`, no 体現形 has it, and
  まんがタイムきららキャラット has the 雑誌コード `18633`
- **THEN** the result shows まんがタイムきららキャラット 2027年1月号 as not in
  the database, with 「欲しい」 and 「カゴに入れる」 and no add

#### Scenario: An uncatalogued issue put in the cart

- **WHEN** the owner taps 「カゴに入れる」 on the uncatalogued
  まんがタイムきららキャラット 2027年1月号
- **THEN** the 会計 board lists まんがタイムきららキャラット 2027年1月号, and
  nothing is written to the database until the purchase is recorded

#### Scenario: A shared code's issue put in the cart

- **WHEN** the owner scans `4910137390348`, the code of both コミック百合姫
  2014年3月号 and 2024年3月号, taps 「カゴに入れる」 on the 2014年3月号 result,
  and confirms
- **THEN** the 会計 board gains an uncatalogued line of kind `magazine` with the
  code `4910137390348` and the label コミック百合姫 2014年3月号, and no line for
  either issue

#### Scenario: Issue of a magazine numbered by 通巻

- **WHEN** the owner scans `4912029930175`, no 体現形 has it, and Kiss (`02993`)
  numbers its issues like `613号`
- **THEN** the result shows Kiss 2027年1月号 as not in the database, with no
  「欲しい」, no cart button and no add

#### Scenario: Unknown magazine code

- **WHEN** the owner scans a valid 491 code whose 雑誌コード is no magazine's
- **THEN** the result shows 「データベースにありません」, with no add and no
  cart button

#### Scenario: Price bar under a magazine code

- **WHEN** one frame holds a 491 code and a 192 code
- **THEN** the 491 code is looked up, and no hint is shown

#### Scenario: Magazine code typed after clearing the default

- **WHEN** the owner taps × to empty the field, types `4912137390465`, and
  submits
- **THEN** `4912137390465` is looked up as a magazine code

#### Scenario: A ムック scanned

- **WHEN** the owner scans the two-tier 978… barcode of a ムック
- **THEN** it is looked up as an ISBN, as any volume is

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

#### Scenario: Add chosen offline

- **WHEN** the owner adds an ISBN with status `queued` with no network, and
  later returns to the app with a network
- **THEN** one add with that ISBN and status `queued` exists on the server

#### Scenario: A kept add's status set to research

- **WHEN** the owner sets a kept "not found" add's status to `research`
- **THEN** the add's status on the server is `research`, and it is still kept

### Requirement: Kept adds ask for the owner

The app SHALL show, beside the unsent count, how many adds are kept for a reason
other than "already tracked", plus the unlinked 出版社 names no kept add names
(requirement "Unlinked 出版社 names ask for the owner"), and the list of adds
SHALL show those adds first. The list of adds and the unlinked 出版社 names
SHALL be shown in 新刊, above its candidates (spec `client/triage-page`), and
not in 検索 (owner, Gate 2, 2026-12-21). Tapping the count SHALL show
新刊 at the unlinked 出版社 names when any is listed, else at the list of adds.
Both SHALL work with no network. Each add SHALL show what its record said when
the server has it (spec `catalog/volume-drafts`, "A kept add carries what its
record said"): the title with its volume, the creators and the 出版者, below the
add's own ISBN, title and note, which stay as the owner gave them. A record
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

#### Scenario: The count opens 新刊

- **WHEN** the app is shown 390 px wide on 買い物リスト with every request
  failing, one add is kept as "not found", and the owner taps the count of adds
  needing the owner
- **THEN** 新刊 is shown at the list of adds, that add's retry and withdraw are
  offered, and 検索 lists no adds

### Requirement: Sync repeats while an add waits for the worker

While the app is shown and visible, and at least one add the server has is
waiting for the processor (処理待ち), the app SHALL sync again by itself every
30 seconds, in the same way as 同期. It SHALL stop when no add waits, when the
app is hidden, or when the app leaves its signed-in view. It SHALL start again
on the next sync that finds an add waiting. While a retry of requirement "A sync
that ends offline is retried" is pending, that retry SHALL stand in for the
repeat, so that while an add waits, syncs stay at most 30 seconds apart; the
repeat resumes when a sync reaches the server or the retries end.

#### Scenario: Answer shown without 同期

- **WHEN** an add has been sent and reads 処理待ち, the server then keeps it as
  "not found", and 30 seconds pass with the app visible
- **THEN** the add reads 要確認 with reason 該当なし, and the owner tapped
  nothing

#### Scenario: Nothing waits, nothing repeats

- **WHEN** no add reads 処理待ち, the last sync reached the server, and 60
  seconds pass with the app visible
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

### Requirement: Buttons share one size; statuses are labels

Buttons that share a row SHALL have the same height, padding and corner radius,
across the app. Filter chips are excluded: they wrap so that long terms are not
cut off, so a chip can be taller than its neighbours. A copy's status shown on a
card SHALL read as text, with no border or background of its own, so that it
does not look like a button. A card SHALL NOT show the status `in cart` as text,
since its cart button says it; on the list, it SHALL NOT show `want` either. In
a scan's result, a card SHALL NOT show the status its verdict band names. 検索
shows every other status.

#### Scenario: A card's status and its cart button

- **WHEN** a scan's result shows a card for a `want` copy and a card for a
  `queued` copy of the same 体現形
- **THEN** the band reads 「買いたい」, the `want` card shows no status, the
  `queued` card's 「購入保留中」 has no border and no background, and each
  card's 「カゴに入れる」 is a button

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

### Requirement: An add's cover, when shown, is never stored

The app MAY show a cover image on an add's card. If it does, the image SHALL be
loaded only while the app is online, straight from its source by the add's ISBN,
and SHALL NOT be stored by the app on the add's account: neither precached nor
saved on the device because the add has that ISBN. An image the app has saved
for a listed copy with the same ISBN (requirement "Amazon images are kept for
offline use") MAY answer the add's request. No cover image from this source
SHALL be written to the catalogue (a 書影 row or the `cover_image` bucket). The
card SHALL keep the same layout whether or not the image loads, and SHALL show
no image when it fails or is a placeholder.

#### Scenario: No cover offline

- **WHEN** an add with an ISBN is listed while the app is offline
- **THEN** no image request is made, and the card has no image

#### Scenario: A placeholder is no cover

- **WHEN** the cover source answers an add's ISBN with a 1 × 1 placeholder
- **THEN** the card shows no image, and its height is the same as with a cover

#### Scenario: An add's cover is not saved

- **WHEN** an add whose ISBN no listed copy has shows its cover online, and the
  app then saves its images
- **THEN** the device holds no image for that ISBN

### Requirement: An owned volume can be put in the cart again

A lookup result for a volume the owner already has SHALL offer 「カゴに入れる」
(owner, 2026-12-18, after Gate 2). Tapping it SHALL ask for confirmation, saying
that the volume is already owned and asking whether to put another copy in the
cart, in one dialog, which SHALL also say how many of the ISBN are already in
this purchase when there are any. Only on confirmation SHALL the volume go on
the
会計 board as an ISBN-only line, working offline, and the board SHALL be shown;
cancelling SHALL change nothing. A volume that is not owned SHALL NOT offer it.
The line SHALL be recorded like any ISBN-only line, so its copy is a `duplicate`
(spec catalog/purchases).

#### Scenario: Cart an owned volume from the lookup, confirmed

- **WHEN** the lookup shows an owned volume, and the owner taps 「カゴに入れる」
  and confirms 「この巻はすでに持っています。もう一冊カゴに入れますか？」
- **THEN** the 会計 board is shown with an ISBN-only line for that volume,
  marked
  「複本」, and recording the purchase makes a new copy `duplicate`, with the
  owned copy unchanged

#### Scenario: Cart an owned volume from the lookup, cancelled

- **WHEN** the lookup shows an owned volume, and the owner taps 「カゴに入れる」
  and cancels the confirmation
- **THEN** the board has no new line, the lookup result is as it was, and
  nothing is queued

#### Scenario: One dialog when the volume is already in this purchase

- **WHEN** the volume is already on the board as an ISBN-only line, and the
  owner taps 「カゴに入れる」 on its lookup and confirms
- **THEN** the owner was asked once, and the board has two lines of it

### Requirement: Discount plans are managed in the app

The 会計 board SHALL let the owner create a discount program and change an
existing one, without Studio (owner, 2026-12-20, #341): its name (required), its
rate as a percentage (optional, above 0 and up to 100), and the stores it
covers, chosen from the recorded 小売店. 「新しいプラン…」 (English "New plan…")
in the plan menu SHALL open the form empty, and 「編集」 (English "Edit") beside
the menu SHALL open it with the chosen program's values. Saving SHALL need the
network: offline, the form SHALL say so and save nothing. A saved program SHALL
appear in the plan menu at once, and become the board's plan when the board's
store is the one store it alone covers, unless the owner has chosen a plan for
this receipt. A refused save (a name already used, a rate out of range) SHALL be
shown beside the form, with the values kept. The form SHALL also take the
program's notes (「メモ」 / "Notes"), saved with the rest, and its paid periods
(see "A plan's paid periods are entered in the plan form"). The app SHALL NOT
delete a program.

#### Scenario: A plan created at the board

- **WHEN** online, at Kinokuniya SF with no program covering it, the owner opens
  「新しいプラン…」, enters "Kinokuniya member" at 10% covering Kinokuniya SF,
  and saves
- **THEN** the plan menu lists "Kinokuniya member" and shows it as the board's
  plan, and the percentage is prefilled with 10

#### Scenario: A plan's rate set

- **WHEN** online, the owner chooses the Kinokuniya member program, which has no
  rate, opens 「編集」, sets 10% and saves
- **THEN** the program's rate is 10%, and the percentage is prefilled with 10

#### Scenario: Saving a plan offline

- **WHEN** with no network the owner saves a plan
- **THEN** the form says the network is needed, and nothing is saved or queued

#### Scenario: A plan name already used

- **WHEN** online, the owner saves a new plan named as an existing one
- **THEN** the form says the name is taken, and keeps what was typed

#### Scenario: A plan's notes entered

- **WHEN** online, the owner opens 「編集」 for the Kinokuniya member program,
  enters "card in wallet" as its notes and saves
- **THEN** the program's notes read "card in wallet", and opening 「編集」 again
  shows them

### Requirement: The 会計 board takes the receipt's number

The 会計 board SHALL take an optional receipt number, labelled
「レシート番号（任意）」 (English "Receipt no. (optional)"), under the date and
time. It SHALL be blank by default, SHALL NOT be prefilled or remembered for a
store, and SHALL be blank again after a purchase is recorded. The purchase SHALL
carry the number when one is given (spec catalog/purchases), and SHALL carry
none when it is blank. A purchase queued offline SHALL keep its number until it
is sent, and a purchase queued by an earlier version of the app, without a
number, SHALL be recorded with none. The purchases waiting to be sent, and a
refused purchase's receipt in the list of writes needing attention, SHALL show
the number with the store and time. 「ボードに戻す」 SHALL put the number back
on the board with the rest of the receipt.

When a purchase is refused because one at its store and time is already recorded
with the same number, or with none when it has none:

- with no number, the refusal and the board SHALL ask for the receipt's number,
  or else a different time;
- with a number, they SHALL say that a purchase with that store, time and number
  is already recorded, so the receipt may be recorded already.

After 「ボードに戻す」, the board SHALL hold that time and number invalid
together, and SHALL NOT let the purchase be recorded with both unchanged, until
the owner changes the time, the number or the store, or the board is reset.

#### Scenario: Two receipts in one second

- **WHEN** the owner records a purchase at a store with the time 14:05:09 and
  the number 0123, then a second purchase at the same store and time with the
  number 0124
- **THEN** both purchases are recorded, numbered 0123 and 0124

#### Scenario: No number given

- **WHEN** the owner leaves the receipt number blank and records a purchase
- **THEN** the purchase is recorded with no number, and the next receipt's
  number field is blank

#### Scenario: Numbered offline

- **WHEN** the owner records a purchase numbered 0123 with no network, and the
  network returns later
- **THEN** the purchase is recorded once, numbered 0123, and the waiting list
  showed 0123 until then

#### Scenario: A clash with no number, then numbered

- **WHEN** a purchase with no number is refused because one at its store and
  time with no number is recorded, and the owner taps 「ボードに戻す」
- **THEN** the board asks for the receipt's number or another time, and
  「購入を記録」 is disabled; once the owner enters the number 0124, the
  purchase can be recorded at the same time

#### Scenario: A clash with the same number

- **WHEN** a purchase numbered 0123 is refused because one at its store and time
  numbered 0123 is recorded
- **THEN** the list of writes needing attention says that receipt may be
  recorded already, and after 「ボードに戻す」 the board holds the time and the
  number 0123 invalid until one of them changes

#### Scenario: Old queued purchase

- **WHEN** a purchase queued by the earlier version of the app is sent after the
  app is updated
- **THEN** it is recorded once, with no number

#### Scenario: Label in English

- **WHEN** the owner switches the language to English
- **THEN** the field is labelled "Receipt no. (optional)"

### Requirement: The board asks when the receipt number is a member number

Before recording a purchase whose receipt number matches the member number of
the purchase's discount plan (both cleaned as the server cleans them, then
compared in upper case without white space or hyphens), the 会計 board SHALL ask
whether the number entered is the member number
(「会員番号ではありませんか？」 / "Is this your member number?"). Choosing to
correct it SHALL return to the board with the number field focused and nothing
recorded; choosing to record SHALL record the purchase with the number as
entered. The check SHALL work offline, from the plans and member numbers the app
holds. A purchase with no plan, or whose plan has no member number, SHALL never
be asked.

#### Scenario: The member number typed as the receipt number

- **GIVEN** the Kinokuniya program covers Kinokuniya SF and has the member
  number 1234 5678
- **WHEN** at Kinokuniya SF, with the Kinokuniya program as the board's plan,
  the owner enters 「12345678」 or 「1234 5678」 as the receipt number and
  records the purchase
- **THEN** the board asks 「会員番号ではありませんか？」, and records nothing
  until the owner chooses

#### Scenario: Corrected

- **WHEN** the owner chooses to correct it
- **THEN** the board returns with the receipt number field focused, and nothing
  is recorded or queued

#### Scenario: No plan, or a plan without a member number

- **WHEN** the owner enters any receipt number on a board whose plan is none, or
  is a program without a member number
- **THEN** the board does not ask

#### Scenario: Offline

- **GIVEN** the app is offline
- **WHEN** the owner enters the plan's member number as the receipt number
- **THEN** the board still asks

### Requirement: A plan's member number is entered with the plan

The plan form on the 会計 board (see "Discount plans are managed in the app")
SHALL take the plan's member number, as printed on the member card
(「会員番号（任意）」 / "Member no. (optional)"), with its name, rate and
stores, and SHALL save it with them, online, in the same save. Saving the form
with the member number blank SHALL remove it. When the board's plan has a member
number, the board SHALL show it with the plan, so it can be told from the
receipt's number; the board's check (see "The board asks when the receipt number
is a member number") SHALL use a saved number at once.

#### Scenario: Entered in the plan editor

- **GIVEN** the Kinokuniya program has no member number
- **WHEN** online, the owner opens 「編集」 for it, enters
  「１２３４ ５６７８」 as the member number and saves
- **THEN** the program's member number reads 「1234 5678」, the board shows it
  with the plan, and entering 「12345678」 as the receipt number asks
  「会員番号ではありませんか？」

#### Scenario: Cleared

- **WHEN** the owner clears the program's member number in the plan form and
  saves
- **THEN** the program has no member number, the board shows none, and it no
  longer asks for that number

### Requirement: A plan's paid periods are entered in the plan form

The plan form, opened with 「編集」 for a saved program, SHALL list the
program's paid periods, newest first, each with its first and last day, amount
and currency, and notes when it has them. Above the list it SHALL say when the
current period ends (the period that covers today), or, when the program has
periods and none covers today, that the membership has lapsed and on what day
the last one ended. A program with no periods SHALL show neither.

「次の期間を追加」 (English "Add next period") SHALL add a period to the form
prefilled one year on from the program's latest period: starting the day after
it ends, ending one year later less a day, with its amount and currency. With no
period yet, the new one SHALL start today and end one year later less a day, in
the board's currency, with no amount. The owner SHALL be able to change any
field before saving, and to edit or delete a listed period. A period refused
(one that overlaps another, ends before it starts, has no amount, or a fraction
of a yen) SHALL be shown beside the period, with the values kept. Periods SHALL
be saved online, as the rest of the form is: offline, the form SHALL say the
network is needed and save nothing. A new program SHALL be saved before its
first period can be added.

The device SHALL hold every program's paid periods with the other plan data, so
the form lists them and the board's check (see "The board says when the plan's
membership has lapsed") works offline.

#### Scenario: The periods listed with the current one's end

- **GIVEN** today is 2027-03-01 and the Kinokuniya member program has the
  periods 2025-12-19 to 2026-12-18 and 2026-12-19 to 2027-12-18, $25.00 each
- **WHEN** the owner opens 「編集」 for it
- **THEN** the form lists the 2026-12-19 period first, then the 2025-12-19 one,
  and says the current period ends 2027-12-18

#### Scenario: A lapsed membership in the form

- **GIVEN** today is 2028-01-10 and the program's latest period ends 2027-12-18
- **WHEN** the owner opens 「編集」 for it
- **THEN** the form says the membership lapsed after 2027-12-18

#### Scenario: The next period prefilled

- **GIVEN** the program's latest period is 2026-12-19 to 2027-12-18, $25.00
- **WHEN** the owner taps 「次の期間を追加」
- **THEN** a new period is offered from 2027-12-19 to 2028-12-18, $25.00, and
  saving it records that period

#### Scenario: The first period

- **GIVEN** today is 2026-12-21, the board is in dollars, and the program has no
  period
- **WHEN** the owner taps 「次の期間を追加」, enters $25.00 and saves
- **THEN** the program has the period 2026-12-21 to 2027-12-20, $25.00

#### Scenario: A mistaken period edited

- **WHEN** online, the owner changes a listed period's amount from $52.00 to
  $25.00 and saves
- **THEN** the period's amount is $25.00, and the list shows it

#### Scenario: A mistaken period deleted

- **WHEN** online, the owner deletes a listed period and saves
- **THEN** the program no longer has it, and the list no longer shows it

#### Scenario: An overlapping period refused in the form

- **WHEN** online, the owner adds a period that overlaps one already listed and
  saves
- **THEN** the form says the periods overlap, keeps what was typed, and nothing
  is saved

#### Scenario: Periods offline

- **WHEN** with no network the owner opens 「編集」 for a program with periods,
  then adds a period and saves
- **THEN** the form lists the periods, says the network is needed, and nothing
  is saved or queued

### Requirement: The board says when the plan's membership has lapsed

When the 会計 board's plan has paid periods and none of them covers the board's
purchase date (on the store's clock), the board SHALL say beside the plan that
the membership has lapsed, with the last day of the latest period ended before
that date. The plan SHALL stay chosen, stay the store's default, and still
prefill the percentage; recording the purchase SHALL NOT be refused or asked
about. A plan with no paid periods SHALL never show it, and neither SHALL a
purchase date before the plan's first period, since nothing had lapsed yet
(owner, Gate 2–3, 2026-12-20). Changing the purchase date, the plan, or the
plan's periods SHALL update it at once.

#### Scenario: Shopping under a lapsed membership

- **GIVEN** the Kinokuniya member program's latest period ends 2026-12-18, and
  the board's store is Kinokuniya SF, which it covers
- **WHEN** the board's purchase date is 2026-12-20
- **THEN** the board shows the Kinokuniya member plan, chosen, with a note that
  the membership lapsed after 2026-12-18

#### Scenario: Renewed at the register

- **GIVEN** the board shows the lapsed note for the Kinokuniya member plan on
  2026-12-20
- **WHEN** online, the owner adds the period 2026-12-20 to 2027-12-19 in the
  plan form and saves
- **THEN** the note is gone

#### Scenario: A past receipt inside an old period

- **GIVEN** the program's periods ended 2026-12-18
- **WHEN** the board's purchase date is set to 2026-12-04
- **THEN** no lapsed note is shown

#### Scenario: A purchase dated before the first period

- **GIVEN** the program's first period starts 2026-12-19
- **WHEN** the board's purchase date is set to 2026-12-04
- **THEN** no lapsed note is shown

#### Scenario: A plan with no fees

- **WHEN** the board's plan has no paid periods
- **THEN** no lapsed note is shown

### Requirement: A stand-in cover from Amazon

For a 体現形 copy with no stored main 書影 whose ISBN begins `978`, the app
SHALL load Amazon's cover image addressed by the ISBN's ISBN-10, sending no
Referer, and SHALL NOT request any other Amazon resource. An image whose natural
width and height are both at or below the placeholder's size SHALL count as no
image. The card SHALL mark a shown Amazon image as Amazon's. The app SHALL make
no Amazon request for a 体現形 with a stored main 書影, nor for an ISBN that
begins `979`, nor for a copy with no ISBN.

#### Scenario: Amazon image shown

- **WHEN** a listed copy's 体現形 has no 書影, its ISBN is 9784065460795, and
  Amazon's address for ISBN-10 4065460794 answers with a cover image
- **THEN** the card shows that image on its left, marked as Amazon's

#### Scenario: Placeholder counts as none

- **WHEN** Amazon's address for a copy's ISBN-10 answers with a 1×1 image
- **THEN** the card shows no image or placeholder on its left

#### Scenario: A stored cover wins

- **WHEN** a copy's 体現形 has a main 書影
- **THEN** the card shows the stored cover, and the app makes no request to
  Amazon for it

#### Scenario: No ISBN-10, no request

- **WHEN** a copy's ISBN begins `979`
- **THEN** the app makes no request to Amazon for it, and the card shows no
  cover

### Requirement: Amazon images are kept for offline use

After each refresh of the cached data, the app SHALL save, for every listed copy
that gets an Amazon request, the image Amazon returns, after the stored covers
and marks, and SHALL show the saved image with no network. A reply that counts
as no image SHALL NOT be kept, and the app SHALL ask Amazon about that ISBN
again no more than once a day. Saved Amazon images SHALL survive an update of
the app, and SHALL be pruned when no listed copy needs them. Saving Amazon
images SHALL NOT remove a saved stored cover or mark; when storage runs out,
saving SHALL stop and the image status line SHALL say so, as it does for stored
covers. The image status line's count SHALL include the Amazon images, with an
ISBN that has no image counted as done. Saved Amazon images SHALL be kept on the
device only: the app SHALL NOT write them to the catalogue (a 書影 row or the
`cover_image` bucket).

#### Scenario: Amazon image offline

- **WHEN** a refresh saved the Amazon image of a copy with no 書影, and the app
  is then opened with every request failing
- **THEN** the card shows that image

#### Scenario: Survives an app update

- **WHEN** an Amazon image has been saved, and a new version of the app is
  installed
- **THEN** the card shows the image with no network

#### Scenario: Stored covers first

- **WHEN** storage runs out while images are being saved
- **THEN** every stored cover saved before is still shown, and the header says
  storage ran out

#### Scenario: Pruned when no longer listed

- **WHEN** a copy whose Amazon image was saved is no longer listed after a
  refresh
- **THEN** its Amazon image is no longer kept on the device

#### Scenario: No image, asked again later

- **WHEN** Amazon answered with the placeholder for an ISBN, and the owner
  refreshes again within the same day
- **THEN** the app makes no new request to Amazon for that ISBN

### Requirement: The barcode reader is unchanged

Reading a printed ISBN SHALL NOT change how the scan view reads barcodes. Until
the owner chooses to read a printed ISBN, the app SHALL NOT load or run any text
recognition, and the barcode reader SHALL read the same codes, at the same frame
interval, with the same filters and the same two-read rule, as before this
change. When the owner leaves text reading, the barcode reader SHALL resume.

#### Scenario: Scanning loads no text recognition

- **WHEN** the owner opens the scan view and a barcode with ISBN 9784065460795
  is read twice in a row
- **THEN** the app shows that ISBN's result, and no text recognition has been
  loaded or run

#### Scenario: Barcodes again after text reading

- **WHEN** the owner reads a printed ISBN, returns to the scan view, and a
  barcode with another ISBN is read twice in a row
- **THEN** the app shows the barcode's result

### Requirement: An ISBN is found in text

Where the app takes an ISBN as text (the typed field, and text read from print),
it SHALL find every ISBN-13 beginning `978` or `979`, and every ISBN-10, in the
text: with or without a leading `ISBN`, with hyphens or spaces, in half-width or
full-width characters, with an ISBN-10's check character `X`. It SHALL accept a
candidate only when its check digit is right, SHALL convert an ISBN-10 to its
ISBN-13, and SHALL ignore what follows an ISBN in a 日本図書コード (the Cコード
and the price). It SHALL report each valid ISBN once.

#### Scenario: A 日本図書コード

- **WHEN** the text is `ISBN978-4-949999-16-8 C3000 ¥2000E`
- **THEN** the app finds 9784949999168 and nothing else

#### Scenario: An older ISBN-10

- **WHEN** the text is `ISBN4-06-546079-4`
- **THEN** the app finds 9784065460795

#### Scenario: A wrong check digit

- **WHEN** the text is `ISBN978-4-949999-16-0`
- **THEN** the app finds no ISBN, and says so

#### Scenario: Pasted into the typed field

- **WHEN** the owner pastes `ISBN978-4-949999-16-8 C3000 ¥2000E` into the ISBN
  field and looks it up
- **THEN** the app shows the result for 9784949999168

### Requirement: Read a printed ISBN on request

The scan view SHALL offer a control, separate from the barcode reader,
「文字で読む」 (English "Read printed ISBN"), that reads text from the camera
and finds the ISBNs in it (requirement "An ISBN is found in text"). With one
ISBN found, the app SHALL show the result a scanned ISBN gets. With more than
one, the owner SHALL choose which to look up. With none, the app SHALL say so,
and SHALL offer another try and the typed field. Reading a printed ISBN SHALL
work with no network once the app has been prepared for offline use.

#### Scenario: A printed ISBN read

- **WHEN** the owner chooses 「文字で読む」 and the camera's text holds
  `ISBN978-4-949999-16-8 C3000 ¥2000E`
- **THEN** the app shows the result for 9784949999168, as a scan of that ISBN
  would

#### Scenario: Two ISBNs read

- **WHEN** the text read holds two valid ISBNs
- **THEN** the app lists both and looks up the one the owner chooses

#### Scenario: Nothing read

- **WHEN** the text read holds no valid ISBN
- **THEN** the app says no ISBN was found, and offers another try and the typed
  field

#### Scenario: Printed ISBN read offline

- **WHEN** the app has been prepared for offline use, and the owner reads a
  printed ISBN with no network
- **THEN** the app finds the ISBN and shows its result from the cached data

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

### Requirement: A kept add is made from the book in the app

Making a kept add from the book (spec `catalog/volume-drafts`, "The owner
settles a kept add") SHALL ask for a 著作, a 巻次 and a 出版社. The 著作 SHALL
be chosen from those the owner follows, listed first, or found by searching the
titles of every 著作 with a ja 表現形. Choosing a 著作 SHALL prefill the 出版社
with that of its latest volume, which the owner may change to any 出版社 the app
holds. The 巻次 SHALL be typed, and SHALL be required. The form SHALL work with
no network, from the synced data, and the request SHALL go through the offline
write queue; a refusal SHALL be listed as needing attention with its reason.

#### Scenario: Made from the book offline

- **WHEN** the owner, with no network, makes a kept "not found" add with ISBN
  9784… from the book, choosing a followed 著作 from the list and typing 2, and
  later returns to the app with a network
- **THEN** the server's add is `added`, its 体現形 is 巻次 2 of that 著作 and
  awaits NDL, and the app shows the add as added

#### Scenario: Followed series first, 出版社 prefilled

- **WHEN** the owner opens the form for a kept add, and chooses a followed 著作
  whose latest volume's 出版社 is 秋田書店
- **THEN** the form listed the followed 著作 before any other, and its 出版社
  reads 秋田書店

#### Scenario: A 著作 found by title

- **WHEN** the owner searches part of the title of a 著作 that is not followed
- **THEN** that 著作 is offered, and can be chosen

#### Scenario: No 巻次, no request

- **WHEN** the owner chooses a 著作 and leaves the 巻次 empty
- **THEN** nothing is queued, and the form says the 巻次 is needed

#### Scenario: Refused when sent

- **WHEN** a queued request to make an add from the book is refused because
  another 体現形 now has its ISBN
- **THEN** the request is listed as needing attention, with the reason, and the
  add is still kept

### Requirement: A new 著作 is made from the book in the app

For a kept add that offers a new 著作 (spec `catalog/volume-drafts`, "A kept add
becomes a new 著作 the owner names"), the 本から作成 form SHALL offer
「新しい著作」 as its own button above the list of 著作 to choose from, apart
from the list, which carries its own heading. Choosing it SHALL show a title and
a 巻次, both editable and both required, and no 出版社: the record's 出版者
decides it. When the add carries the record its keep read, the title SHALL be
prefilled with the record's title proper, without an edition marker or a
subtitle, and with a trailing volume number split off, and the 巻次 with that
number. With no trailing number, the title SHALL be the title proper, and the
巻次 SHALL be empty. The form SHALL work with no network, and the choice SHALL
go through the offline write queue. The add SHALL show the owner's action until
the server's state replaces it, and a refusal SHALL be listed as needing
attention with its reason. For an add that does not offer a new 著作, the form
SHALL NOT offer it.

#### Scenario: The glued number split off

- **WHEN** the owner opens 本から作成 for an add kept as "ambiguous" with detail
  "volume unclear", whose record title is 「管狐のモナカ２」, and chooses
  「新しい著作」
- **THEN** the title reads 「管狐のモナカ」, the 巻次 reads 「2」, and no
  出版社 is asked for

#### Scenario: No trailing number

- **WHEN** the record title of such an add is 「試験 : 副題」, and the owner
  chooses 「新しい著作」
- **THEN** the title reads 「試験」, and the 巻次 is empty

#### Scenario: Chosen offline

- **WHEN** the owner, with no network, chooses 「新しい著作」 for such an add,
  keeps the prefilled title and 巻次, sends it, and later returns to the app
  with a network
- **THEN** the server's add is `queued` with that title and 巻次 chosen, and
  until then the app showed the action waiting

#### Scenario: A blank title, no request

- **WHEN** the owner clears the title and sends the form
- **THEN** nothing is queued, and the form says the title is needed

#### Scenario: Not offered for a not-found add

- **WHEN** the owner opens 本から作成 for an add kept as "not found"
- **THEN** the form offers the existing 著作 and not 「新しい著作」

### Requirement: A typed 巻次 is sent as its number

The 本から作成 form, for an existing 著作 or a new one, and the edition-run form
SHALL send a typed 巻次 that is a number written with 第, 巻, brackets or
leading zeros as that number, as the processor reduces a record's volume. Any
other 巻次 SHALL be sent as typed, after NFKC normalization and trimming.

#### Scenario: Leading zeros and 第…巻 are dropped

- **WHEN** the owner makes a kept add from the book under a 著作 that has 巻 2,
  typing 「02」, then another typing 「第２巻」
- **THEN** each request carries the 巻次 「2」, and no second 巻 2 is created

#### Scenario: Other forms are kept

- **WHEN** the owner types 「2.5」 or 「別巻」 as the 巻次
- **THEN** the request carries 「2.5」 or 「別巻」

### Requirement: The kept-add actions say 著作

The Japanese labels of the kept-add actions and their forms SHALL call the work
著作, never 作品: the separate-work action SHALL read 「別の著作」, its
confirmation 「別の著作として追加しますか？」, the 著作 search 「著作を検索」,
and the missing-著作 message 「著作を選んでください」. The English labels SHALL
stay as they are.

#### Scenario: Separate work in Japanese

- **WHEN** an add kept as "ambiguous" with detail "several works" is shown in
  Japanese, and the owner taps its separate-work action
- **THEN** the action read 「別の著作」, and the confirmation reads
  「別の著作として追加しますか？」

#### Scenario: English unchanged

- **WHEN** the same add is shown in English
- **THEN** the action reads "Separate work", and the confirmation reads "Add as
  a separate work?"

### Requirement: Unlinked 出版社 names ask for the owner

The app SHALL list the unlinked 出版社 variants (spec catalog/collection-model,
"A printed 出版社 name is a variant of a 出版社") with the kept adds, each
counted with them as needing the owner unless a kept add names it. Each SHALL
show its printed name and, when it has one, its suggested 出版社, which the
owner SHALL be able to confirm in one tap. The owner SHALL also be able to link
it to any other 出版社 the app holds, or to create a 出版社 for it, as on a kept
add's card. The variants SHALL be in the synced data, and these writes SHALL go
through the offline write queue. A linked variant SHALL NOT be listed.

#### Scenario: A suggested link confirmed

- **WHEN** the server has an unlinked variant 「ＫＡＤＯＫＡＷＡ」 suggesting
  角川書店, and the owner confirms it
- **THEN** the server's variant is linked to 角川書店, and the app no longer
  lists it

#### Scenario: Counted with the kept adds

- **WHEN** the server has one add kept as "not found" and one unlinked variant
  that no add names
- **THEN** the app counts two items needing the owner, and lists the variant
  with its printed name

#### Scenario: Another 出版社 chosen offline

- **WHEN** the owner, with no network, links an unlinked variant suggesting
  出版社 105 to 出版社 7 instead, then returns to the app with a network
- **THEN** the server's variant is linked to 出版社 7

### Requirement: Magazine codes on the 会計 board

A 491 code scanned or typed on the 会計 board SHALL add a line for the issue
when the code places exactly one issue (spec catalog/purchases, "Lines that give
a magazine code"): a catalogued issue, whose copy `in cart` or listed is taken,
else a new copy created when the purchase is recorded; or an issue of a known
magazine that is not catalogued and can be created, created when the purchase is
recorded. Every other 491 code (an unknown magazine, a 増刊, a magazine numbered
by 通巻, or a code that matches more than one issue) SHALL add an uncatalogued
line of kind `magazine` with the code filled in, and its label prefilled with
the magazine and 月号 when the code names them. The board SHALL NOT ask which
issue a shared code is.

#### Scenario: A listed issue scanned at the till

- **WHEN** コミック百合姫 2026年5月号 has a `want` copy and the owner scans its
  code on the 会計 board
- **THEN** the board lists that copy, and recording the purchase makes it
  `purchased`

#### Scenario: An owned issue bought again

- **WHEN** the owner scans the code of an issue whose only copy is `shelved`
- **THEN** the board lists the issue, and recording the purchase creates a
  second copy, recorded as an ISBN line's second copy would be

#### Scenario: A shared code at the till

- **WHEN** the owner scans a code that two issues ten years apart share
- **THEN** the board adds an uncatalogued line of kind `magazine` with that
  code, its label the magazine and the 月号 the code reads as, and asks nothing

#### Scenario: Unknown magazine code at the till

- **WHEN** the owner scans a valid 491 code whose 雑誌コード is no magazine's
- **THEN** the board adds an uncatalogued line of kind `magazine` with that code

### Requirement: The app reopens on 新刊 when it was shown last

The app SHALL remember, on the device, which view was last shown. At the next
launch it SHALL open on 新刊 if 新刊 was last shown, and on the 会計 board if
the board was last shown while a receipt was being entered there: the board kept
on the device (The 会計 board is kept across a reload) holds a line, or a field
of the receipt that the owner has set other than the store and the plan.
Otherwise it SHALL open on 買い物リスト. Opening `/shop/#triage` SHALL show
新刊, whatever was last shown. The choice SHALL be remembered as a view is
shown, not after the device's other writes, so an app closed straight after a
view is chosen still follows that choice at the next launch: 新刊 if it was
新刊, the 会計 board if it was the board while a receipt was being entered, and
買い物リスト for any other view (owner, 2026-12-22).

#### Scenario: The iPad reopens on 新刊

- **WHEN** the owner shows 新刊, closes the app and launches it again
- **THEN** 新刊 is shown

#### Scenario: The address names 新刊

- **WHEN** 買い物リスト was last shown and the app is opened at `/shop/#triage`
- **THEN** 新刊 is shown

#### Scenario: The app reopens on 会計 while a receipt is entered

- **WHEN** the owner is entering a receipt on the 会計 board, with a line on it
  and its price typed, and the app is reloaded
- **THEN** the 会計 board is shown, with the receipt as it was

#### Scenario: Otherwise the app opens on the shopping list

- **WHEN** the 会計 board was last shown with no line on it and nothing of a
  receipt typed, and the app is opened at `/shop/`
- **THEN** 買い物リスト is shown

#### Scenario: Closed straight after choosing a view

- **WHEN** 新刊 is shown, the owner chooses the 会計 board, with no receipt
  being entered there, while the app is still writing other data on the device,
  and closes the app at once
- **THEN** at the next launch 買い物リスト is shown

### Requirement: A sync that ends offline is retried

While the app's signed-in view is shown and the page is visible, a sync that
ended offline, and a launch that found no network, SHALL be retried by the app
itself after 2, 5, 15 and 30 seconds, each retry waiting for the one before to
end offline. While the browser reports itself offline, the retries SHALL wait
and send nothing, without using up a delay; the network's return (the `online`
event) syncs. After the last retry the app SHALL send nothing more until the
next sync from another trigger (opening the app, a return to the foreground, the
network back, a pull, 同期, a write, or the repeat of requirement "Sync repeats
while an add waits for the worker"), which starts the retries again from the
first if it ends offline. Retries SHALL stop when the page is hidden or the app
leaves its signed-in view. A retry that reaches the server SHALL end as any sync
does: the status pill no longer reads オフライン, and the list and 新刊 are
refreshed.

#### Scenario: Launch while the first requests fail

- **WHEN** the app, used online at `aal2`, is opened while the browser reports
  itself online, its first requests fail, and later requests succeed, with no
  `online` event and no tap
- **THEN** it says it is offline, then within seconds no longer does, and the
  list shows a change made on the server meanwhile

#### Scenario: Return to the foreground while the first requests fail

- **WHEN** the app returns to the foreground, the sync that starts fails for
  want of an answer, and later requests succeed
- **THEN** it no longer says it is offline within seconds, with no tap

#### Scenario: A launch that found no network

- **WHEN** the app is opened while the browser reports itself offline, and the
  browser later reports itself online with no `online` event
- **THEN** it shows the cached list and says it is offline, then within seconds
  no longer does

#### Scenario: Hidden, no retry

- **WHEN** a sync has ended offline and the app is hidden
- **THEN** the app sends no request while it stays hidden

#### Scenario: Retries stop after the last delay

- **WHEN** every request keeps failing
- **THEN** the app retries after 2, 5, 15 and 30 seconds, and then sends no
  request until the next trigger

### Requirement: The header names the view

The header SHALL show the name of the view shown: 買い物リスト, 検索, 会計,
購入履歴, 新刊 (with its count), スキャン or 同人誌を登録, and 「漫画女神」
only on the sign-in views. A view's own heading SHALL stay in the page for
assistive technology and SHALL NOT be drawn.

#### Scenario: The bar follows the view

- **WHEN** the owner chooses 会計 in the menu
- **THEN** the header reads 「会計」, and no other heading reading 「会計」 is
  visible on the page

#### Scenario: The entry form's name

- **WHEN** the owner taps 「同人誌を登録」 in the market preset
- **THEN** the header reads 「同人誌を登録」 (English "Add doujinshi")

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

### Requirement: A scan's result leads with its verdict

Every lookup result (a scan, a typed ISBN or code, or a printed ISBN read) SHALL
open with one verdict band naming what the collection holds: 「所蔵済み」, the
listed copies' status
(「カゴの中」 first), 「追加待ち」, 「記録あり（リスト外）」,
「未登録」, 「未登録の号」 or 「データベースにありません」. Each verdict SHALL
have its own icon, and 所蔵済み, a listed status, カゴの中, 未登録 and the rest
SHALL differ in fill as well as hue. A result with no card SHALL show its title,
when known, before its ISBN or code, which SHALL be in regular weight.

#### Scenario: Owned

- **WHEN** the owner scans the ISBN of a 体現形 with a `shelved` copy
- **THEN** the result's first element is a band reading 「所蔵済み」 with its
  icon, followed by the title, then the ISBN in regular weight

#### Scenario: Wanted

- **WHEN** the owner scans the ISBN of a 体現形 with a `want` copy
- **THEN** the band reads 「買いたい」 with an icon unlike 所蔵済み's, and the
  copy's card follows it

#### Scenario: In the cart at the till

- **WHEN** a 体現形 has one copy `in cart` and one `want`, and the owner scans
  its ISBN
- **THEN** the band reads 「カゴの中」

#### Scenario: Untracked

- **WHEN** the owner scans an ISBN that no 体現形 or add has
- **THEN** the band reads 「未登録」, and the ISBN is the first line under it

#### Scenario: Told apart without colour

- **WHEN** the results for an owned, a wanted, an in-cart and an untracked
  volume are shown in turn
- **THEN** each band's icon differs from the other three, and the owned, wanted
  and untracked bands differ in background as well

### Requirement: An owned result says what is owned

An owned result SHALL show, after its ISBN, the statuses of the owned copies,
each named once, in the order of the status enum, with 「×N」 when N copies,
more than one, have it. It SHALL come from the lookup's copy statuses, so it
SHALL show offline as online.

#### Scenario: Two on the shelf, one in a box

- **WHEN** the owner scans the ISBN of a 体現形 with two `shelved` copies and
  one `boxed` copy
- **THEN** the result reads 「本棚 ×2 · 箱詰」 under its band

#### Scenario: Owned copies offline

- **WHEN** the same ISBN is typed with no network
- **THEN** the result reads the same, from the cached data

### Requirement: An add's status is a segmented control

The add's status choice, in a scan's result and in the add form, SHALL be one
segmented control of the three statuses an add may carry, with exactly one
pressed. 「追加」 SHALL be the only filled control in an untracked result.

#### Scenario: The choice and the add

- **WHEN** the result for an untracked ISBN is shown 320 px wide, in Japanese
  and then in English
- **THEN** the three statuses are on one row, each on one line, 「買いたい」 is
  pressed, and 「追加」 is the only control in the result with a background fill

### Requirement: The result follows the ISBN row

「文字で読む」 SHALL be drawn over the camera's picture, and the ISBN field's
caption SHALL be kept for assistive technology but not drawn, so that the ISBN
row follows the camera and the result follows the ISBN row. At a viewport 390 ×
844, a result for an owned volume, or for a volume with one listed copy, SHALL
end above the bottom of the viewport, its action included.

#### Scenario: A wanted volume's result in view

- **WHEN** the owner scans, at 390 × 844 with the camera shown, the ISBN of a
  体現形 with one `want` copy
- **THEN** the band, the card and its 「カゴに入れる」 are all inside the
  viewport, without scrolling

#### Scenario: Reading text

- **WHEN** the owner chooses 「文字で読む」
- **THEN** the camera and the control are hidden, and the text field is shown,
  as today

### Requirement: An owned result shows its cover and mark

A lookup result for an owned or known volume (no card) SHALL show the
体現形's main 書影 small on the left, else Amazon's image for a 978 ISBN
(requirement "A stand-in cover from Amazon"), and its effective 結合商標 small
on the right, as a card does. Each SHALL be read from the device when saved
there (requirement "Owned covers are kept on the device"), else from the
network; with neither, its place SHALL be empty, with no placeholder. Tapping
either SHALL show it full size.

#### Scenario: Owned, online

- **WHEN** the owner scans, online, the ISBN of an owned 体現形 that has a main
  書影 and whose シリーズ has a mark
- **THEN** the result shows the cover on its left and the mark on its right,
  under its band

#### Scenario: Owned, offline, not saved

- **WHEN** the same ISBN is typed with no network, and the device has neither
  image saved
- **THEN** the result shows no image and no placeholder, and its band, title and
  ISBN as online

#### Scenario: Owned, offline, saved

- **WHEN** an owned 体現形's cover and mark have been saved on the device, and
  its ISBN is typed with no network
- **THEN** the result shows both, as online

### Requirement: Owned covers are kept on the device

The ☰ menu's storage line SHALL offer 「表紙を保存」, which starts saving on
the device, at the size list copies use, the main 書影 of every owned 体現形 and
every mark the ownership snapshot names, one at a time. The app SHALL NOT start
this first fill by itself. Once the owner has started it, each later sync SHALL
save those not yet saved, so a fill stopped by a reload or by going offline
resumes. Before the first fill the app SHALL ask the browser for persistent
storage, and it SHALL stop saving, and say so in the storage line, when the
browser's storage estimate leaves too little room. A saved image SHALL be
dropped only when neither the ownership snapshot nor any list copy names it.

#### Scenario: Not started by itself

- **WHEN** the app syncs online and the owner has never chosen 「表紙を保存」
- **THEN** no owned cover is fetched for saving

#### Scenario: Saved after a sync

- **WHEN** the owner has chosen 「表紙を保存」 before, the app syncs online, and
  an owned 体現形 with a main 書影 has no saved cover
- **THEN** its cover is saved on the device afterwards

#### Scenario: Resumed after a reload

- **WHEN** the fill has saved some covers, the app is reloaded, and it syncs
  online
- **THEN** it saves the remaining covers and fetches none of the saved ones
  again

#### Scenario: A list copy keeps its cover

- **WHEN** a cover is no longer named by the ownership snapshot but a copy on a
  list still uses it
- **THEN** the saved cover is kept

#### Scenario: Not enough room

- **WHEN** the browser's estimate leaves less room than the images to save need
- **THEN** no more are saved, the storage line says so, and owned results fall
  back to the network

### Requirement: Adding a line leaves the owner's typing where it is

After 「＋ その他の明細」 adds an uncatalogued line to the 会計 board, the focus
SHALL go to the new line's 品名 only if the owner has not moved it since the
tap. If the owner has gone on to another field while the line was being added,
the focus SHALL stay in that field, and what the owner types SHALL go into it
(#441).

#### Scenario: The new line takes the focus

- **WHEN** the owner taps 「＋ その他の明細」 and does nothing else
- **THEN** the focus is in the new line's 品名

#### Scenario: The owner has moved on

- **WHEN** the owner taps 「＋ その他の明細」, taps the tax before the new line
  is drawn, and types 90
- **THEN** the tax holds 90, the new line's 品名 is blank, and the focus is
  still in the tax

### Requirement: The 会計 board is kept across a reload

The 会計 board SHALL keep on the device, as the owner types, every field of the
receipt being entered: the store, the date and time, the currency, the receipt
number, the discount plan and its percentage, the receipt total, the tax and its
rate, 「価格は税抜」, 「免税」, 「持ち帰り済み」, each line's price and
discount, and each uncatalogued line's kind, quantity, label and code. When the
app is reloaded, the board SHALL show them again as they were, and a field the
owner had typed in SHALL be the owner's again (#445). A field the owner had not
set SHALL take its default or calculated value again, as before the reload. Once
the purchase is recorded, or the board is cleared with 「会計をクリア」, the
board SHALL keep nothing of that receipt.

#### Scenario: A receipt kept across a reload

- **WHEN** at a chosen store, the owner enters a price of ¥660 on a copy line,
  adds an uncatalogued line 「レジ袋」 at ¥11, enters a receipt total of ¥1,000
  and the receipt number 1234, ticks 「持ち帰り済み」, types a tax of 90 without
  leaving the field, and the app is reloaded
- **THEN** the 会計 board shows the same store, the copy line at ¥660, the line
  「レジ袋」 at ¥11, the total ¥1,000, the tax ¥90, the number 1234, and
  「持ち帰り済み」 ticked

#### Scenario: Calculated fields stay calculated

- **WHEN** at Kinokuniya SF, in dollars with prices excluding tax, the board has
  prefilled a tax of $1.63 and a rate of 8.633 from lines of $11.99 less $1.20
  and $8.99 less $0.90 and a receipt total of $20.51; the app is reloaded; and
  the owner then changes the total to $21.51
- **THEN** after the reload the tax showed $1.63 and the rate 8.633, marked
  「計算値」, and after the change the tax shows $2.63

#### Scenario: Nothing kept once recorded or cleared

- **WHEN** the owner enters a receipt total of ¥1,000 and records the purchase,
  the app is reloaded, the owner enters a total of ¥2,000 on the next receipt
  and clears the board with 「会計をクリア」, and the app is reloaded again
- **THEN** the board's total is blank after each reload

### Requirement: Shopping presets, the market for 同人誌

The app SHALL offer three presets, each listing the copies with the statuses
below, plus copies `in cart`:

- **want list:** `want`, grouped by 出版社, then シリーズ (shown as レーベル),
  then 著作, in 巻次 order;
- **used bookstore:** `want`, `queued`, `research` and `out of print`, grouped
  by 出版社, then 著作, in 巻次 order;
- **market:** no book copy but those `in cart`, listed first in one group of
  their own, by 出版社, then 著作, in 巻次 order; then the wanted and `pending`
  同人誌 copies grouped by サークル, the `pending` ones after the wanted ones in
  each サークル and showing their status.

No preset SHALL list a copy that is `proxy request` or `ordered`.

#### Scenario: Committed copies never listed

- **WHEN** one copy is `want`, one is `proxy request` and one is `ordered`
- **THEN** the want list and used bookstore presets list the `want` copy, and no
  preset lists the other two

#### Scenario: Want list in shelf order

- **WHEN** wanted copies belong to two 出版社, and one 出版社's copies are in
  two シリーズ
- **THEN** the want list groups them by 出版社, then by シリーズ, with each
  著作's copies in 巻次 order

#### Scenario: Out of print at the used bookstore

- **WHEN** a copy is `out of print`
- **THEN** the used bookstore preset lists it, and the want list and market
  presets do not

#### Scenario: Queued at the used bookstore

- **WHEN** a copy is `queued`
- **THEN** the used bookstore preset lists it, and the want list does not

#### Scenario: Wanted doujinshi at the market

- **WHEN** a 同人誌 has a `want` copy
- **THEN** the market preset lists it under its サークル, and the want list does
  not

#### Scenario: An announced 同人誌 at the market

- **WHEN** a サークル has one 同人誌 with a `pending` copy and one with a `want`
  copy
- **THEN** the market preset lists both under that サークル, the `pending` one
  after the `want` one and marked with its status, and the want list lists
  neither

#### Scenario: The market lists no wanted book

- **WHEN** a book has a `want` copy, and a 同人誌 has a `want` copy
- **THEN** the market preset lists the 同人誌 and not the book, and a title
  search still finds the book

#### Scenario: A book in the cart is listed at the market

- **WHEN** a book's copy is `in cart`, and a 同人誌 has a `want` copy
- **THEN** the market preset lists the book's copy in a group
  headed 「カゴの中」, above the 同人誌's サークル group

#### Scenario: 同人誌 still grouped by サークル

- **WHEN** two サークル each have a 同人誌 with a `want` copy, and a book's copy
  is `in cart`
- **THEN** the market preset lists each 同人誌 under its own サークル's heading,
  the two サークル in サークル order, both after the cart group

### Requirement: A 同人誌 is entered from the market

The market preset and circle browsing SHALL offer 「同人誌を登録」 (English "Add
doujinshi"), which opens a view of its own taking a title (required), one or
more サークル in order, an event and its 回次 (optional), whether the book is a
既刊, a 成人指定 (required), a date, a cover photo (optional) and the copy's
status. The form SHALL work with no network, from the synced data:

- a サークル SHALL be found by name, reading or romanized name, as circle
  browsing finds one, and 「新しいサークル…」 (English "New circle…") SHALL take
  a name and a reading (both required) and a romanized name (optional). Hiragana
  typed in the reading SHALL be converted to katakana, and a reading the reading
  rules still refuse SHALL be refused on the device. A circle created this way
  SHALL be offered by later entries on the device, and every entry naming it
  SHALL send the same new circle, so the server creates it once. With no circle
  chosen, the 同人誌 SHALL be recorded under the unknown stand-in;
- the event SHALL be chosen from the held 即売会, with the 回次 typed as a
  number above zero. The 即売会 and 回次 last used on the device SHALL be
  prefilled. The form SHALL NOT create a 即売会;
- the date SHALL be a day of the event: when the chosen iteration has a
  schedule, the form SHALL offer its days from first to last, today chosen when
  it is one of them and the first day otherwise; with no schedule, or no event,
  it SHALL take any date, today by default;
- the 成人指定 SHALL offer the four held values by their informal names and
  SHALL have none chosen until the owner chooses one;
- the status SHALL be `pending`, `want`, `purchased` or `shelved`: `purchased`
  by default when the date is today, `want` otherwise. A `purchased` copy SHALL
  take the date as its purchase date, with no 購入;
- the date SHALL also be the 同人誌's publication date, unless 「既刊」 (English
  "Back issue") is on: then the 同人誌 SHALL have no publication date. Switching
  「既刊」 on SHALL clear the event; the owner MAY then choose the event the
  同人誌 was first sold at, if known. 「既刊」 SHALL stay on whether or not an
  event is chosen, and the date SHALL stay the purchase date.

When the synced data holds a 同人誌 with the same title (after NFKC
normalization and case folding) and the same first circle, the form SHALL show
it before sending, and SHALL let the owner use it instead (requirement "A held
同人誌 is marked bought at the event") or send the entry anyway. Sending SHALL
put the entry in the offline write queue under a new operation id. Until the
server's data replaces it, the new 同人誌 SHALL show at once in circle browsing,
and in the market preset when its copy is wanted, marked as waiting to be sent
and with no 「購入済みにする」. A refused entry SHALL be listed as needing
attention with its reason, like every queued write.

#### Scenario: Entered offline at the event

- **WHEN** on 2026-12-30, with no network, the owner enters 「冬の本」 by the
  cached サークル 「ぱんだ亭」 at コミックマーケット 109, 成人指定 All ages,
  leaving the date and status as prefilled, and the network returns later
- **THEN** the status was `purchased` and the date 2026-12-30; circle browsing
  lists 「冬の本」 as owned at once; after the network returns, one 同人誌
  「冬の本」 exists with a `purchased` copy dated 2026-12-30, no 購入 was
  written, and no write is waiting

#### Scenario: The event's days are offered

- **WHEN** an iteration's schedule runs three days, 2030-08-10 to 2030-08-12,
  today is 2030-08-11, and the owner chooses that iteration
- **THEN** the date offers 2030-08-10, 2030-08-11 and 2030-08-12, with
  2030-08-11 chosen

#### Scenario: Today outside the schedule

- **WHEN** the same three-day iteration is chosen on 2030-08-20
- **THEN** the date offers its three days, with 2030-08-10 chosen, and the
  status defaults to `want`

#### Scenario: No schedule, today by default

- **WHEN** the chosen iteration has no schedule
- **THEN** the date reads today, and any date can be chosen

#### Scenario: An announced book entered before the event

- **WHEN** the owner enters a 同人誌 for コミックマーケット 110, chooses a date
  in the future and the status `pending`
- **THEN** the status was `want` by default before the owner chose `pending`,
  and once sent its copy is `pending`, with no purchase date

#### Scenario: A new circle offline

- **WHEN** the owner, with no network, chooses 「新しいサークル…」, types
  「ねこ工房」 and the reading 「ネココウボウ」, and sends an entry under it
- **THEN** circle browsing finds 「ねこ工房」 at once, and after the network
  returns one サークル 「ねこ工房」 exists, linked to the new 同人誌

#### Scenario: Two entries share a new circle

- **WHEN** the owner, with no network, sends one entry under a new circle
  「ねこ工房」, then a second entry choosing the 「ねこ工房」 the form now
  offers, and the network returns
- **THEN** one サークル 「ねこ工房」 exists, linked to both new 同人誌

#### Scenario: A hiragana reading is converted

- **WHEN** the owner types the reading 「ねここうぼう」 for a new circle
- **THEN** the reading reads 「ネココウボウ」, and the entry can be sent

#### Scenario: A 既刊's date is its purchase date

- **WHEN** on 2026-12-30 the owner enters a 同人誌 with 「既刊」 on, the date
  left as today and the status `purchased`
- **THEN** the event is empty (the owner may choose the event it was first sold
  at, which changes neither 「既刊」 nor the date), and once sent the 同人誌 has
  no publication date and its copy is `purchased` with a purchase date on
  2026-12-30

#### Scenario: A reading the rules refuse

- **WHEN** the owner types the reading `neko` for a new circle
- **THEN** the form says the reading needs katakana, and nothing is queued

#### Scenario: No rating, no request

- **WHEN** the owner fills in the title and circle and chooses no 成人指定
- **THEN** nothing is queued, and the form says the 成人指定 is needed

#### Scenario: The event is remembered

- **WHEN** the owner has sent an entry at コミックマーケット 109 and opens the
  form again
- **THEN** the event reads コミックマーケット and the 回次 reads 109

#### Scenario: A refused entry is kept for attention

- **WHEN** a queued entry is refused because its new circle's reading is refused
  by the server
- **THEN** the entry leaves the queue and is listed as needing attention with
  the reason, and its photo is still on the device

### Requirement: A held 同人誌 is marked bought at the event

A wanted or `pending` 同人誌 copy, on its market card, in circle browsing, or
offered by the entry form as already held, SHALL offer 「購入済みにする」
(English "Mark bought"), which takes a date (prefilled as the entry form's date
is) and sets the copy to `purchased` with that date as its purchase date, with
no 購入. It SHALL change the copy only if the copy still has the status the app
showed; a copy whose status changed elsewhere SHALL be listed as needing
attention and SHALL NOT be changed. It SHALL work offline, through the write
queue.

#### Scenario: A wanted book bought offline

- **WHEN** on 2026-12-30, with no network, the owner taps 「購入済みにする」 on
  the market card of a `want` 同人誌 copy, keeps the date, and the network
  returns later
- **THEN** the card leaves the market preset at once, and after the network
  returns the copy is `purchased` with a purchase date on 2026-12-30, and no
  購入 exists for it

#### Scenario: Offered from the entry form

- **WHEN** the owner enters 「冬の本」 by 「ぱんだ亭」, the synced data holds it
  with a `want` copy, and the owner chooses to use the held one
- **THEN** no entry is queued, and that copy becomes `purchased` with the form's
  date

#### Scenario: An entry waiting to be sent can't be marked bought

- **WHEN** the owner has entered a `want` 同人誌 with no network, and it shows
  in the market preset
- **THEN** its card says it is waiting to be sent, and offers no
  「購入済みにする」

#### Scenario: Already shelved elsewhere

- **WHEN** the owner marks bought a copy the app showed as `want`, but it is
  already `shelved` in the database
- **THEN** the copy stays `shelved`, and the write is listed as needing
  attention

### Requirement: An adult cover photo is blurred in the form

When the form's 成人指定 is 成人向け（性） or 成人向け（暴力）, its cover photo
SHALL be shown blurred. A tap on it SHALL show it clear, and a second tap SHALL
blur it again (owner, 2026-12-24, #514). It SHALL be blurred again whenever the
成人指定 or the photo changes. With any other 成人指定, or none chosen, the
photo SHALL be shown clear.

#### Scenario: Blurred once R-18 is chosen

- **WHEN** the owner has taken a cover photo and chooses R-18
- **THEN** the photo is blurred, and a tap shows it clear

#### Scenario: A second tap blurs it again

- **WHEN** the owner has tapped a blurred R-18 photo to show it clear
- **THEN** a second tap blurs it again

#### Scenario: All ages is clear

- **WHEN** the owner has taken a cover photo and chooses All ages
- **THEN** the photo is shown clear

### Requirement: An entered 同人誌's cover photo is uploaded after it

The form SHALL take a cover photo from the camera or the photo library, and
SHALL show it in the form. Before keeping it, the app SHALL reduce the photo on
the device to a stored size the design sets, as PNG, JPEG or WebP. The photo
SHALL wait on the device, surviving closing the app, until its entry is
recorded; it SHALL then be uploaded to the 同人誌 cover bucket and attached to
the 同人誌 as its cover (spec catalog/doujinshi), and only then removed from the
device. An upload that fails SHALL be retried on the write queue's triggers. If
the photo is no longer on the device when the entry is sent, the entry SHALL be
sent without a cover, and the app SHALL say that the photo was lost, naming
the 同人誌. The app SHALL count photos waiting with the waiting writes.

#### Scenario: Photo taken offline, uploaded later

- **WHEN** the owner, with no network, enters a 同人誌 with a cover photo,
  closes the app, and opens it again with a network
- **THEN** the 同人誌 has one main cover in the 同人誌 cover bucket, and the
  device holds no waiting photo

#### Scenario: No upload before the entry

- **WHEN** an entry with a photo is waiting in the queue
- **THEN** no object for it is stored in the bucket until the entry is recorded

#### Scenario: A failed upload is retried

- **WHEN** the entry is recorded and the photo's upload fails, and the owner
  then pulls down to sync
- **THEN** the photo is uploaded and attached, once

#### Scenario: A photo lost before sending

- **WHEN** the owner sends an entry whose photo is no longer on the device
- **THEN** the entry is sent with no cover, and the app says that the photo was
  lost, naming the 同人誌

### Requirement: A 同人誌 marked bought is put back to 買いたい

An owned 同人誌 with a `purchased` copy the server knows, in circle browsing and
in title search's results, SHALL offer 「買いたいに戻す」 (English "Back to
Want"). One tap SHALL set that copy to `want` with no purchase date, and SHALL
show it at once: the 同人誌 shows as wanted, with 「購入済みにする」, and its
card returns to the market preset. It SHALL work offline, through the write
queue, and SHALL change the copy only if it is still `purchased` and on no 購入.
A copy that changed elsewhere, or that is on a 購入, SHALL be listed as needing
attention, saying why in the app's language, and SHALL NOT be changed.

When the 「購入済みにする」 write for that copy is still waiting to be sent and
no send is under way, 「買いたいに戻す」 SHALL instead drop that write, so
nothing is sent and the copy shows the status it had before. A 同人誌 still
waiting to be sent, a `shelved` copy and a book copy SHALL NOT offer
「買いたいに戻す」.

#### Scenario: A mistaken tap put right online

- **WHEN** the owner marks bought the `want` copy of 「冬の本」 in circle
  browsing, and later taps 「買いたいに戻す」 on it there
- **THEN** 「冬の本」 shows as 買いたい with 「購入済みにする」 at once, and
  after the next sync the copy is `want` with no purchase date, and no write is
  waiting

#### Scenario: Offered in title search

- **WHEN** the owner searches for 「冬の本」, whose copy is `purchased`
- **THEN** its result offers 「買いたいに戻す」

#### Scenario: Undone before it was sent

- **WHEN** with no network the owner marks bought the `want` copy of 「冬の本」,
  then taps 「買いたいに戻す」 on it, and the network returns later
- **THEN** no write was waiting after the tap, and the copy is still `want` with
  no purchase date in the database

#### Scenario: Undone offline after it was sent

- **WHEN** 「冬の本」's copy is `purchased` in the database, the owner taps
  「買いたいに戻す」 with no network, and the network returns later
- **THEN** one write was waiting until then, and afterwards the copy is `want`
  with no purchase date

#### Scenario: Bought at 会計

- **WHEN** the owner taps 「買いたいに戻す」 on a 同人誌 whose `purchased` copy
  is a line of a 購入 recorded at 会計
- **THEN** after the sync the copy is still `purchased`, and the write is listed
  as needing attention, saying the copy is on a 購入

#### Scenario: Not offered on a shelved copy

- **WHEN** circle browsing shows a 同人誌 whose only copy is `shelved`
- **THEN** it offers no 「買いたいに戻す」

### Requirement: A card marked bought is put back from the undo bar

After 「購入済みにする」 on a 同人誌's card in the shopping list marks its copy
bought, the app SHALL show a bar reading 「購入済みにしました」 (English "Marked
bought") with a 「買いたいに戻す」 ("Back to Want") button, announced to
assistive technology as a polite status. The bar SHALL sit at the bottom of the
screen, clear of the device's home indicator and not covering the scan button.
It SHALL hide 8 seconds after it was shown, except that the time SHALL NOT run
out while the bar has focus or is being touched; it SHALL also hide when its
button is tapped or another view is shown.

Tapping 「買いたいに戻す」 on the bar SHALL put that copy back to 買いたい
exactly as 「買いたいに戻す」 in 検索 does, online or offline, and its card
SHALL return to the shopping list at once. Only one bar SHALL be shown: a second
mark while it is shown SHALL replace it, and the bar SHALL then put back only
the latest copy marked. A mark made in 検索 SHALL NOT show the bar.

#### Scenario: Put back from the bar online

- **WHEN** the owner taps 「購入済みにする」 on the market card of the `want`
  copy of 「冬の本」, keeps the date, and taps 「買いたいに戻す」 on the bar
- **THEN** the bar read 「購入済みにしました」 as a status before the tap, and
  after it the bar is hidden, 「冬の本」's card is back in the market preset at
  once with 「購入済みにする」, and after the next sync the copy is `want` with
  no purchase date and no write is waiting

#### Scenario: Put back from the bar offline

- **WHEN** with no network the owner marks bought the `want` copy of 「冬の本」
  from its market card, taps 「買いたいに戻す」 on the bar, and the network
  returns later
- **THEN** no write was waiting after the tap, and the copy is still `want` with
  no purchase date in the database

#### Scenario: The bar goes by itself

- **WHEN** the owner marks bought 「冬の本」 from its market card and 8 seconds
  pass with no tap on the bar
- **THEN** the bar is hidden, the card stays off the market preset, and after
  the next sync the copy is `purchased`

#### Scenario: The bar stays while it has focus

- **WHEN** the owner marks bought 「冬の本」 from its market card, moves focus
  to the bar's 「買いたいに戻す」, and 8 seconds pass
- **THEN** the bar is still shown

#### Scenario: A second mark replaces the bar

- **WHEN** the owner marks bought 「冬の本」 and then 「夏の本」 from their
  market cards within 8 seconds, and taps 「買いたいに戻す」 on the bar
- **THEN** one bar was shown, 「夏の本」's card is back in the market preset,
  and 「冬の本」 stays off it, `purchased` after the next sync

#### Scenario: Clear of the scan button and the home indicator

- **WHEN** the bar is shown on a phone with a home indicator
- **THEN** the bar does not overlap the scan button, its bottom edge is above
  the bottom safe-area inset, and its button's tap area is at least 44 × 44 CSS
  pixels

#### Scenario: Not shown for a mark in 検索

- **WHEN** the owner marks bought a 同人誌 in circle browsing
- **THEN** no undo bar is shown, and the row offers 「買いたいに戻す」

### Requirement: The 会計 board reads at a glance

On a screen 390 CSS pixels wide or wider, the 会計 board SHALL
put 「レシート番号」
and 「割引プラン」 on one row, as 「日時」 and 「通貨」 are; at 320 pixels they
MAY stack. 「日時」 SHALL be shown as text in the app's language, on the chosen
store's clock (the device's with no store), to the minute, with no seconds:
「12月24日（木）22:21」 in Japanese, "Thu, Dec 24, 10:21 PM" in English. Tapping
it SHALL open the device's date and time picker, and a time chosen there SHALL
replace the text. 「編集」 SHALL be shown only while a saved plan is chosen, not
shown disabled. Each board line that is a copy or an ISBN-only line SHALL show
its title first, then its ISBN in smaller, lighter type than the title. Its
cover SHALL be the stored 書影 when the device has one, and Amazon's image
otherwise, as on a list card. The line SHALL also show the 結合商標 when the
device knows it. 「カゴから外す」 SHALL be drawn as a button with an outline,
not as underlined text.

#### Scenario: Receipt number and plan share a row

- **WHEN** the board is shown 390 CSS pixels wide
- **THEN** 「レシート番号」 and 「割引プラン」 are on one row,
  as 「日時」 and 「通貨」
  are

#### Scenario: The date reads in the app's language

- **WHEN** the board opens in Japanese on 2026-12-24 at 22:21:11 at a store in
  Japan
- **THEN** 「日時」 reads 「12月24日（木）22:21」, with no seconds
- **AND** in English it reads "Thu, Dec 24, 10:21 PM"

#### Scenario: A time chosen in the picker

- **WHEN** the owner taps 「日時」 and chooses 18:05 the day before
- **THEN** the text reads 「12月23日（水）18:05」 and the purchase is recorded
  at that time on the store's clock

#### Scenario: No plan, no 編集

- **WHEN** the board's plan is なし
- **THEN** 「編集」 is not shown
- **AND** when the owner chooses a saved plan, 「編集」 is shown and enabled

#### Scenario: A line reads like a card

- **WHEN** the board holds a copy whose stored 書影 and 結合商標 the device has
- **THEN** its line shows the stored 書影 (not Amazon's image), the 結合商標,
  and its title above its ISBN, with the ISBN in smaller type of lighter weight
  than the title

#### Scenario: An ISBN-only line keeps Amazon's cover

- **WHEN** the board holds an ISBN-only line the device has no 書影 for, online
- **THEN** its line shows Amazon's image

#### Scenario: The remove button

- **WHEN** the board holds a line
- **THEN** 「カゴから外す」 has a visible border and no underline

### Requirement: The plan form opens as a sheet

「新しいプラン…」 and 「編集」 SHALL open the discount-plan form as a sheet over
the board, which stays in place behind it, not as a section that pushes the
board down. The sheet SHALL close on 「保存」 once saved, on 「キャンセル」, on
a tap outside it, and on Escape, keeping what the owner typed on the board.
「空欄で保存すると削除」 SHALL appear once in the form, for every optional field
it applies to. While a field in the sheet has the keyboard, the field and the
open 対象の店 list SHALL stay above the keyboard.

#### Scenario: The sheet leaves the board in place

- **WHEN** the owner opens 「新しいプラン…」 with three lines on the board
- **THEN** the form is shown in a sheet, and the first line's position on the
  board is the same as before it opened

#### Scenario: Closing keeps the board

- **WHEN** the owner has typed a receipt total, opens 「編集」, and cancels
- **THEN** the sheet is closed and the board still holds the typed total

#### Scenario: One deletion note

- **WHEN** the plan form is open
- **THEN** 「空欄で保存すると削除」 appears once

### Requirement: Purchase statuses and lines read as plain text

In the purchase list, a purchase's 持ち帰り status (「持ち帰り中」 or
「持ち帰り済み」) SHALL be drawn in the muted text colour, never in the colour
used for links and buttons. An opened purchase's lines SHALL keep a background
of their own, with no border around them. A copy line's ISBN SHALL be in
smaller, muted type. A copy line's statuses SHALL be one line: the status at
recording and the status now joined by an arrow (「買いたい → 購入済み」), with
no 「記録時」 or 「現在」 label, or the status now alone when none was captured
at recording.

#### Scenario: Statuses don't look like links

- **WHEN** the purchase list holds a purchase in luggage and one brought home
- **THEN** 「持ち帰り中」 and 「持ち帰り済み」 are in the muted text colour, not
  the accent colour

#### Scenario: An open purchase without a box

- **WHEN** the owner opens a purchase
- **THEN** its lines have a background of their own and no border

#### Scenario: One status line

- **WHEN** an opened purchase holds a copy bought from `want` that is now
  `purchased`
- **THEN** its line reads 「買いたい → 購入済み」, with
  no 「記録時」 or 「現在」

#### Scenario: No status captured at recording

- **WHEN** an opened purchase holds a copy loaded from Airtable with no status
  at recording
- **THEN** its status line shows only the status now

### Requirement: A 同人誌's cover is shown with it

Wherever the app shows a 同人誌, it SHALL show the 同人誌's main cover (spec
catalog/doujinshi) small beside it. This covers the market's 同人誌 cards,
検索's 同人誌 matches, circle browsing's 同人誌, and the 会計 board's 同人誌
lines. A 同人誌 with no main cover SHALL show no image and no placeholder. A tap
on a cover shown clear SHALL show it full size, as a book's cover does. A
同人誌 SHALL NOT show a 結合商標.

#### Scenario: A market card shows its cover

- **WHEN** the market lists a `want` 同人誌 that has a main cover
- **THEN** its card shows the cover

#### Scenario: Search and circle browsing show it

- **WHEN** the owner finds the same 同人誌 by title in 検索, and then browses
  its
  サークル
- **THEN** its 検索 match and its row under the サークル both show the cover

#### Scenario: A board line shows its cover

- **WHEN** a 同人誌 with a main cover is `in cart`
- **THEN** its line on the 会計 board shows the cover

#### Scenario: No cover, no placeholder

- **WHEN** the market lists a 同人誌 with no cover
- **THEN** its card shows no image and no placeholder

#### Scenario: Full size on tap

- **WHEN** the owner taps an All ages 同人誌's cover on its card
- **THEN** the cover is shown full size

### Requirement: 同人誌 covers are kept on the device

At every sync the app SHALL save on the device the main cover of every 同人誌
the snapshot holds, with the list's images, and those images SHALL be counted in
the image line (requirement "Image saving is shown"). A saved cover SHALL be
shown with no network. A saved cover SHALL be dropped only once no 同人誌 in the
snapshot has it as its main cover and nothing else keeps it. A cover photo
entered on this device SHALL be shown from the device as the 同人誌's cover
until it is uploaded. This holds while its entry waits to be sent, and also
after the entry is recorded and before the upload succeeds.

#### Scenario: Offline at the venue

- **WHEN** the app has synced online, and the owner then opens the market list
  with no network
- **THEN** each listed 同人誌 that has a main cover shows it

#### Scenario: Counted in the image line

- **WHEN** a sync finds two 同人誌 covers and three book images not yet saved
- **THEN** the image line counts five images to save

#### Scenario: Entered offline, shown at once

- **WHEN** the owner enters a 同人誌 with a cover photo while there is no
  network
- **THEN** its card on the market list shows that photo as its cover

#### Scenario: Recorded, upload still waiting

- **WHEN** the entry is recorded but the photo's upload fails, and the snapshot
  is refreshed
- **THEN** the 同人誌's card, now the server's row, still shows the photo

#### Scenario: Uploaded, then saved

- **WHEN** the photo is uploaded and attached, and the next sync saves the
  covers
- **THEN** the card shows the stored cover, and the device holds no waiting
  photo

### Requirement: An adult 同人誌 cover is blurred until tapped

A 同人誌 cover whose 成人指定 is 成人向け（性） or 成人向け（暴力） SHALL be
shown blurred wherever the app shows it, including a photo waiting on the
device. A tap on a blurred cover SHALL show that 同人誌's cover clear wherever
it appears in the view on screen, and SHALL NOT show it full size. The cover
SHALL be blurred again when the app goes to another view, when the list's preset
changes, and when the app is next opened. Once clear, a tap SHALL show it full
size. A cover with any other 成人指定 SHALL be shown clear. The blurred cover
SHALL be a control that VoiceOver reads as 「表紙を表示」, and that reports
whether the cover is shown.

#### Scenario: Blurred on the market card

- **WHEN** the market lists an R-18 同人誌 with a main cover
- **THEN** its cover is blurred

#### Scenario: A tap clears it until the view changes

- **WHEN** the owner taps the blurred cover on its market card
- **THEN** the tap shows the cover clear, not full size

#### Scenario: Blurred again in another view

- **WHEN** the owner has shown an R-18 cover clear on the market list, then
  finds the same 同人誌 in 検索, or changes the preset and comes back to 即売会
- **THEN** the cover is blurred again

#### Scenario: Full size only once clear

- **WHEN** the owner taps the cover that the first tap showed clear
- **THEN** the cover is shown full size

#### Scenario: Blurred again after reopening

- **WHEN** the owner has shown an R-18 cover clear, and closes and reopens the
  app
- **THEN** the cover is blurred again

#### Scenario: An all-ages cover is clear

- **WHEN** the market lists an All ages 同人誌 with a main cover
- **THEN** its cover is shown clear

### Requirement: 検索's owned and add matches show a cover

A 検索 match for an owned volume with no listed copy SHALL show the 体現形's
main 書影 small on the left, else Amazon's image for a 978 ISBN, and its
effective 結合商標 small on the right, as an owned scan result does. Each SHALL
be read from the device when it is saved there, else from the network, without
saving it. With neither, its place SHALL be empty, with no placeholder. A match
for an add with an ISBN SHALL show Amazon's image for that ISBN as an add's card
does (requirement "An add's cover, when shown, is never stored"): only while
online, and never saved on the add's account.

#### Scenario: Owned match, online

- **WHEN** the owner searches, online, the title of an owned 体現形 that has a
  main 書影 and whose シリーズ has a mark, and no copy of it is listed
- **THEN** its match shows the cover on the left and the mark on the right

#### Scenario: Owned match, offline, not saved

- **WHEN** the same search is made with no network, and the device has neither
  image saved
- **THEN** the match shows no image and no placeholder, and its title and status
  as online

#### Scenario: Add match, online

- **WHEN** the owner searches, online, the title of a queued add with a 978 ISBN
- **THEN** its match shows Amazon's image for that ISBN

#### Scenario: Add match, offline

- **WHEN** the same search is made with no network
- **THEN** no image request is made, and the match has no image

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
