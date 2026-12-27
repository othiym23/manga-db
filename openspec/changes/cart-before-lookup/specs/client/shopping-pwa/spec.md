# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: An ISBN with no copy can be put in the cart

A lookup result for an ISBN that has no copy SHALL offer 「カゴに入れる」,
whether the ISBN is not tracked, waiting to be added, or recorded with no copy
(owner, 2026-12-27: "I should be able to add a scanned ISBN to the shopping cart
before the worker has looked it up"). Tapping it SHALL put the ISBN on the 会計
board as an ISBN-only line, asking nothing, online and offline, and SHALL write
nothing to the database until the purchase is recorded. The result SHALL stay on
show with 「カゴの中 ✓」 as pressed, and SHALL NOT offer 「追加」 while the ISBN
is in the cart. Tapping 「カゴの中 ✓」 SHALL take the ISBN's newest line off the
board. An untracked result SHALL still offer 「追加」 while the ISBN is not in
the cart.

#### Scenario: An untracked ISBN put in the cart

- **WHEN** the owner scans an ISBN that no 体現形 or add has, and taps
  「カゴに入れる」
- **THEN** the result stays on show with 「カゴの中 ✓」 and no 「追加」,
  the 会計
  board has one ISBN-only line for it, and no add is queued

#### Scenario: An ISBN waiting for the worker put in the cart

- **WHEN** the owner taps 「追加」 on an untracked ISBN, and taps
  「カゴに入れる」 on the 「追加待ち」 result before the worker has processed
  the add
- **THEN** the board has one ISBN-only line for it, and the add is still
  `queued`

#### Scenario: A recorded volume with no copy put in the cart

- **WHEN** the owner scans the ISBN of a 体現形 that has no copy, and taps
  「カゴに入れる」
- **THEN** the board has one ISBN-only line for it, with its title

#### Scenario: Put in the cart offline and bought

- **WHEN** the owner, offline, puts an untracked ISBN in the cart from its
  result, records the purchase, and later has a network
- **THEN** the server has one purchase with one line, linked to a `queued` add
  with that ISBN

#### Scenario: Taken out again

- **WHEN** the owner taps 「カゴの中 ✓」 on the result of an untracked ISBN with
  one line on the board
- **THEN** the board has no line for it, the result reads 「未登録」 again with
  「カゴに入れる」 and 「追加」, and nothing is queued

### Requirement: An ISBN-only line gives way to its copy

When refreshed data holds a listed copy, not `in cart`, of an ISBN with an
ISBN-only line on the 会計 board, that copy SHALL be put in the cart, as
「カゴに入れる」 does, and SHALL take the line's place on the board, keeping its
position and the price and discount typed on it. Each line SHALL take at most
one copy, and a line for which no copy is left SHALL stay as it is. A line SHALL
NOT be replaced while its purchase is being recorded.

#### Scenario: The worker answers before checkout

- **WHEN** an ISBN waiting for the worker is on the board between two other
  lines with a price of 770, the worker adds it as a `want` copy, and the app
  syncs
- **THEN** the board lists that copy with its title, between the same two lines
  and at 770, there is no ISBN-only line for it, and the copy's status is
  `in cart`

#### Scenario: Offered once on the shopping list

- **WHEN** the same copy is shown on the shopping list after that sync
- **THEN** its card shows 「カゴの中 ✓」

#### Scenario: Bought once

- **WHEN** the owner then records the purchase
- **THEN** the volume has one copy, `purchased`, and the purchase has one line
  for it

#### Scenario: Two lines, one copy

- **WHEN** the board has two ISBN-only lines of one ISBN, and a sync brings one
  `want` copy of it
- **THEN** one line becomes the copy's, and the other stays an ISBN-only line

## MODIFIED Requirements

### Requirement: An owned volume can be put in the cart again

A lookup result for a volume the owner already has SHALL offer 「カゴに入れる」
(owner, 2026-12-18, after Gate 2). Tapping it SHALL ask for confirmation, saying
that the volume is already owned and asking whether to put another copy in the
cart, in one dialog, which SHALL also say how many of the ISBN are already in
this purchase when there are any. Only on confirmation SHALL the volume go on
the
会計 board as an ISBN-only line, working offline, and the board SHALL be shown;
cancelling SHALL change nothing. A volume that is not owned SHALL NOT ask this.
The line SHALL be recorded like any ISBN-only line, so its copy is a `duplicate`
(spec catalog/purchases).

#### Scenario: Cart an owned volume from the lookup, confirmed

- **WHEN** the lookup shows an owned volume, and the owner taps 「カゴに入れる」
  and confirms 「この巻はすでに持っています。もう一冊カゴに入れますか？」
- **THEN** the 会計 board is shown with an ISBN-only line for that volume,
  marked
  「複本」, and recording the purchase makes a new copy `duplicate`, with the
  owned copy unchanged

#### Scenario: Cart an owned volume from the lookup, cancelled

- **WHEN** the lookup shows an owned volume, and the owner taps 「カゴに入れる」
  and cancels the confirmation
- **THEN** the board has no new line, the lookup result is as it was, and
  nothing is queued

#### Scenario: One dialog when the volume is already in this purchase

- **WHEN** the volume is already on the board as an ISBN-only line, and the
  owner taps 「カゴに入れる」 on its lookup and confirms
- **THEN** the owner was asked once, and the board has two lines of it

### Requirement: A scan's result leads with its verdict

Every lookup result (a scan, a typed ISBN or code, or a printed ISBN read) SHALL
open with one verdict band naming what the collection holds: 「所蔵済み」, the
listed copies' status
(「カゴの中」 first), 「追加待ち」, 「記録あり（リスト外）」,
「未登録」, 「未登録の号」 or 「データベースにありません」. A result with no
copy whose ISBN has an ISBN-only line on the 会計 board SHALL read 「カゴの中」.
Each verdict SHALL have its own icon, and 所蔵済み, a listed
status, カゴの中, 未登録 and the rest SHALL differ in fill as well as hue. A
result with no card SHALL show its title, when known, before its ISBN or code,
which SHALL be in regular weight.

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

- **WHEN** the owner scans an ISBN that no 体現形 or add has and that isn't on
  the
  会計 board
- **THEN** the band reads 「未登録」, and the ISBN is the first line under it

#### Scenario: Told apart without colour

- **WHEN** the results for an owned, a wanted, an in-cart and an untracked
  volume are shown in turn
- **THEN** each band's icon differs from the other three, and the owned, wanted
  and untracked bands differ in background as well

#### Scenario: In the cart before it is looked up

- **WHEN** an ISBN that no 体現形 has is on the 会計 board as an ISBN-only line,
  and the owner scans it
- **THEN** the band reads 「カゴの中」, not 「未登録」
