# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: Adding a line leaves the owner's typing where it is

After 「＋ その他の明細」 adds an uncatalogued line to the 会計 board, the focus
SHALL go to the new line's 品名 only if the owner has not moved it since the
tap. If the owner has gone on to another field while the line was being added,
the focus SHALL stay in that field, and what the owner types SHALL go into it
(#441).

#### Scenario: The new line takes the focus

- **WHEN** the owner taps 「＋ その他の明細」 and does nothing else
- **THEN** the focus is in the new line's 品名

#### Scenario: The owner has moved on

- **WHEN** the owner taps 「＋ その他の明細」, taps the tax before the new line
  is drawn, and types 90
- **THEN** the tax holds 90, the new line's 品名 is blank, and the focus is
  still in the tax

### Requirement: The 会計 board is kept across a reload

The 会計 board SHALL keep on the device, as the owner types, every field of the
receipt being entered: the store, the date and time, the currency, the receipt
number, the discount plan and its percentage, the receipt total, the tax and its
rate, 「価格は税抜」, 「免税」, 「持ち帰り済み」, each line's price and
discount, and each uncatalogued line's kind, quantity, label and code. When the
app is reloaded, the board SHALL show them again as they were, and a field the
owner had typed in SHALL be the owner's again (#445). A field the owner had not
set SHALL take its default or calculated value again, as before the reload. Once
the purchase is recorded, or the board is cleared with 「会計をクリア」, the
board SHALL keep nothing of that receipt.

#### Scenario: A receipt kept across a reload

- **WHEN** at a chosen store, the owner enters a price of ¥660 on a copy line,
  adds an uncatalogued line 「レジ袋」 at ¥11, enters a receipt total of ¥1,000
  and the receipt number 1234, ticks 「持ち帰り済み」, types a tax of 90 without
  leaving the field, and the app is reloaded
- **THEN** the 会計 board shows the same store, the copy line at ¥660, the line
  「レジ袋」 at ¥11, the total ¥1,000, the tax ¥90, the number 1234, and
  「持ち帰り済み」 ticked

#### Scenario: Calculated fields stay calculated

- **WHEN** at Kinokuniya SF, in dollars with prices excluding tax, the board has
  prefilled a tax of $1.63 and a rate of 8.633 from lines of $11.99 less $1.20
  and $8.99 less $0.90 and a receipt total of $20.51; the app is reloaded; and
  the owner then changes the total to $21.51
- **THEN** after the reload the tax showed $1.63 and the rate 8.633, marked
  「計算値」, and after the change the tax shows $2.63

#### Scenario: Nothing kept once recorded or cleared

- **WHEN** the owner enters a receipt total of ¥1,000 and records the purchase,
  the app is reloaded, the owner enters a total of ¥2,000 on the next receipt
  and clears the board with 「会計をクリア」, and the app is reloaded again
- **THEN** the board's total is blank after each reload

## MODIFIED Requirements

### Requirement: The app reopens on 新刊 when it was shown last

The app SHALL remember, on the device, which view was last shown. At the next
launch it SHALL open on 新刊 if 新刊 was last shown, and on the 会計 board if
the board was last shown while a receipt was being entered there: the board kept
on the device (The 会計 board is kept across a reload) holds a line, or a field
of the receipt that the owner has set other than the store and the plan.
Otherwise it SHALL open on 買い物リスト. Opening `/shop/#triage` SHALL show
新刊, whatever was last shown. The choice SHALL be remembered as a view is
shown, not after the device's other writes, so an app closed straight after a
view is chosen still follows that choice at the next launch: 新刊 if it was
新刊, the 会計 board if it was the board while a receipt was being entered, and
買い物リスト for any other view (owner, 2026-12-22).

#### Scenario: The iPad reopens on 新刊

- **WHEN** the owner shows 新刊, closes the app and launches it again
- **THEN** 新刊 is shown

#### Scenario: The address names 新刊

- **WHEN** 買い物リスト was last shown and the app is opened at `/shop/#triage`
- **THEN** 新刊 is shown

#### Scenario: The app reopens on 会計 while a receipt is entered

- **WHEN** the owner is entering a receipt on the 会計 board, with a line on it
  and its price typed, and the app is reloaded
- **THEN** the 会計 board is shown, with the receipt as it was

#### Scenario: Otherwise the app opens on the shopping list

- **WHEN** the 会計 board was last shown with no line on it and nothing of a
  receipt typed, and the app is opened at `/shop/`
- **THEN** 買い物リスト is shown

#### Scenario: Closed straight after choosing a view

- **WHEN** 新刊 is shown, the owner chooses the 会計 board, with no receipt
  being entered there, while the app is still writing other data on the device,
  and closes the app at once
- **THEN** at the next launch 買い物リスト is shown
