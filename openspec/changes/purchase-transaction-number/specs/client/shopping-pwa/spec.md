# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: The 会計 board takes the receipt's number

The 会計 board SHALL take an optional receipt number, labelled
「レシート番号（任意）」 (English "Receipt no. (optional)"), beside the date and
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
