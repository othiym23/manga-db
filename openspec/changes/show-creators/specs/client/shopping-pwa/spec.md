# client/shopping-pwa: changes from show-creators

## ADDED Requirements

### Requirement: Volume listings name their creators

Wherever the app lists a volume as a card or a match, it SHALL show the volume's
creators (spec catalog/credits, "A volume's creators for display"): on the
shopping lists, in 検索 (its cards and its owned matches), on a scan's cards and
owned results, and in the sheet a card opens. It SHALL show them from the cached
data when offline.

Each creator SHALL be shown as the name followed by its reading in parentheses,
with 「、」 between creators. A name recorded as 姓 and 名 SHALL be shown
without the comma: joined in a Japanese name, and with a space in its reading. A
name with no Japanese characters SHALL be shown as recorded. A reading that only
repeats a kana name SHALL be left out.

With more than three creators, a listing SHALL show the first three and
「ほかN名」, N being the number left. A tap on it SHALL show the rest in place,
and SHALL NOT open the card's editor. The sheet a card opens SHALL show every
creator. A volume with no creators SHALL have no creator line and no
placeholder.

#### Scenario: Name and reading on the want list

- **WHEN** the want list shows a copy whose 著作 credits 「仲谷, 鳰」, read
  「ナカタニ, ニオ」
- **THEN** its card reads 「仲谷鳰（ナカタニ ニオ）」

#### Scenario: Two creators

- **WHEN** a listed copy's 著作 credits two 個人
- **THEN** its card shows both, each with its reading, with 「、」 between them

#### Scenario: A kana name

- **WHEN** a listed copy's 著作 credits 「くずしろ」, read 「クズシロ」
- **THEN** its card reads 「くずしろ」 with no reading

#### Scenario: A Latin name

- **WHEN** a listed copy's 著作 credits 「U35」, read 「ウミコ」
- **THEN** its card reads 「U35（ウミコ）」

#### Scenario: An anthology

- **WHEN** a listed volume has twelve creators
- **THEN** its card shows three and 「ほか9名」, and after a tap on 「ほか9名」
  it shows all twelve and the editor is not open

#### Scenario: All in the sheet

- **WHEN** the owner taps the title on that volume's card
- **THEN** the sheet shows all twelve creators

#### Scenario: Offline

- **WHEN** the app has synced and is opened with no network
- **THEN** the want list's cards show their creators

#### Scenario: Searched and scanned

- **WHEN** the owner searches the title of an owned volume that has no listed
  copy, and then scans its ISBN
- **THEN** the match and the scan result both show its creators

#### Scenario: No creators recorded

- **WHEN** a listed volume has no creators
- **THEN** its card has no creator line, and the rest of the card is shown as
  for any volume

## MODIFIED Requirements

### Requirement: Cards show every value in full

Each card for a 体現形 copy SHALL show the 著作 title, 巻次, 版表示 unless it
is 通常版, 出版社 and シリーズ (as レーベル) unless its section heading names
them, and the ISBN when it has one; each card for a 同人誌 copy SHALL show its
title, サークル and event. A 体現形 copy's card SHALL also show its creators
(requirement "Volume listings name their creators"). Every value a card displays
SHALL be displayed in full, never truncated or elided at any screen width; the
one exception is a list of more than three creators, which a tap opens. The ISBN
MAY be hyphenated. When the 体現形 has a main 書影, the card SHALL show it small
on the left; when it has none, the card SHALL show Amazon's image in its place
where there is one (requirement "A stand-in cover from Amazon"). When it has an
effective mark (結合商標), the card SHALL show it small on the right. Tapping
either image SHALL show it full size. A missing image SHALL leave its place
empty, with no placeholder.

#### Scenario: ISBN whole on a narrow screen

- **WHEN** a card with a long title is shown 320 CSS pixels wide
- **THEN** the card's text contains all 13 digits of the ISBN, on one line, and
  no element on it is clipped or ends in an ellipsis

#### Scenario: Cover and mark

- **WHEN** a copy's 体現形 has a main 書影 and its シリーズ has a mark
- **THEN** the card shows the cover on its left and the mark on its right, and
  tapping the cover shows it full size

#### Scenario: No cover

- **WHEN** a copy's 体現形 has no 書影, and Amazon has no image for its ISBN
- **THEN** the card shows no image or placeholder on its left

#### Scenario: Under its section heading

- **WHEN** the want list shows a 通常版 copy under the heading for its 出版社
  and シリーズ
- **THEN** the card shows neither the 出版社, the シリーズ nor 「通常版」

#### Scenario: Standing alone

- **WHEN** the scan result shows a card for a 特装版 copy
- **THEN** the card shows its 出版社, its シリーズ and 「特装版」

#### Scenario: Creators whole on a narrow screen

- **WHEN** a card with three creators, each with a reading, is shown 320 CSS
  pixels wide
- **THEN** every name and reading is shown whole, and no line starts with 「、」
