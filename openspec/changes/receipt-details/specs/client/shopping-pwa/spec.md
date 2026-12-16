# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

### Requirement: Checkout records the purchase

The 会計 board SHALL list the copies `in cart` and any ISBN-only lines, with the
store (prefilled from the store filter, if one is chosen) and the date and time
(prefilled with now, and editable, so a receipt can be entered later). The board
SHALL take the receipt's currency, yen (the default) or dollars, and every
amount on it SHALL be in that currency. Each line SHALL take an optional price,
as on the receipt, and an optional discount with its name as printed. The board
SHALL let the owner add an uncatalogued line (a bag, goods, a magazine) with a
label, a quantity and a price (spec catalog/purchases). The board SHALL take an
optional receipt total, an optional tax amount, whether the line prices include
tax (yes by default in yen, no in dollars), and whether the sale was tax-free
(免税). Beside the receipt total it SHALL show 明細の合計: the sum of the
entered line prices less their discounts, plus the tax when the prices exclude
it. 「購入を記録」 SHALL be possible with any money field blank. It SHALL record
one purchase (spec catalog/purchases), and work offline through the write queue.
A line SHALL be removable from the board with 「カゴから外す」, which returns
the copy to its earlier status.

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

#### Scenario: Dollar receipt totals compared

- **WHEN** the owner chooses dollars, enters receipt A's five line prices and
  discounts ($89.95 less $9.00), a tax of $6.98 and a total of $87.93
- **THEN** the board shows 明細の合計 $87.93 beside レシートの合計 $87.93

#### Scenario: A bag on the board

- **WHEN** the owner adds an uncatalogued line 「レジ袋（中）」 at ¥11 beside a
  book line at ¥660, prices including tax
- **THEN** the board shows 明細の合計 ¥671, and the purchase records both lines

#### Scenario: A receipt entered later

- **WHEN** the owner sets the date and time to 2026-12-04 13:00 before tapping
  「購入を記録」
- **THEN** the purchase's time is 2026-12-04 13:00, not the time of entry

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
