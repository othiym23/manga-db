# Spec Delta: catalog/purchases

## MODIFIED Requirements

### Requirement: A purchase records its receipt amounts when known

A 購入 SHALL be able to record the tax paid beside its total, in yen
(consumption tax) or in dollars (sales tax). The total and the tax SHALL be
optional, and none SHALL be negative. Each copy's line SHALL be able to record
its price as printed on the receipt, or none, and zero or more discounts printed
against it, each with its amount and its name as printed. A discount's amount
SHALL be positive and SHALL be in the line price's currency; the discounts on a
line SHALL NOT exceed its price. A line's net price SHALL be derived as its
price less its discounts, and SHALL NOT be stored.

#### Scenario: Purchase with no amounts

- **WHEN** a 購入 is recorded with no total, no tax and no line prices
- **THEN** it is accepted

#### Scenario: Negative tax rejected

- **WHEN** a 購入 is recorded with a tax of −1 yen
- **THEN** the write is rejected

#### Scenario: Dollar receipt with tax apart

- **WHEN** a 購入 is recorded with a total of $87.93 and a tax of $6.98
- **THEN** it holds both amounts in dollars, and no yen amount

#### Scenario: Line with a member discount

- **WHEN** a line is recorded at $13.99 with a discount of $1.40 named "PROM
  DISC. 10%"
- **THEN** the line's price is $13.99, its discount is $1.40 with that name, and
  its net price is $12.59

#### Scenario: Discount larger than the price rejected

- **WHEN** a line is recorded at $8.99 with a discount of $9.00
- **THEN** the write is rejected

### Requirement: Recording a purchase in one step

A function SHALL record a purchase from a client operation id, a store, a time,
one or more lines, an optional total and an optional tax, with every amount in
one currency, yen or dollars, given once for the call. Each line SHALL name a
個別資料 or an ISBN, with an optional price and zero or more discounts, each
with an amount and a name. The store SHALL be either an existing 小売店 or a new
store, given as a name and an optional branch or location; exactly one of the
two SHALL be given, and otherwise the call SHALL be refused, naming the problem.
A new store's name SHALL be trimmed and SHALL NOT be blank; a blank location
SHALL count as none. In one transaction it SHALL:

- for a new store, use the 小売店 with that name and location (a store with no
  location matching only one with none), or create it if there is none;
- create one 購入 with that 小売店, time, total and tax, and status
  `in luggage`;
- for each 個別資料 line, record the line with its price and discounts, and what
  was known before the purchase (next requirement), and set the copy's status to
  `purchased` and its purchase date to the purchase's time.

A 個別資料 line SHALL be accepted only when the copy is `pending`, `research`,
`queued`, `want`, `in cart` or `out of print`. If any line is refused, nothing
SHALL be written, and the error SHALL name the line.

#### Scenario: Two copies bought

- **WHEN** a purchase is recorded with two `in cart` copies, priced ¥660 and
  none
- **THEN** one 購入 exists, `in luggage`, with two lines, priced ¥660 and none,
  and both copies are `purchased` with the purchase's time as their purchase
  date

#### Scenario: Dollar receipt recorded

- **WHEN** a purchase in dollars is recorded at 2026-12-11 12:20 with five lines
  priced $13.99, $26.99, $11.99, $13.99 and $22.99, each with a discount of 10%
  named "PROM DISC. 10%" ($1.40, $2.70, $1.20, $1.40, $2.30), a tax of $6.98 and
  a total of $87.93
- **THEN** one 購入 exists with total $87.93 and tax $6.98 in dollars, its lines
  sum to $89.95 in price and $9.00 in discounts, and no yen amount is recorded

#### Scenario: Mixed currencies refused

- **WHEN** one call gives a line price in yen and a total in dollars
- **THEN** the call is refused, and nothing is written

#### Scenario: New store created with the purchase

- **WHEN** a purchase is recorded at a new store named まんが新店, at 神保町,
  which no 小売店 matches
- **THEN** a 小売店 まんが新店 at 神保町 exists, and the 購入 is at it

#### Scenario: Same new store twice reuses the row

- **WHEN** two purchases, with different operation ids, are each recorded at the
  new store まんが新店 at 神保町
- **THEN** one 小売店 まんが新店 at 神保町 exists, and both 購入 are at it

#### Scenario: Store given twice or not at all

- **WHEN** a purchase names both an existing 小売店 and a new store, or neither
- **THEN** the call is refused, saying which, and nothing is written

#### Scenario: A copy already bought

- **WHEN** a purchase names one `in cart` copy and one copy that is already
  `purchased`
- **THEN** the call is refused, naming the second copy, and nothing is written

### Requirement: ISBN-only lines

A line that gives an ISBN SHALL be normalized and validated as every ISBN is.
Then:

- if a 体現形 has that ISBN and a copy in an accepted status, the line SHALL be
  recorded for that copy (the lowest copy number first);
- if a 体現形 has that ISBN but no such copy, a new 個別資料 SHALL be created,
  `purchased`, and the line recorded for it;
- if no 体現形 has that ISBN, an add SHALL be queued for it, linked to this
  購入 at the line's price and discounts, in the purchase's currency (spec
  catalog/volume-drafts).

#### Scenario: ISBN of a wanted volume

- **WHEN** a line gives the ISBN of a 体現形 with a `want` copy
- **THEN** that copy is `purchased`, and the line is recorded for it

#### Scenario: ISBN of a known volume with no wanted copy

- **WHEN** a line gives the ISBN of a 体現形 whose only copy is `shelved`
- **THEN** a second copy is created, `purchased`, and the line is recorded for
  it

#### Scenario: Unknown ISBN

- **WHEN** a line gives a valid ISBN that no 体現形 has, priced ¥500
- **THEN** a `queued` add with that ISBN exists, linked to this 購入 at ¥500

#### Scenario: Unknown ISBN on a dollar receipt

- **WHEN** a line on a dollar receipt gives a valid ISBN that no 体現形 has,
  priced $44.99 with a discount of $4.50 named "PROM DISC. 10%"
- **THEN** a `queued` add with that ISBN exists, linked to this 購入 at $44.99
  with that discount

#### Scenario: Price barcode in a line

- **WHEN** a line gives a code starting 192
- **THEN** the call is refused, and nothing is written

## ADDED Requirements

### Requirement: Each line records what was known before the purchase

For every line, recording the purchase SHALL also record, with no input from the
owner, what the database held for the line just before the call: the copy's
status, for a 個別資料 line or an ISBN line that took an existing copy; "known
volume, no listed copy", for an ISBN line that created a new copy; or "unknown
ISBN", for an ISBN line that queued an add. The fact SHALL be the one at the
time the call is made, also when the purchase's time is earlier. It SHALL NOT
change afterwards, including when a bought add is processed (spec
catalog/volume-drafts).

#### Scenario: A wanted copy

- **WHEN** a line gives the ISBN of a 体現形 whose copy is `want`
- **THEN** the line records `want` as the status before the purchase

#### Scenario: A discovered copy

- **WHEN** a line gives the ISBN of a 体現形 whose copy is `pending`
- **THEN** the line records `pending` as the status before the purchase

#### Scenario: A copy from the cart

- **WHEN** a line names a copy that is `in cart`
- **THEN** the line records `in cart` as the status before the purchase

#### Scenario: A second copy of an owned volume

- **WHEN** a line gives the ISBN of a 体現形 whose only copy is `shelved`
- **THEN** the line records "known volume, no listed copy"

#### Scenario: An unknown ISBN

- **WHEN** a line gives a valid ISBN that no 体現形 has
- **THEN** the add's line records "unknown ISBN"

#### Scenario: Receipt entered after the fact

- **WHEN** on 2026-12-16 a purchase dated 2026-12-04 13:00 gives the ISBN of a
  体現形 whose `pending` copy was created on 2026-12-15
- **THEN** the line records `pending`, the status at entry time

### Requirement: Why each line was bought

A view SHALL give, for each purchase line and each bought add, its 購入, its
time and 小売店, and one kind derived from what was known before the purchase:

- **planned:** the status was `research`, `queued`, `want`, `in cart` or
  `out of print`;
- **tracked series, not on the list:** the status was `pending`;
- **known volume, not on a list:** "known volume, no listed copy";
- **unknown ISBN:** "unknown ISBN", while its add is `queued` or `kept`;
- **missed volume of a followed series:** "unknown ISBN", and the add was
  `added` to a 著作 that existed before the add was processed;
- **impulse:** "unknown ISBN", and the add was `added` to a 著作 the processor
  created for it.

#### Scenario: The two receipts classified

- **WHEN** receipts A and B are recorded on 2026-12-16 with 15 book lines, where
  2 ISBNs have `want` copies, 2 have `pending` copies and 11 are unknown, and no
  add has been processed yet
- **THEN** the view gives 2 lines as planned, 2 as tracked series not on the
  list, and 11 as unknown ISBN

#### Scenario: A processed add splits

- **WHEN** two unknown-ISBN adds from those receipts are then added, one to an
  existing 著作 and one to a 著作 the processor created
- **THEN** the view gives the first as a missed volume of a followed series and
  the second as impulse

#### Scenario: A kept add stays unknown

- **WHEN** the add for the 979-8 ISBN is kept with reason "not found"
- **THEN** the view gives its line as unknown ISBN

### Requirement: Discount programs and their fees

The owner SHALL be able to record a discount program (such as a store's member
card), the fee paid for it with the period the fee covers, in yen or dollars,
and which discounts were given under it. A view SHALL give, per program and per
calendar year, the sum of its discounts on lines bought that year and the sum of
fees whose period starts that year, in each currency.

#### Scenario: A year's savings against the fee

- **WHEN** a member program has a fee of $20.00 for 2026-01-01 to 2026-12-31,
  and its only discounts in 2026 are receipt A's five, totalling $9.00
- **THEN** the view gives that program for 2026 with discounts of $9.00 and fees
  of $20.00

#### Scenario: Discount outside any program

- **WHEN** a line's discount is recorded with a name and no program
- **THEN** it is accepted, counts in the line's net price, and appears in no
  program's sums
