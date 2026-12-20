# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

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

## ADDED Requirements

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
