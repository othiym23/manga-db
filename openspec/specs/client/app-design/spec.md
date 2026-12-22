# client/app-design Specification

## Purpose

Rules for the layout and text of 漫画女神 (the shop's views and 新刊), at phone
and tablet widths and in both languages: what a label, a name and a control must
do on any screen. `client/shopping-pwa` and `client/triage-page` say what each
view shows; this one says how any view holds it.

## Requirements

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

### Requirement: A name breaks only between its parts

A title's 巻次 SHALL be on the same line as the end of the title. Each part of
an imprint (出版社, シリーズ) and a store's name SHALL break, if at all, only
where its own words break, and a separator between parts SHALL never start a
line. An identifier (ISBN, 雑誌コード, 会員番号, レシート番号) SHALL be on one
line. Running text SHALL NOT start a line with 「。」, 「、」, 「ー」 or a small
kana.

#### Scenario: A long title at 320 px

- **WHEN** a card shows a title that fills more than one line, with 巻次 `12`,
  320 px wide
- **THEN** `12` is on the same line as the title's last character

#### Scenario: An imprint at 320 px

- **WHEN** a card shows 出版社 「ASCII Media Works」 and シリーズ 「ASCII MEDIA
  WORKS」, 320 px wide
- **THEN** no word of either is split across lines, and no line starts with
  「·」

#### Scenario: An ISBN at 320 px

- **WHEN** a 会計 board line shows its ISBN, 320 px wide
- **THEN** all 13 digits are on one line

### Requirement: Every control has a 44 px tap area

Every control SHALL have a tap area at least 44 × 44 CSS pixels. A filter chip
MAY be drawn smaller, provided its tap area is at least 44 × 44.

#### Scenario: Controls on the list

- **WHEN** the shop's list is shown 390 px wide with its presets, store picker,
  a filter chip and cards
- **THEN** each control's tap area is at least 44 px wide and 44 px tall

#### Scenario: 新刊's controls

- **WHEN** 新刊 shows a candidate, 390 px wide
- **THEN** each of its buttons, and each button in the header, has a tap area at
  least 44 × 44

### Requirement: Every string has both languages

Every string the app shows from its string table (`LABELS` in
`app/shop/i18n.js`, which 新刊 shares) SHALL have a Japanese and an English
form, neither empty.

#### Scenario: A key in one language only

- **WHEN** a key is in the Japanese table but not the English one
- **THEN** the strings test fails, naming the key
