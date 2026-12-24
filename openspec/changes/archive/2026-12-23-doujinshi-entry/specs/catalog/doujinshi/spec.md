# Spec Delta: catalog/doujinshi

## ADDED Requirements

### Requirement: A 同人誌 is entered in one call

A function SHALL record a 同人誌 from a client operation id, a title, a
成人指定, an optional publication date, zero or more circles in order, an
optional event, a copy status and, for a `purchased` copy, a purchase date, in
one transaction. Each circle SHALL be either an existing サークル or a new one
given as a client key, a 優先名称, a 優先名称の読み and an optional romanized
name. A new circle whose client key an earlier call recorded SHALL link the
circle that call created, and SHALL create none; otherwise it SHALL be created
with its name as its 典拠形アクセス・ポイント, or the name and the lowest free
numeric qualifier (`(2)`, `(3)`, …) when another circle holds the name, and its
key recorded. With no circle given, the 同人誌 SHALL link the unknown stand-in.
The event SHALL be either an existing iteration or a held 即売会 and a 回次; an
iteration of that 即売会 with that 回次 SHALL be used when it exists and created
otherwise. The function SHALL NOT create a 即売会. The 同人誌's access point
SHALL be the base the access-point function returns for its title, first circle
and event, or that base with the lowest free numeric qualifier when another
同人誌 holds it. The function SHALL create one 個別資料 of the 同人誌 with the
given status, which SHALL be `pending`, `want`, `purchased` or `shelved`. A
`purchased` copy SHALL take the purchase date, at noon on that day in Japan time
(Asia/Tokyo), and SHALL be on no purchase line; a `purchased` entry with no
purchase date, and a purchase date for any other status, SHALL be refused. No
購入 SHALL be written. The function SHALL return the 同人誌's id and the copy's
id. A blank title, a 成人指定 outside the vocabulary, a missing 成人指定, a new
circle with a blank name or a reading the reading rules refuse, a client key
recorded for another name, a 回次 of zero or less, a stand-in named with another
circle, the same circle twice, or an argument the function does not know SHALL
refuse the call, naming the field, and nothing SHALL be written. A 同人誌
entered this way SHALL NOT be marked as having an unchecked 成人指定.

#### Scenario: An entry with an existing circle and a new iteration

- **WHEN** the function is called with title 「冬の本」, 成人指定 指定なし, the
  existing サークル 「ぱんだ亭」, event コミックマーケット 回次 109 (no such
  iteration yet), publication and purchase date 2026-12-30 and status
  `purchased`
- **THEN** the iteration コミックマーケット 109 exists, the 同人誌 has access
  point `ぱんだ亭. 冬の本 (コミックマーケット 109)`, 成人指定 指定なし and
  publication date 2026-12-30, it links 「ぱんだ亭」 at position 1, and it has
  one `purchased` 個別資料 whose purchase date is on 2026-12-30 in Japan time,
  whose id the function returns; no 購入 and no purchase line exist for it

#### Scenario: An announced book is pending

- **WHEN** the function is called with status `pending` and no publication date
- **THEN** the 同人誌 has no publication date, and its one 個別資料 is `pending`
  with no purchase date

#### Scenario: A purchased entry needs a purchase date

- **WHEN** the function is called with status `purchased` and no purchase date
- **THEN** the call is refused, naming the purchase date, and nothing is written

#### Scenario: A 既刊 bought at the event

- **WHEN** the function is called with status `purchased`, purchase date
  2026-12-30 and no publication date
- **THEN** the 同人誌 has no publication date, and its `purchased` 個別資料 has
  a purchase date on 2026-12-30 in Japan time

#### Scenario: A status outside the four is refused

- **WHEN** the function is called with status `in cart`
- **THEN** the call is refused, naming the status, and nothing is written

#### Scenario: An unheld 即売会 is refused

- **WHEN** the function is called with a 即売会 name that no 即売会 has
- **THEN** the call is refused, naming the event, and no 即売会 or iteration is
  written

#### Scenario: A new circle is created with the entry

- **WHEN** the function is called with a new circle named 「ねこ工房」 read
  「ネココウボウ」 with romanized name `Neko Koubou`, and no サークル is named
  「ねこ工房」
- **THEN** a サークル 「ねこ工房」 exists with that reading, romanized name and
  access point 「ねこ工房」, with no members, and the 同人誌 links it

#### Scenario: A new circle whose name is taken gets a qualifier

- **WHEN** a サークル with access point 「ねこ工房」 exists, and the function is
  called with a new circle named 「ねこ工房」
- **THEN** a second サークル is created with access point `ねこ工房 (2)`, and
  the 同人誌 links the new one

#### Scenario: A new circle named again by its key

- **WHEN** one call creates the new circle 「ねこ工房」 under client key K, and
  a second call, with another operation id, names a new
  circle 「ねこ工房」 under the same key K
- **THEN** one サークル 「ねこ工房」 exists, and both 同人誌 link it

#### Scenario: A 合同誌 keeps the circles' order

- **WHEN** the function is called with circles 「ぱんだ亭」 then 「ねこ工房」
- **THEN** the 同人誌 links 「ぱんだ亭」 at position 1 and 「ねこ工房」 at
  position 2, and its access point begins with 「ぱんだ亭」

#### Scenario: No circle links the unknown stand-in

- **WHEN** the function is called with no circle
- **THEN** the 同人誌 links only the unknown stand-in, and its access point
  begins with `[サークル不明]`

#### Scenario: The same base twice gets a qualifier

- **WHEN** a 同人誌 holds `ぱんだ亭. 冬の本 (コミックマーケット 109)`, and an
  entry is made with the same title, first circle and event
- **THEN** the new 同人誌's access point is
  `ぱんだ亭. 冬の本 (コミックマーケット 109) (2)`

#### Scenario: A missing 成人指定 is refused

- **WHEN** the function is called with no 成人指定
- **THEN** the call is refused, naming the 成人指定, and no 同人誌, サークル,
  iteration or 個別資料 is written

#### Scenario: A reading with no katakana is refused

- **WHEN** the function is called with a new circle whose reading is `neko`
- **THEN** the call is refused, naming the circle's reading, and nothing is
  written

#### Scenario: A stand-in with a real circle is refused

- **WHEN** the function is called naming the unlisted stand-in and 「ぱんだ亭」
- **THEN** the call is refused, and nothing is written

#### Scenario: An entered 同人誌 is not unchecked

- **WHEN** an entry is recorded with 成人指定 成人向け（性）
- **THEN** the 同人誌 is not marked as having an unchecked 成人指定

### Requirement: Repeating an entry is harmless

Recording a 同人誌 SHALL be idempotent by its client operation id: a second call
with the same id SHALL write nothing, a new circle or iteration included, and
SHALL return the 同人誌 and copy the first call made.

#### Scenario: Replayed after a lost response

- **WHEN** the same entry, with a new circle and the same operation id, is
  recorded twice
- **THEN** one 同人誌, one 個別資料 and one new サークル exist, and both calls
  return the same ids

### Requirement: A cover is attached to an entered 同人誌

The owner SHALL be able to attach a cover image to a 同人誌 named by its id or
by the operation id that entered it, as a PNG, JPEG or WebP object in the
同人誌 cover bucket. The first cover a 同人誌 gets SHALL be its main cover; a
later one SHALL NOT be. Attaching the same object to the same 同人誌 again SHALL
write nothing.

#### Scenario: The first cover is main

- **WHEN** a JPEG cover is attached to an entered 同人誌 that has no cover, by
  its entry's operation id
- **THEN** one `同人誌_書影` row links the object to that 同人誌 as main, with
  MIME type `image/jpeg`

#### Scenario: A second cover is not main

- **WHEN** a second cover is attached to a 同人誌 that has a main cover
- **THEN** the 同人誌 has two cover rows, and only the first is main

#### Scenario: Attached twice

- **WHEN** the same object is attached to the same 同人誌 twice
- **THEN** the 同人誌 has one cover row for it

#### Scenario: An unknown operation id is refused

- **WHEN** a cover is attached by an operation id no entry has
- **THEN** the call is refused, and nothing is written
