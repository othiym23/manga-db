# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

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

## ADDED Requirements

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
shown beside the form, with the values kept. The app SHALL NOT delete a program,
or record or change its fees.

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
