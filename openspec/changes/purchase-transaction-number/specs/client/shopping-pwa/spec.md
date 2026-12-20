# Spec Delta: client/shopping-pwa

## ADDED Requirements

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
