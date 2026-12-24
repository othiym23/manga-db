# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: The 会計 board reads at a glance

On a screen 390 CSS pixels wide or wider, the 会計 board SHALL
put 「レシート番号」
and 「割引プラン」 on one row, as 「日時」 and 「通貨」 are; at 320 pixels they
MAY stack. 「日時」 SHALL be shown as text in the app's language, on the chosen
store's clock (the device's with no store), to the minute, with no seconds:
「12月24日（木）22:21」 in Japanese, "Thu, Dec 24, 10:21 PM" in English. Tapping
it SHALL open the device's date and time picker, and a time chosen there SHALL
replace the text. 「編集」 SHALL be shown only while a saved plan is chosen, not
shown disabled. Each board line that is a copy or an ISBN-only line SHALL show
its title first, then its ISBN in smaller, lighter type than the title. Its
cover SHALL be the stored 書影 when the device has one, and Amazon's image
otherwise, as on a list card. The line SHALL also show the 結合商標 when the
device knows it. 「カゴから外す」 SHALL be drawn as a button with an outline,
not as underlined text.

#### Scenario: Receipt number and plan share a row

- **WHEN** the board is shown 390 CSS pixels wide
- **THEN** 「レシート番号」 and 「割引プラン」 are on one row,
  as 「日時」 and 「通貨」
  are

#### Scenario: The date reads in the app's language

- **WHEN** the board opens in Japanese on 2026-12-24 at 22:21:11 at a store in
  Japan
- **THEN** 「日時」 reads 「12月24日（木）22:21」, with no seconds
- **AND** in English it reads "Thu, Dec 24, 10:21 PM"

#### Scenario: A time chosen in the picker

- **WHEN** the owner taps 「日時」 and chooses 18:05 the day before
- **THEN** the text reads 「12月23日（水）18:05」 and the purchase is recorded
  at that time on the store's clock

#### Scenario: No plan, no 編集

- **WHEN** the board's plan is なし
- **THEN** 「編集」 is not shown
- **AND** when the owner chooses a saved plan, 「編集」 is shown and enabled

#### Scenario: A line reads like a card

- **WHEN** the board holds a copy whose stored 書影 and 結合商標 the device has
- **THEN** its line shows the stored 書影 (not Amazon's image), the 結合商標,
  and its title above its ISBN, with the ISBN in smaller type of lighter weight
  than the title

#### Scenario: An ISBN-only line keeps Amazon's cover

- **WHEN** the board holds an ISBN-only line the device has no 書影 for, online
- **THEN** its line shows Amazon's image

#### Scenario: The remove button

- **WHEN** the board holds a line
- **THEN** 「カゴから外す」 has a visible border and no underline

### Requirement: The plan form opens as a sheet

「新しいプラン…」 and 「編集」 SHALL open the discount-plan form as a sheet over
the board, which stays in place behind it, not as a section that pushes the
board down. The sheet SHALL close on 「保存」 once saved, on 「キャンセル」, and
on the device's dismiss gesture, keeping what the owner typed on the board.
「空欄で保存すると削除」 SHALL appear once in the form, for every optional field
it applies to. While a field in the sheet has the keyboard, the field and the
open 対象の店 list SHALL stay above the keyboard.

#### Scenario: The sheet leaves the board in place

- **WHEN** the owner opens 「新しいプラン…」 with three lines on the board
- **THEN** the form is shown in a sheet, and the first line's position on the
  board is the same as before it opened

#### Scenario: Closing keeps the board

- **WHEN** the owner has typed a receipt total, opens 「編集」, and cancels
- **THEN** the sheet is closed and the board still holds the typed total

#### Scenario: One deletion note

- **WHEN** the plan form is open
- **THEN** 「空欄で保存すると削除」 appears once

### Requirement: Purchase statuses and lines read as plain text

In the purchase list, a purchase's 持ち帰り status (「持ち帰り中」 or
「持ち帰り済み」) SHALL be drawn in the muted text colour, never in the colour
used for links and buttons. An opened purchase's lines SHALL keep a background
of their own, with no border around them. A copy line's ISBN SHALL be in
smaller, muted type. A copy line's statuses SHALL be one line: the status at
recording and the status now joined by an arrow (「買いたい → 購入済み」), with
no 「記録時」 or 「現在」 label, or the status now alone when none was captured
at recording.

#### Scenario: Statuses don't look like links

- **WHEN** the purchase list holds a purchase in luggage and one brought home
- **THEN** 「持ち帰り中」 and 「持ち帰り済み」 are in the muted text colour, not
  the accent colour

#### Scenario: An open purchase without a box

- **WHEN** the owner opens a purchase
- **THEN** its lines have a background of their own and no border

#### Scenario: One status line

- **WHEN** an opened purchase holds a copy bought from `want` that is now
  `purchased`
- **THEN** its line reads 「買いたい → 購入済み」, with
  no 「記録時」 or 「現在」

#### Scenario: No status captured at recording

- **WHEN** an opened purchase holds a copy loaded from Airtable with no status
  at recording
- **THEN** its status line shows only the status now
