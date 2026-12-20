# Spec Delta: catalog/purchases

## ADDED Requirements

### Requirement: A purchase may carry the receipt's transaction number

The function that records a purchase (see "Recording a purchase in one step")
SHALL take an optional transaction number, as printed on the receipt, and SHALL
store it on the 購入. The number SHALL be trimmed of white space, full-width
spaces included, and normalised to NFKC; a blank number SHALL count as none. Any
other text SHALL be accepted as the number, leading zeros kept. A call that
gives no number SHALL behave as one that gives none.

Two purchases at one store and time SHALL both be recorded when their numbers
differ, or when one has a number and the other none. A purchase at the store and
time of a recorded 購入 with the same number, or with none when that 購入 has
none, SHALL be refused as a clash of store, time and number, and nothing SHALL
be written. A purchase at a store and number already recorded at another time
SHALL be recorded. A replay under the first call's operation id SHALL return
that call's 購入 and write nothing (see "Repeating a purchase is harmless").

#### Scenario: Two receipts in one second, numbered

- **WHEN** two purchases with different operation ids are recorded at one store
  at 2026-12-28 14:05:09, numbered `0123` and `0124`
- **THEN** two 購入 exist at that store and time, numbered `0123` and `0124`

#### Scenario: One numbered, one not

- **WHEN** a purchase with no number is recorded at a store and time, and then
  one numbered `0124` at the same store and time
- **THEN** both are recorded, the first with no number

#### Scenario: The same number twice

- **WHEN** a purchase numbered `0123` is recorded at a store and time, and then
  another, under a different operation id, with the same store, time and number
- **THEN** the second is refused as a clash of store, time and number, and
  nothing of it is written

#### Scenario: No number, same second

- **WHEN** two purchases with no number are recorded at one store and time,
  under different operation ids
- **THEN** the second is refused as a clash of store, time and number, as before
  this requirement

#### Scenario: A blank number is none

- **WHEN** a purchase is recorded with a number of two full-width spaces
- **THEN** its 購入 has no number

#### Scenario: Full-width digits

- **WHEN** a purchase is recorded with the number 「 ０１２３ 」
- **THEN** its 購入's number is `0123`

#### Scenario: The same number on another day

- **WHEN** a purchase numbered `0123` is recorded at a store on 2026-12-27, and
  another numbered `0123` at the same store on 2026-12-28
- **THEN** both are recorded

#### Scenario: Replayed with a number

- **WHEN** the same purchase, numbered `0123`, is recorded twice under the same
  operation id
- **THEN** one 購入 exists, numbered `0123`, and both calls return its id

### Requirement: A discount program may record the owner's member number

A discount program MAY record the owner's member number for it, as printed on
the member card, in a side table keyed by the program (ADR-006 §3: a program
without one has no row). The function that saves a program (see "Discount
programs and their fees") SHALL take the member number with the program's name,
rate and stores, and SHALL save it in the same transaction. The number SHALL be
cleaned as a receipt's number is (trimmed of white space, full-width spaces
included, and normalised to NFKC), however it is written, and SHALL NOT be
blank: saving a program with no member number, or a blank one, SHALL remove the
program's member number. Saving the same member number again SHALL change
nothing. The shop app SHALL be able to read the member numbers, so the
purchase's plan's number can be compared with a receipt's number offline.

#### Scenario: A member number is recorded

- **WHEN** the owner saves the Kinokuniya program with the member number
  「１２３４ ５６７８」
- **THEN** the program's member number reads 「1234 5678」

#### Scenario: A program without a member number

- **WHEN** a program has no member number
- **THEN** it has no member-number row, and nothing about its purchases changes

#### Scenario: A blank member number removes it

- **WHEN** the owner saves a program that has a member number with the member
  number blank
- **THEN** the program has no member-number row
