# Spec Delta: catalog/purchases

## ADDED Requirements

### Requirement: A discount program's paid periods and notes are saved by functions

A discount program's fees (see "Discount programs and their fees") SHALL be
recorded as paid periods: one per period, each with its first and last day, its
currency, its amount, and optional notes. The shop app's role SHALL be able to
add a paid period to a program, change one (its first day included), and delete
one, each in one transaction, through functions only. A period SHALL be refused,
and nothing written, when its last day is before its first, its amount is not
above 0, its amount in yen has a fraction, it overlaps another period of the
same program (sharing at least one day), or the program or the period changed
does not exist. Saving a period again with the same values SHALL change nothing.

The function that saves a program SHALL also take the program's notes, and save
them in the same transaction as its name, rate, member number and stores; notes
that are blank or white space only SHALL remove them. A caller that does not
pass notes SHALL leave them unchanged, so an app installed before this change
does not clear them.

#### Scenario: A year's membership recorded

- **WHEN** the owner adds to the Kinokuniya member program a period from
  2026-12-19 to 2027-12-18, $25.00, with the notes "renewed at SF"
- **THEN** the program has that period, and the savings view gives fees of
  $25.00 for the program in 2026 in dollars

#### Scenario: The next year renewed

- **GIVEN** the program has the period 2026-12-19 to 2027-12-18
- **WHEN** the owner adds the period 2027-12-19 to 2028-12-18, $25.00
- **THEN** the program has both periods

#### Scenario: An overlapping period refused

- **GIVEN** the program has the period 2026-12-19 to 2027-12-18
- **WHEN** the owner adds the period 2027-06-01 to 2028-05-31
- **THEN** the call is refused, saying the periods overlap, and nothing is
  written

#### Scenario: A period that ends before it starts, or costs nothing

- **WHEN** the owner adds a period from 2027-01-01 to 2026-12-31, or one with an
  amount of 0, or ¥1,000.50
- **THEN** the call is refused, and nothing is written

#### Scenario: A mistaken period corrected

- **GIVEN** the program has the period 2026-12-19 to 2027-12-18, $52.00
- **WHEN** the owner changes it to start 2026-12-11, end 2027-12-10, $25.00
- **THEN** the program has only that period, at $25.00

#### Scenario: A mistaken period deleted

- **WHEN** the owner deletes the program's period that starts 2027-12-19
- **THEN** the program no longer has it, its other periods are unchanged, and
  the program's purchases are unchanged

#### Scenario: A period of an unknown program, or an unknown period

- **WHEN** the owner adds a period to a program that does not exist, or changes
  or deletes a period the program does not have
- **THEN** the call is refused, and nothing is written

#### Scenario: A program's notes saved and removed

- **WHEN** the owner saves the Kinokuniya member program with the notes "card in
  wallet", and later saves it with the notes blank
- **THEN** the program's notes read "card in wallet" after the first save, and
  it has none after the second

#### Scenario: An older app leaves the notes alone

- **GIVEN** the program has the notes "card in wallet"
- **WHEN** the program is saved without notes being passed
- **THEN** its notes still read "card in wallet"
