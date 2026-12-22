# Spec Delta: client/app-design

## MODIFIED Requirements

### Requirement: A label stays on one line

Every control's label (a button, a menu entry, a disclosure's summary) SHALL be
on one line, with nothing clipped or cut with an ellipsis, at viewports 320 and
390 CSS pixels wide, in Japanese and in English. When a row of controls is too
narrow for them all, the row SHALL wrap between whole controls, never inside a
label.

Two controls are not labels in this sense, and MAY take more than one line: a
filter chip, whose term MAY wrap between its words so a
long 出版社 or シリーズ is never cut off; and a 購入リスト row's summary, which
is the row itself, two lines by design. Neither SHALL be clipped or cut with an
ellipsis.

#### Scenario: 新刊's actions with a cover at 390 px

- **WHEN** 新刊 shows a candidate with a cover, 390 px wide, in Japanese
- **THEN** 「買いたい」, 「後で」, 「調べる」 and 「見送り」 are each on one
  line

#### Scenario: Every label in the shop at 320 px

- **WHEN** the app shows the list, the scan view, 検索, the 会計 board with two
  lines, 購入履歴 and 新刊, 320 px wide, in Japanese and then in English
- **THEN** every visible button's label is on one line, and no button's content
  is wider than the button

#### Scenario: The header at 320 px

- **WHEN** the app's header is shown 320 px wide on 買い物リスト, in Japanese
  and then in English, with the status pill showing and the ☰ menu open, with
  something waiting so that its 同期 section shows every line
- **THEN** the view's name, the pill, every menu entry, each segment of the
  language control and each line of the 同期 section are each on one line
