# client/shopping-pwa: delta

## ADDED Requirements

### Requirement: A JAN finds its 同人誌

A scanned or typed product JAN SHALL be looked up among the 同人誌: from the API
or the synced data when online, from the synced data when offline. The result
SHALL open with the verdict band a volume's result has. For a 同人誌 with that
JAN it SHALL show:

- a listed copy as its card, with 「カゴに入れる」;
- otherwise the 同人誌's title, サークル, cover when held (blurred when adult),
  and its owned copies' statuses.

It SHALL offer to take the JAN off that 同人誌, behind a confirmation. For a JAN
no 同人誌 has, the band SHALL read 「データベースにありません」, and the result
SHALL offer 「同人誌を登録」 and 「登録済みの同人誌に付ける」 (English "Give to
a registered doujinshi"). It SHALL NOT offer to add a volume: that search is by
ISBN.

#### Scenario: A wanted ガレット scanned

- **WHEN** a 同人誌 with the JAN `4580595041115` has a `want` copy, and the
  owner scans that code
- **THEN** the band reads 「買いたい」, and the copy's card follows it with
  「カゴに入れる」

#### Scenario: An owned ガレット checked offline

- **WHEN** a 同人誌 with the JAN `4580595041115` has a `shelved` copy, and the
  owner types that code with no network
- **THEN** the band reads 「所蔵済み」, followed by the 同人誌's title and
  サークル

#### Scenario: A JAN nothing has

- **WHEN** the owner scans `4580595041115` and no 同人誌 has it
- **THEN** the band reads 「データベースにありません」,
  with 「同人誌を登録」 and
  「登録済みの同人誌に付ける」, and no 「追加」

#### Scenario: A JAN taken off the wrong 同人誌

- **WHEN** the owner scans a JAN, chooses to take it off the 同人誌 shown, and
  confirms
- **THEN** scanning it again shows 「データベースにありません」

### Requirement: A 同人誌 is registered from its JAN

「同人誌を登録」 on a JAN's result SHALL open the entry form with the JAN filled
in and shown. Opened this way, the form's status SHALL start at `want` whatever
the date, and the owner MAY change it. The JAN SHALL be sent with the entry,
offline too, and until the server's data replaces it, scanning the JAN SHALL
find the new 同人誌 as waiting to be sent. The form opened from the market or
circle browsing SHALL take a JAN as an optional field.

#### Scenario: Registered from a scan, then bought

- **WHEN** the owner scans `4580595041115`, which nothing has, registers
  「ガレット No.40」 under ガレットワークス with the status left as it starts,
  and scans the code again after the sync
- **THEN** the result is that 同人誌's card, 「買いたい」, with 「カゴに入れる」

#### Scenario: Scanned again before it is sent

- **WHEN** the owner registers a 同人誌 with the JAN `4580595041115` with no
  network, and scans the code again
- **THEN** the result shows the new 同人誌 as waiting to be sent, and offers no
  second registration

### Requirement: A JAN is given to a registered 同人誌

「登録済みの同人誌に付ける」 SHALL let the owner find a 同人誌 by its title or
サークル, as 検索 does, and give it the scanned JAN after a confirmation naming
the 同人誌. A 同人誌 that already has a JAN SHALL be shown as having one, and
SHALL NOT be selectable. The write SHALL go through the offline write queue, and
a refusal SHALL be listed as needing attention.

#### Scenario: Given offline

- **WHEN** with no network the owner scans a JAN nothing has, picks the held
  同人誌 「ガレット No.40」 and confirms
- **THEN** scanning the JAN shows 「ガレット No.40」 at once, and once online
  the
  同人誌 has that JAN

#### Scenario: One that has a JAN

- **WHEN** the search finds a 同人誌 that has another JAN
- **THEN** it is shown with that JAN and cannot be chosen

### Requirement: JANs on the 会計 board

A product JAN scanned or typed through 「＋ スキャンして追加」 SHALL put the
同人誌's listed copy in the cart, when it has one not yet there. Otherwise it
SHALL add an uncatalogued line of kind `doujinshi` with the code filled in, and
its label the 同人誌's title when a 同人誌 has the JAN, blank when none has. A
further copy of a JAN already on the board or in the cart SHALL ask first, as an
ISBN does.

#### Scenario: A wanted one at the till

- **WHEN** a 同人誌 with the JAN `4580595041115` has a `want` copy, and the
  owner scans the code on the 会計 board
- **THEN** that copy is `in cart` and is a line of the board

#### Scenario: An unknown one at the till

- **WHEN** no 同人誌 has the JAN the owner scans on the 会計 board
- **THEN** the board gains an uncatalogued 同人誌 line with that code and a
  blank label, and says nothing about an invalid code

#### Scenario: An owned one bought again

- **WHEN** a 同人誌 with the scanned JAN has only a `shelved` copy
- **THEN** the board gains an uncatalogued 同人誌 line with that code, its label
  the 同人誌's title

## MODIFIED Requirements

### Requirement: Scan a barcode

The app SHALL read an ISBN, a magazine's 491 code or a product JAN from the
camera, accepting EAN-13 codes starting 978, 979, 45 or 49 (491 included) with a
valid check digit, and SHALL ignore codes starting 192. When a frame holds an
ISBN, its other codes SHALL be left out; when it holds a 491 code and no ISBN,
its product JANs SHALL be left out. A product JAN (45 or 49, but not 491) SHALL
be looked up as a 同人誌's (requirement "A JAN finds its 同人誌"). When only a
192 code is read, it SHALL show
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
clear button (×) that empties it, so a 979 ISBN, a magazine code or a product
JAN can be typed whole (#279). A typed 13-digit entry SHALL be read as typed, so
a 491 code or a product JAN SHALL be accepted there. There SHALL be no toggle
and no special reading of `9784` followed by a code.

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

#### Scenario: A JAN beside an ISBN

- **WHEN** one frame holds the ISBN `9784065460795` and the JAN `4580595041115`
- **THEN** the ISBN is looked up, and the JAN is not
