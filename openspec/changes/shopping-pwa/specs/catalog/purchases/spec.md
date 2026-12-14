# Spec Delta: catalog/purchases

## Purpose

Records what the owner bought, where and when, at what price as printed on the
receipt, with the receipt's total and tax when known, in one step that is safe
to repeat.

## ADDED Requirements

### Requirement: A purchase records its receipt amounts when known

A 購入 SHALL be able to record the consumption tax paid, in yen, beside its
total. Both SHALL be optional, and neither SHALL be negative. Each copy's line
SHALL be able to record its price as printed on the receipt, or none.

#### Scenario: Purchase with no amounts

- **WHEN** a 購入 is recorded with no total, no tax and no line prices
- **THEN** it is accepted

#### Scenario: Negative tax rejected

- **WHEN** a 購入 is recorded with a tax of −1 yen
- **THEN** the write is rejected

### Requirement: Recording a purchase in one step

A function SHALL record a purchase from a client operation id, a 小売店, a time,
one or more lines, an optional total and an optional tax. Each line SHALL name a
個別資料 or an ISBN, with an optional price. In one transaction it SHALL:

- create one 購入 with that 小売店, time, total and tax, and status
  `in luggage`;
- for each 個別資料 line, record the line with its price, and set the copy's
  status to `purchased` and its purchase date to the purchase's time.

A 個別資料 line SHALL be accepted only when the copy is `pending`, `research`,
`queued`, `want`, `in cart` or `out of print`. If any line is refused, nothing
SHALL be written, and the error SHALL name the line.

#### Scenario: Two copies bought

- **WHEN** a purchase is recorded with two `in cart` copies, priced ¥660 and
  none
- **THEN** one 購入 exists, `in luggage`, with two lines, priced ¥660 and none,
  and both copies are `purchased` with the purchase's time as their purchase
  date

#### Scenario: A copy already bought

- **WHEN** a purchase names one `in cart` copy and one copy that is already
  `purchased`
- **THEN** the call is refused, naming the second copy, and nothing is written

### Requirement: Repeating a purchase is harmless

Recording a purchase SHALL be idempotent by its client operation id: a second
call with the same id SHALL write nothing and SHALL return the 購入 the first
call made.

#### Scenario: Replayed after a lost response

- **WHEN** the same purchase, with the same operation id, is recorded twice
- **THEN** one 購入 exists, and both calls return its id

### Requirement: ISBN-only lines

A line that gives an ISBN SHALL be normalized and validated as every ISBN is.
Then:

- if a 体現形 has that ISBN and a copy in an accepted status, the line SHALL be
  recorded for that copy (the lowest copy number first);
- if a 体現形 has that ISBN but no such copy, a new 個別資料 SHALL be created,
  `purchased`, and the line recorded for it;
- if no 体現形 has that ISBN, an add SHALL be queued for it, linked to this
  購入 at the line's price (spec catalog/volume-drafts).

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

#### Scenario: Price barcode in a line

- **WHEN** a line gives a code starting 192
- **THEN** the call is refused, and nothing is written
