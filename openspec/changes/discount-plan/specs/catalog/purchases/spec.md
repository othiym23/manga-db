# Spec Delta: catalog/purchases

## MODIFIED Requirements

### Requirement: A purchase records its receipt amounts when known

A 購入 SHALL have one receipt currency, yen or dollars. Every amount the receipt
prints or charges (its total, its tax, its shipping, the customs duties charged
to import it, each line's price and each discount) SHALL be recorded as one
value in that currency, never as a pair of yen and dollar values; a line SHALL
NOT be in a currency other than its 購入's, and a yen amount SHALL be a whole
number of yen. Apart from the receipt, a 購入 SHALL be able to record the amount
as settled (on a card statement, or as paid) in its own currency, yen or
dollars: the settled amount and the settled currency SHALL be set together or
not at all, and a settled amount in yen SHALL be whole. A
購入 SHALL give its effective rate, settled units per receipt unit, only when
the two currencies differ and both amounts are positive, and none otherwise.
Sums across purchases SHALL be given per currency. The total, the tax, the
shipping, the duties and the settled amount SHALL be optional, and none SHALL be
negative. Each line SHALL be able to record its price as printed on the receipt,
or none, and zero or more discounts printed against it, each an amount; what a
discount was given under SHALL be recorded once per 購入, as its discount
program (see "Discount programs and their fees"), and not per discount (owner,
2026-12-20, #341). A discount's amount SHALL be positive; a line with a discount
SHALL have a price, and its discounts SHALL NOT exceed it. A line's net price
SHALL be derived as its price less its discounts, and SHALL NOT be stored. A
line with no discount, such as a used copy's, SHALL have its price as its net
price.

#### Scenario: Purchase with no amounts

- **WHEN** a 購入 is recorded with no total, no tax and no line prices
- **THEN** it is accepted

#### Scenario: Negative tax rejected

- **WHEN** a 購入 is recorded with a tax of −1 yen
- **THEN** the write is rejected

#### Scenario: Dollar receipt with tax apart

- **WHEN** a 購入 in dollars is recorded with a total of $87.93 and a tax of
  $6.98
- **THEN** its currency is dollars, its total $87.93 and its tax $6.98

#### Scenario: Yen receipt settled in dollars

- **WHEN** a 購入 in yen has a total of ¥7,557 and a settled amount of $48.37
- **THEN** its receipt total is ¥7,557, its settled amount $48.37, and its
  effective rate 0.0064 dollars per yen

#### Scenario: Dollar receipt settled in dollars

- **WHEN** a 購入 in dollars has a total of $87.93 and a settled amount of
  $87.93
- **THEN** both amounts are recorded in dollars, and it has no effective rate

#### Scenario: Yen receipt settled in yen

- **WHEN** a 購入 in yen, paid in cash or with a Japanese card, has a total of
  ¥6,017 and a settled amount of ¥6,017
- **THEN** both amounts are recorded in yen, and it has no effective rate

#### Scenario: Settled currency without an amount rejected

- **WHEN** a 購入 is recorded with a settled currency of dollars and no settled
  amount
- **THEN** the write is rejected

#### Scenario: An online order's shipping in the receipt's currency

- **WHEN** a 購入 in dollars is recorded with shipping (shipping and handling)
  of $15.00
- **THEN** its shipping is recorded in dollars, its currency, and no yen amount
  is recorded

#### Scenario: Duties on an overseas order

- **WHEN** a 購入 in yen is recorded with a total of ¥8,800 and duties of ¥1,200
- **THEN** its duties are recorded as ¥1,200 in yen, its currency

#### Scenario: Negative duties rejected

- **WHEN** a 購入 is recorded with duties of −1 yen
- **THEN** the write is rejected

#### Scenario: Fractional yen rejected

- **WHEN** a line of a 購入 in yen is recorded at ¥660.50
- **THEN** the write is rejected

#### Scenario: A line in another currency rejected

- **WHEN** a line in dollars is written to a 購入 in yen
- **THEN** the write is rejected

#### Scenario: Line with a member discount

- **WHEN** a line of a purchase under the Kinokuniya member program is recorded
  at $13.99 with a discount of $1.40
- **THEN** the line's price is $13.99, its discount is $1.40, and its net price
  is $12.59

#### Scenario: Used copy with a price only

- **WHEN** a BOOK-OFF line is recorded at ¥440 with no discount
- **THEN** it is accepted, and its net price is ¥440

#### Scenario: Discount larger than the price rejected

- **WHEN** a line is recorded at $8.99 with a discount of $9.00
- **THEN** the write is rejected

#### Scenario: Discount on a line with no price rejected

- **WHEN** a line is recorded with no price and a discount of $1.40
- **THEN** the write is rejected

### Requirement: Recording a purchase in one step

A function SHALL record a purchase from a client operation id, a store, a time,
one or more lines, an optional total and an optional tax as the receipt prints
it, the receipt's currency, yen or dollars, given once for the call, and
optionally the discount program the purchase was made under. Each line SHALL
name a 個別資料 or an ISBN, or SHALL be an uncatalogued line, with an optional
price and zero or more discounts, each an amount. A call queued by an earlier
version of the app, whose discounts each carry a name and optionally a program,
SHALL still be accepted: the names SHALL be ignored, and the program SHALL be
the purchase's when the call names no program for the purchase; a call whose
discounts name two different programs, or one other than the purchase's, SHALL
be refused, naming the line. An unknown program SHALL refuse the call. The store
SHALL be either an existing 小売店 or a new store, given as an English name, an
optional Japanese name, an optional branch or location, and a country (Japan
when not given); exactly one of the two SHALL be given, and otherwise the call
SHALL be refused, naming the problem. A new store's names SHALL be trimmed of
white space, full-width spaces included, and its English name SHALL NOT be
blank; a blank Japanese name or location SHALL count as none. In one transaction
it SHALL:

- for a new store, use the 小売店 with that English name and location (a store
  with no location matching only one with none), or create it if there is none,
  with its country's time zone;
- create one 購入 with that 小売店, time, total and tax, and status
  `brought home` when the call says the books are already home, `in luggage`
  when it says they are not, and, when it says nothing (a call queued by an
  earlier version of the app), `in luggage`, or `brought home` for a past
  receipt (owner, 2026-12-20), and record the discount program it was made
  under, if one is given;
- for each 個別資料 line, record the line with its price and discounts, and what
  was known before the purchase, and set the copy's status to `purchased` (or
  `duplicate`, for a further copy of an ISBN already on this purchase, or a copy
  of a volume the owner already has: see "ISBN-only lines") and its purchase
  date to the purchase's time.

A copy the call creates SHALL record its origin as created at checkout, or by
reconciliation for a past receipt (spec catalog/provenance).

A 個別資料 line SHALL be accepted only when the copy is `pending`, `research`,
`queued`, `want`, `in cart` or `out of print`, except on a past receipt (see "A
past receipt attaches to copies already owned"). If any line is refused, nothing
SHALL be written, and the error SHALL name the line.

#### Scenario: Two copies bought

- **WHEN** a purchase is recorded with two `in cart` copies, priced ¥660 and
  none
- **THEN** one 購入 exists, `in luggage`, with two lines, priced ¥660 and none,
  and both copies are `purchased` with the purchase's time as their purchase
  date

#### Scenario: A purchase made at home

- **WHEN** a purchase that is not a past receipt is recorded with the books
  already home, and its ISBN line makes a new copy
- **THEN** the 購入 is `brought home`, and the copy is `purchased` with its
  origin created at checkout

#### Scenario: Dollar receipt recorded

- **WHEN** a purchase in dollars is recorded at 2026-12-11 12:20 with five lines
  priced $13.99, $26.99, $11.99, $13.99 and $22.99, each with a discount of 10%
  ($1.40, $2.70, $1.20, $1.40, $2.30), under the Kinokuniya member program, a
  tax of $6.98 and a total of $87.93
- **THEN** one 購入 in dollars exists with total $87.93 and tax $6.98, made
  under the Kinokuniya member program, and its lines sum to $89.95 in price and
  $9.00 in discounts

#### Scenario: A purchase queued by the earlier app, with named discounts

- **WHEN** a call queued before this change gives two lines each with a discount
  named "PROM DISC. 10%" under the Kinokuniya member program, and no program for
  the purchase
- **THEN** the purchase is recorded under the Kinokuniya member program, with
  both discounts, and no discount name is stored

#### Scenario: Two programs in one purchase refused

- **WHEN** a call queued before this change gives one line's discount under one
  program and another line's under a second program
- **THEN** the call is refused, naming the second line, and nothing is written

#### Scenario: Currency given once

- **WHEN** a call names no currency, or a currency other than yen or dollars
- **THEN** the call is refused, and nothing is written

#### Scenario: New store created with the purchase

- **WHEN** a purchase is recorded at a new store with the English name Manga
  Shinten and the Japanese name まんが新店, at 神保町, which no 小売店 matches
- **THEN** a 小売店 Manga Shinten (まんが新店) at 神保町 exists, in Japan, with
  the time zone Asia/Tokyo, and the 購入 is at it

#### Scenario: Same new store twice reuses the row

- **WHEN** two purchases, with different operation ids, are each recorded at the
  new store Manga Shinten at 神保町
- **THEN** one 小売店 Manga Shinten at 神保町 exists, and both 購入 are at it

#### Scenario: New store name of full-width spaces

- **WHEN** a purchase names a new store whose English name is two full-width
  spaces
- **THEN** the call is refused, saying the name is blank, and nothing is written

#### Scenario: Store given twice or not at all

- **WHEN** a purchase names both an existing 小売店 and a new store, or neither
- **THEN** the call is refused, saying which, and nothing is written

#### Scenario: A copy already bought

- **WHEN** a purchase that is not a past receipt names one `in cart` copy and
  one copy that is already `purchased`
- **THEN** the call is refused, naming the second copy, and nothing is written

### Requirement: Discount programs and their fees

The owner SHALL be able to record a discount program (such as a store's member
card), optionally its rate as a percentage above 0 and up to 100, the stores it
covers, the fee paid for it with the period the fee covers, in yen or dollars,
and which purchases were made under it. A 購入 SHALL be made under at most one
discount program (owner, 2026-12-20, #341: "I can't think of a world where there
would be two discount plans at play in a single purchase"); every discount on
its lines SHALL count as given under that program, and a 購入 under no program
SHALL have its discounts outside any program. A function SHALL create a program,
or change an existing one, from its name, its rate or none, and the full set of
stores it covers, in one transaction, and return the program; a name already
used by another program SHALL refuse the call, and saving a program again with
the same values SHALL change nothing. A view SHALL give, per program and per
calendar year, the sum of the discounts on lines of purchases made under it that
year and the sum of fees whose period starts that year, in each currency.

Discounts recorded before this change under a program SHALL be carried over:
each 購入 SHALL be made under the program its discounts were given under. The
change SHALL be refused, naming the 購入, if one 購入's discounts were given
under two programs.

#### Scenario: A year's savings against the fee

- **WHEN** a member program has a fee of $20.00 for 2026-01-01 to 2026-12-31,
  and its only discounts in 2026 are receipt A's five, totalling $9.00
- **THEN** the view gives that program for 2026 with discounts of $9.00 and fees
  of $20.00

#### Scenario: Discount outside any program

- **WHEN** a line's discount is recorded on a purchase made under no program
- **THEN** it is accepted, counts in the line's net price, and appears in no
  program's sums

#### Scenario: A program created with its rate and stores

- **WHEN** the owner creates the program "Kinokuniya member" at 10% covering
  Kinokuniya SF and Kinokuniya San Jose
- **THEN** the program exists with rate 10% and covers exactly those two stores

#### Scenario: A program's stores replaced and its rate removed

- **WHEN** the owner saves that program again with no rate, covering only
  Kinokuniya SF
- **THEN** it has no rate and covers only Kinokuniya SF, and its earlier
  purchases are still made under it

#### Scenario: A program name already used

- **WHEN** the owner saves a second program named "Kinokuniya member"
- **THEN** the call is refused, saying the name is taken, and nothing is written

#### Scenario: A rate out of range

- **WHEN** the owner saves a program with a rate of 0% or 120%
- **THEN** the call is refused, and nothing is written

#### Scenario: Earlier discounts carried over

- **WHEN** before this change a purchase's two discounts were given under the
  Kinokuniya member program, and another purchase's discount under none
- **THEN** after it the first purchase is made under that program and the second
  under none, and the view's sums are unchanged

#### Scenario: Two programs in one earlier purchase

- **WHEN** before this change one purchase's discounts were given under two
  programs
- **THEN** the change is refused, naming the purchase, and nothing is changed
