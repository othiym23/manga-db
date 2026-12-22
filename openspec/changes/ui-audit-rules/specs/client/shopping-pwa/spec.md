# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

### Requirement: Cards show every value in full

Each card for a 体現形 copy SHALL show the 著作 title, 巻次, 版表示, 出版社,
シリーズ (as レーベル) and the ISBN when it has one; each card for a 同人誌 copy
SHALL show its title, サークル and event. Every value a card displays SHALL be
displayed in full, never truncated or elided at any screen width. The ISBN MAY
be hyphenated. When the 体現形 has a main 書影, the card SHALL show it small on
the left; when it has none, the card SHALL show Amazon's image in its place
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
