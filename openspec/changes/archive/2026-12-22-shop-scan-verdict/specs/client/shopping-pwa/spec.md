# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A scan's result leads with its verdict

Every lookup result (a scan, a typed ISBN or code, or a printed ISBN read) SHALL
open with one verdict band naming what the collection holds: 「所蔵済み」, the
listed copies' status
(「カゴの中」 first), 「追加待ち」, 「記録あり（リスト外）」,
「未登録」, 「未登録の号」 or 「データベースにありません」. Each verdict SHALL
have its own icon, and 所蔵済み, a listed status, カゴの中, 未登録 and the rest
SHALL differ in fill as well as hue. A result with no card SHALL show its title,
when known, before its ISBN or code, which SHALL be in regular weight.

#### Scenario: Owned

- **WHEN** the owner scans the ISBN of a 体現形 with a `shelved` copy
- **THEN** the result's first element is a band reading 「所蔵済み」 with its
  icon, followed by the title, then the ISBN in regular weight

#### Scenario: Wanted

- **WHEN** the owner scans the ISBN of a 体現形 with a `want` copy
- **THEN** the band reads 「買いたい」 with an icon unlike 所蔵済み's, and the
  copy's card follows it

#### Scenario: In the cart at the till

- **WHEN** a 体現形 has one copy `in cart` and one `want`, and the owner scans
  its ISBN
- **THEN** the band reads 「カゴの中」

#### Scenario: Untracked

- **WHEN** the owner scans an ISBN that no 体現形 or add has
- **THEN** the band reads 「未登録」, and the ISBN is the first line under it

#### Scenario: Told apart without colour

- **WHEN** the results for an owned, a wanted, an in-cart and an untracked
  volume are shown in turn
- **THEN** each band's icon differs from the other three, and the owned, wanted
  and untracked bands differ in background as well

### Requirement: An owned result says what is owned

An owned result SHALL show, after its ISBN, the statuses of the owned copies,
each named once, in the order of the status enum, with 「×N」 when N copies,
more than one, have it. It SHALL come from the lookup's copy statuses, so it
SHALL show offline as online.

#### Scenario: Two on the shelf, one in a box

- **WHEN** the owner scans the ISBN of a 体現形 with two `shelved` copies and
  one `boxed` copy
- **THEN** the result reads 「本棚 ×2 · 箱詰」 under its band

#### Scenario: Owned copies offline

- **WHEN** the same ISBN is typed with no network
- **THEN** the result reads the same, from the cached data

### Requirement: An add's status is a segmented control

The add's status choice, in a scan's result and in the add form, SHALL be one
segmented control of the three statuses an add may carry, with exactly one
pressed. 「追加」 SHALL be the only filled control in an untracked result.

#### Scenario: The choice and the add

- **WHEN** the result for an untracked ISBN is shown 320 px wide, in Japanese
  and then in English
- **THEN** the three statuses are on one row, each on one line, 「買いたい」 is
  pressed, and 「追加」 is the only control in the result with a background fill

### Requirement: The result follows the ISBN row

「文字で読む」 SHALL be drawn over the camera's picture, and the ISBN field's
caption SHALL be kept for assistive technology but not drawn, so that the ISBN
row follows the camera and the result follows the ISBN row. At a viewport 390 ×
844, a result for an owned volume, or for a volume with one listed copy, SHALL
end above the bottom of the viewport, its action included.

#### Scenario: A wanted volume's result in view

- **WHEN** the owner scans, at 390 × 844 with the camera shown, the ISBN of a
  体現形 with one `want` copy
- **THEN** the band, the card and its 「カゴに入れる」 are all inside the
  viewport, without scrolling

#### Scenario: Reading text

- **WHEN** the owner chooses 「文字で読む」
- **THEN** the camera and the control are hidden, and the text field is shown,
  as today

## MODIFIED Requirements

### Requirement: Buttons share one size; statuses are labels

Buttons that share a row SHALL have the same height, padding and corner radius,
across the app. Filter chips are excluded: they wrap so that long terms are not
cut off, so a chip can be taller than its neighbours. A copy's status shown on a
card SHALL read as text, with no border or background of its own, so that it
does not look like a button. A card SHALL NOT show the status `in cart` as text,
since its cart button says it; on the list, it SHALL NOT show `want` either. In
a scan's result, a card SHALL NOT show the status its verdict band names. 検索
shows every other status.

#### Scenario: A card's status and its cart button

- **WHEN** a scan's result shows a card for a `want` copy and a card for a
  `queued` copy of the same 体現形
- **THEN** the band reads 「買いたい」, the `want` card shows no status, the
  `queued` card's 「購入保留中」 has no border and no background, and each
  card's 「カゴに入れる」 is a button

#### Scenario: No status where every copy is wanted

- **WHEN** the used bookstore list shows a `want` copy and a `queued` copy
- **THEN** the `want` copy's card shows no status, and the `queued` copy's card
  shows 「購入保留中」

#### Scenario: In the cart, said once

- **WHEN** the owner puts a want-list copy in the cart
- **THEN** its card reads 「カゴの中 ✓」 on the button and nowhere else

#### Scenario: One height per row

- **WHEN** the header, the presets, the ISBN row of the scan view and a kept
  add's rows are shown
- **THEN** the buttons within each row all have the same height
