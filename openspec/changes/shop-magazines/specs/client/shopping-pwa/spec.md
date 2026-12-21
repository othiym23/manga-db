# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

### Requirement: Scan a barcode

The app SHALL read an ISBN or a magazine's 491 code from the camera, accepting
EAN-13 codes starting 978, 979 or 491 with a valid check digit, and SHALL ignore
codes starting 192. When a frame holds an ISBN, its other codes SHALL be left
out. When only a 192 code is read, it SHALL show
「上段のバーコードをスキャンしてください」. The ISBN or code SHALL also be
typeable. The result SHALL say whether the volume or issue is owned, on a list
(with its status), waiting to be added, or not tracked: from the API when
online, from the cached data when offline. For a volume not tracked, the app
SHALL offer to add it. For an owned volume or issue, it SHALL offer to put
another copy in the cart, behind a confirmation (requirement "An owned volume
can be put in the cart again"). A listed copy's result SHALL be its card, as the
lists show it, with 「カゴに入れる」 (#268): one card per listed copy of the
volume or issue. The result SHALL show its ISBN or code once: in the card, when
a card follows.

For a 491 code (spec catalog/magazines, "Lookup by magazine code"):

- each catalogued issue with that code SHALL be shown as a volume's result is;
- an issue of a known magazine that is not catalogued SHALL be shown as that
  magazine's 月号 and year, not in the database (with the year stated as read
  for a code made before 2026). When it can be created, it SHALL have
  「欲しい」, which creates it (spec catalog/magazines, "Acting on an
  uncatalogued issue creates it"), and 「カゴに入れる」, which puts it on the
  会計 board as a line of its own, created when the purchase is recorded (spec
  catalog/purchases, "Lines that give a magazine code"); otherwise (a magazine
  numbered by 通巻) it SHALL have no button;
- any other 491 code SHALL be shown as 「データベースにありません」 (English
  "Not in the database"), with no add: adds use NDL's ISBN search, which does
  not cover magazine issues.

When the code matches more than one issue, 「カゴに入れる」 on any of its
results SHALL put an uncatalogued line of kind `magazine` on the 会計 board,
with the code filled in and its label the issue that result named (requirement
"Magazine codes on the 会計 board"). This SHALL hold even when one of the
readings is an issue that could be created.

The camera SHALL be on only while the scan view is shown: leaving the scan view
SHALL release the camera at once, and opening the scan view again SHALL ask for
it again, which may show the system's permission prompt (#332; this replaces
#277's one request per launch). The ISBN field SHALL start as `9784` with the
caret after it, SHALL be back at `9784` after each lookup, and SHALL have a
clear button (×) that empties it, so a 979 ISBN or a magazine code can be typed
whole (#279). A typed 13-digit entry SHALL be read as typed, so a 491 code SHALL
be accepted there. There SHALL be no toggle and no special reading of `9784`
followed by a code.

#### Scenario: Wanted volume scanned online

- **WHEN** the owner scans the ISBN of a 体現形 with a `want` copy, online
- **THEN** the app reports it as on the want list

#### Scenario: Owned volume checked offline

- **WHEN** the owner types the ISBN of a 体現形 with a `shelved` copy, with no
  network
- **THEN** the app reports it as owned, from the cached data

#### Scenario: Price barcode

- **WHEN** only a code starting 192 is read
- **THEN** the app shows 「上段のバーコードをスキャンしてください」 and reports
  no volume

#### Scenario: Untracked volume

- **WHEN** the owner scans an ISBN that no 体現形 or add has
- **THEN** the app reports it as not tracked and offers to add it

#### Scenario: Wanted volume put in the cart from a scan

- **WHEN** the owner scans the ISBN of a 体現形 with a `want` copy and taps
  「カゴに入れる」 on the result
- **THEN** the copy is `in cart`, and the result and the list both show
  「カゴの中 ✓」

#### Scenario: Camera asked for once

- **WHEN** the owner opens the scan view, goes to another view, and opens the
  scan view again
- **THEN** the camera is asked for once for each opening of the scan view, and
  is released (its tracks have ended) as soon as the other view is shown

#### Scenario: One ISBN on a scan result

- **WHEN** the owner scans the ISBN of a 体現形 with a `want` copy
- **THEN** the result shows the ISBN once, in the copy's card

#### Scenario: ISBN field ready for the next ISBN

- **WHEN** the owner opens the scan view and types an ISBN after the `9784`
  already in the field
- **THEN** the result is shown, and the field reads `9784` again with the caret
  after it; the clear button empties it

#### Scenario: Owned volume scanned

- **WHEN** the owner scans the ISBN of a 体現形 with a `shelved` copy
- **THEN** the result reports it as owned, with 「カゴに入れる」, which asks for
  confirmation before anything goes on the board

#### Scenario: Owned magazine issue scanned

- **WHEN** the owner scans `4912137390465`, the code of コミック百合姫
  2026年4月号, which has a `purchased` copy
- **THEN** the result shows コミック百合姫 2026年4月号 as owned, with
  「カゴに入れる」, which asks for confirmation before anything goes on the
  board

#### Scenario: Wanted magazine issue scanned offline

- **WHEN** an issue has a `want` copy and the owner scans its 491 code with no
  network
- **THEN** the result is that copy's card, from the cached data, with
  「カゴに入れる」

#### Scenario: Issue of a known magazine, not catalogued

- **WHEN** the owner scans `4912186330177`, no 体現形 has it, and
  まんがタイムきららキャラット has the 雑誌コード `18633`
- **THEN** the result shows まんがタイムきららキャラット 2027年1月号 as not in
  the database, with 「欲しい」 and 「カゴに入れる」 and no add

#### Scenario: An uncatalogued issue put in the cart

- **WHEN** the owner taps 「カゴに入れる」 on the uncatalogued
  まんがタイムきららキャラット 2027年1月号
- **THEN** the 会計 board lists まんがタイムきららキャラット 2027年1月号, and
  nothing is written to the database until the purchase is recorded

#### Scenario: A shared code's issue put in the cart

- **WHEN** the owner scans `4910137390348`, the code of both コミック百合姫
  2014年3月号 and 2024年3月号, taps 「カゴに入れる」 on the 2014年3月号 result,
  and confirms
- **THEN** the 会計 board gains an uncatalogued line of kind `magazine` with the
  code `4910137390348` and the label コミック百合姫 2014年3月号, and no line for
  either issue

#### Scenario: Issue of a magazine numbered by 通巻

- **WHEN** the owner scans `4912029930175`, no 体現形 has it, and Kiss (`02993`)
  numbers its issues like `613号`
- **THEN** the result shows Kiss 2027年1月号 as not in the database, with no
  「欲しい」, no cart button and no add

#### Scenario: Unknown magazine code

- **WHEN** the owner scans a valid 491 code whose 雑誌コード is no magazine's
- **THEN** the result shows 「データベースにありません」, with no add and no
  cart button

#### Scenario: Price bar under a magazine code

- **WHEN** one frame holds a 491 code and a 192 code
- **THEN** the 491 code is looked up, and no hint is shown

#### Scenario: Magazine code typed after clearing the default

- **WHEN** the owner taps × to empty the field, types `4912137390465`, and
  submits
- **THEN** `4912137390465` is looked up as a magazine code

#### Scenario: A ムック scanned

- **WHEN** the owner scans the two-tier 978… barcode of a ムック
- **THEN** it is looked up as an ISBN, as any volume is

## ADDED Requirements

### Requirement: Magazine codes on the 会計 board

A 491 code scanned or typed on the 会計 board SHALL add a line for the issue
when the code places exactly one issue (spec catalog/purchases, "Lines that give
a magazine code"): a catalogued issue, whose copy `in cart` or listed is taken,
else a new copy created when the purchase is recorded; or an issue of a known
magazine that is not catalogued and can be created, created when the purchase is
recorded. Every other 491 code (an unknown magazine, a 増刊, a magazine numbered
by 通巻, or a code that matches more than one issue) SHALL add an uncatalogued
line of kind `magazine` with the code filled in, and its label prefilled with
the magazine and 月号 when the code names them. The board SHALL NOT ask which
issue a shared code is.

#### Scenario: A listed issue scanned at the till

- **WHEN** コミック百合姫 2026年5月号 has a `want` copy and the owner scans its
  code on the 会計 board
- **THEN** the board lists that copy, and recording the purchase makes it
  `purchased`

#### Scenario: An owned issue bought again

- **WHEN** the owner scans the code of an issue whose only copy is `shelved`
- **THEN** the board lists the issue, and recording the purchase creates a
  second copy, recorded as an ISBN line's second copy would be

#### Scenario: A shared code at the till

- **WHEN** the owner scans a code that two issues ten years apart share
- **THEN** the board adds an uncatalogued line of kind `magazine` with that
  code, its label the magazine and the 月号 the code reads as, and asks nothing

#### Scenario: Unknown magazine code at the till

- **WHEN** the owner scans a valid 491 code whose 雑誌コード is no magazine's
- **THEN** the board adds an uncatalogued line of kind `magazine` with that code
