# catalog/doujinshi Specification

## Purpose

Defines the 同人誌 entity: its access-point key, its circles (stand-ins
included), the event it was sold at, its adult designation, the works it is a
fanwork of, and the read surface the owner uses to avoid buying a doujinshi
twice and to keep a wanted list. Background is in `docs/domain/doujinshi.md`.

## Requirements

### Requirement: A 同人誌 is identified by its access point

Every 同人誌 SHALL have a non-blank title and a non-blank
典拠形アクセス・ポイント that no other 同人誌 has. The access point its links
give (its base) SHALL be the first circle's 典拠形アクセス・ポイント, a full
stop and a space, and the title, followed by a space and the event in
parentheses (the 即売会's 優先名称, a space, and the 回次) when the 同人誌 is
linked to an event. A database function SHALL return the base for a given title,
first circle and event. A stored access point MAY add a numeric qualifier (a
space and `(2)`, `(3)`, …) to the base. A check SHALL list every 同人誌 whose
stored access point is neither its base nor its base with a numeric qualifier.

#### Scenario: The base names the first circle, the title and the event

- **WHEN** a 同人誌 titled 「夏の本」 links the サークル whose access point is
  「ぱんだ亭」 and the iteration コミックマーケット 107
- **THEN** the function returns `ぱんだ亭. 夏の本 (コミックマーケット 107)` for
  it

#### Scenario: A 同人誌 with no event has no qualifier

- **WHEN** a 同人誌 titled 「夏の本」 links 「ぱんだ亭」 and no event
- **THEN** the function returns `ぱんだ亭. 夏の本`

#### Scenario: A duplicate access point is refused

- **WHEN** a second 同人誌 is inserted with an access point another 同人誌
  already has
- **THEN** the insert fails with a unique violation

#### Scenario: A blank title is refused

- **WHEN** a 同人誌 is inserted with the title `'  '`
- **THEN** the insert fails with a check violation

#### Scenario: A swapped circle without a rebuilt key is listed

- **WHEN** a 同人誌's only circle link is replaced by another circle and its
  stored access point is not changed
- **THEN** the drift check lists that 同人誌 with its stored and expected access
  points

#### Scenario: A qualified access point is not drift

- **WHEN** a 同人誌's stored access point is its base followed by a space and
  `(2)`
- **THEN** the drift check does not list it

### Requirement: Every 同人誌 links at least one サークル

A 同人誌 SHALL link one or more サークル, each at most once and each with a
distinct position, so that a 合同誌 can name several circles. The circle with
the lowest position is the first circle. A transaction that leaves an existing
同人誌 without a circle link SHALL fail when it commits.

#### Scenario: A 合同誌 names two circles

- **WHEN** a 同人誌 links サークル A at position 1 and サークル B at position 2
- **THEN** both links exist, and its base access point begins with A's access
  point

#### Scenario: A 同人誌 inserted without a circle fails at commit

- **WHEN** a transaction inserts a 同人誌 and no circle link for it
- **THEN** the transaction fails at commit with a check violation

#### Scenario: Removing the last circle fails at commit

- **WHEN** a transaction deletes a 同人誌's only circle link and adds none
- **THEN** the transaction fails at commit with a check violation

#### Scenario: The same circle twice is refused

- **WHEN** a 同人誌 is linked to the same サークル a second time
- **THEN** the insert fails with a unique violation

### Requirement: Stand-in circles stand for a missing circle

The schema SHALL hold exactly two stand-in サークル, marked as such: **unknown**
(the owner has no copy yet to check) and **unlisted** (the work prints no
circle), each with a fixed, bracketed 優先名称 and 典拠形アクセス・ポイント. A
同人誌 linked to a stand-in SHALL link no other circle, checked when the
transaction commits. A stand-in SHALL have no members, and its 優先名称, reading
and access point SHALL NOT change. Neither stand-in, nor its marking, SHALL be
deletable. Each stand-in SHALL carry an English display name, `[unknown]` and
`[unlisted]`, apart from its stored Japanese name, which the access point uses.
Replacing a 同人誌's stand-in link with a real circle and updating its access
point in one transaction SHALL succeed.

#### Scenario: Both stand-ins exist after the migrations

- **WHEN** the migrations have been applied to an empty database
- **THEN** exactly two サークル are marked as stand-ins: `unknown`, named
  `[サークル不明]` with English display name `[unknown]`, and `unlisted`, named
  `[サークル名なし]` with English display name `[unlisted]`

#### Scenario: A stand-in with another circle fails at commit

- **WHEN** a transaction links a 同人誌 to the unknown stand-in and to a real
  サークル
- **THEN** the transaction fails at commit with a check violation

#### Scenario: A stand-in cannot have members

- **WHEN** a 個人 is added as a member of the unlisted stand-in
- **THEN** the insert fails with a check violation

#### Scenario: A stand-in cannot be renamed

- **WHEN** the unknown stand-in's 優先名称 is updated
- **THEN** the update fails with a check violation

#### Scenario: A stand-in cannot be deleted

- **WHEN** the unknown stand-in サークル is deleted
- **THEN** the delete fails with a foreign key violation

#### Scenario: Swapping unknown for the real circle succeeds

- **WHEN** one transaction deletes a 同人誌's unknown link, links a
  real サークル
  and sets the access point to the base the function returns
- **THEN** the transaction commits, and the drift check does not list the
  同人誌

### Requirement: A 同人誌 links at most one event iteration

The schema SHALL record each 即売会 under a unique, non-blank 優先名称, with
コミックマーケット and コミティア present after the migrations. It SHALL record
each numbered iteration of a 即売会 at most once, with a 回次 greater than zero.
A iteration MAY have one schedule, giving its 開催地 and its first and last
days, with the last day no earlier than the first. Its 開催年 SHALL be the year
of the first day. A 同人誌 SHALL link at most one iteration. A 同人誌 not sold
at an event SHALL have no event link, with no column standing for the missing
link.

#### Scenario: The seeded events exist

- **WHEN** the migrations have been applied to an empty database
- **THEN** 即売会 rows named コミックマーケット and コミティア exist

#### Scenario: An iteration is recorded once

- **WHEN** a second iteration of コミックマーケット with 回次 107 is inserted
- **THEN** the insert fails with a unique violation

#### Scenario: A zero 回次 is refused

- **WHEN** an iteration with 回次 0 is inserted
- **THEN** the insert fails with a check violation

#### Scenario: 開催年 comes from the first day

- **WHEN** an iteration's schedule runs from 2026-12-30 to 2026-12-31
- **THEN** its 開催年 is 2026

#### Scenario: A schedule ending before it starts is refused

- **WHEN** a schedule with first day 2026-12-31 and last day 2026-12-30 is
  inserted
- **THEN** the insert fails with a check violation

#### Scenario: A second event for one 同人誌 is refused

- **WHEN** a 同人誌 already linked to an iteration is linked to another
- **THEN** the insert fails with a unique violation

### Requirement: Every 同人誌 has an adult designation

Every 同人誌 SHALL have exactly one 成人指定, taken from a vocabulary whose
entries each carry a JPRO B0610 code and an informal name. The vocabulary SHALL
hold these four entries after the migrations:

| 成人指定         | JPRO code | Informal name |
| ---------------- | --------- | ------------- |
| 指定なし         | 00        | All ages      |
| 指定なし（R-15） | 00        | R-15          |
| 成人向け（性）   | 03        | R-18          |
| 成人向け（暴力） | 04        | R-18G         |

A 成人指定 SHALL NOT default: an insert that omits it SHALL fail. A 同人誌's
designation MAY be marked as unchecked (defaulted, not yet checked by the
owner). An update that sets the 同人誌's 成人指定, to a new value or the same
one, SHALL clear the mark, and deleting the mark SHALL clear it too. Background
is in `docs/domain/doujinshi.md`, "Adult designation"; the bulk update that
relies on the mark is #212.

#### Scenario: The four designations are seeded

- **WHEN** the migrations have been applied to an empty database
- **THEN** the vocabulary holds exactly the four entries above, with their codes
  and informal names

#### Scenario: All ages and R-15 share a code but stay distinct

- **WHEN** one 同人誌 is 指定なし and another is 指定なし（R-15）
- **THEN** both designations have JPRO code `00`, and filtering on informal name
  `R-15` returns only the second

#### Scenario: A value outside the vocabulary is refused

- **WHEN** a 同人誌 is inserted with 成人指定 `R-18`
- **THEN** the insert fails with a foreign key violation

#### Scenario: An omitted designation is refused

- **WHEN** a 同人誌 is inserted without a 成人指定
- **THEN** the insert fails with a not-null violation

#### Scenario: Setting the designation clears the unchecked mark

- **WHEN** a 同人誌 marked unchecked with 成人指定 成人向け（性） is updated to
  指定なし
- **THEN** it is no longer marked unchecked

#### Scenario: Confirming the same designation clears the mark

- **WHEN** a 同人誌 marked unchecked with 成人指定 成人向け（性） is updated
  with
  成人指定 set to 成人向け（性） again
- **THEN** it is no longer marked unchecked, and its 成人指定 is unchanged

#### Scenario: Other updates keep the mark

- **WHEN** a 同人誌 marked unchecked has its notes updated
- **THEN** it is still marked unchecked

### Requirement: A 同人誌 may be a fanwork of several works

A 同人誌 SHALL be linkable to any number of 著作 it is a fanwork of, each at
most once. A 同人誌 with no such link SHALL have no column standing for it.

#### Scenario: A crossover links two works

- **WHEN** a 同人誌 is linked to two different 著作
- **THEN** both links exist

#### Scenario: The same work twice is refused

- **WHEN** a 同人誌 is linked to the same 著作 a second time
- **THEN** the insert fails with a unique violation

### Requirement: The owner can look up a doujinshi and see whether it is owned

A lookup SHALL take a query and return each 同人誌 whose title, or a linked
circle's 優先名称, reading or romanized name, contains the query. Both sides
SHALL be compared after NFKC normalization and case folding. Stand-in circles'
names SHALL NOT match. Each result SHALL give the title, the access point, the
circles in link order, the event, the 成人指定, its informal name and whether it
is unchecked, whether the 同人誌 is owned (any copy in an owned status), and its
copies' ids and statuses. A blank query SHALL return no rows. A list of
every 同人誌 with the same columns SHALL be readable too.

#### Scenario: A half-width query finds a full-width title

- **WHEN** a 同人誌 is titled 「ＮＥＷ ＧＡＭＥ本」 and the query is `new game`
- **THEN** the lookup returns that 同人誌

#### Scenario: A circle's romanized name finds its books

- **WHEN** a 同人誌 links a サークル whose romanized name is `Panda-tei`, and
  the query is `PANDA`
- **THEN** the lookup returns that 同人誌 with the circle's 優先名称

#### Scenario: An owned copy shows as owned

- **WHEN** a 同人誌 has one `shelved` 個別資料
- **THEN** its lookup row shows it as owned, with that copy's id and status

#### Scenario: A wanted copy is not owned

- **WHEN** a 同人誌's only 個別資料 has status `want`
- **THEN** its lookup row shows it as not owned, with status `want`

#### Scenario: A stand-in's name does not match

- **WHEN** two 同人誌 link the unknown stand-in, and the query is part of its
  優先名称
- **THEN** the lookup returns neither, unless its title contains the query

#### Scenario: A blank query returns nothing

- **WHEN** the query is `'  '`
- **THEN** the lookup returns no rows

### Requirement: Wanted doujinshi have their own list

A wanted list SHALL return one row per 同人誌 個別資料 whose status is one of
those `purchase_list` lists, with the copy's id, status and notes and the
同人誌's title, circles, event, 成人指定 and informal name. `purchase_list`
SHALL NOT list 同人誌 copies.

#### Scenario: A wanted doujinshi is on its own list

- **WHEN** a 同人誌 has a 個別資料 with status `want`
- **THEN** the wanted list returns that copy, and `purchase_list` does not

#### Scenario: An owned doujinshi is not on the list

- **WHEN** a 同人誌's only 個別資料 has status `shelved`
- **THEN** the wanted list does not return it

#### Scenario: The two lists use the same statuses

- **WHEN** the schema checks run
- **THEN** the set of statuses the wanted list includes equals the set
  `purchase_list` includes

### Requirement: Circle placements at an event

Cut line A1 (proposal item 5): taken only if the core passes Gate 4 by about
2026-12-17; otherwise this requirement is removed before archive. The schema
SHALL record where a サークル has its table at an iteration: its 参加日 (a date)
and its non-blank 配置場所, at most once per circle, iteration and 参加日.

#### Scenario: A placement is recorded

- **WHEN** サークル 「ぱんだ亭」 is placed at コミックマーケット 109 on
  2026-12-30 at `め-01a`
- **THEN** the placement exists, and listing the iteration's placements ordered
  by
  参加日 and 配置場所 returns it

#### Scenario: A blank 配置場所 is refused

- **WHEN** a placement is inserted with 配置場所 `''`
- **THEN** the insert fails with a check violation

#### Scenario: A duplicate placement is refused

- **WHEN** the same circle is placed twice at one iteration on the same 参加日
- **THEN** the insert fails with a unique violation

### Requirement: A 同人誌 credits the people who made it

A 同人誌 SHALL be linkable to any number of 個人 who made it, each at most once
and each at a distinct position above zero, with an optional name as credited
(background in ADR-001 §7; ADR-009 §1 for why a printed name belongs on the
printing). A 同人誌 with no such link SHALL have no column standing for it. A
credited 個人 SHALL NOT need to be a member of the
同人誌's circles. A 個人 credited on a 同人誌 SHALL NOT be deletable.

#### Scenario: Two credits in order

- **WHEN** a 同人誌 credits 個人 A at position 1 and 個人 B at position 2
- **THEN** both credits exist, and listing them by position gives A then B

#### Scenario: The same person twice is refused

- **WHEN** a 同人誌 credits the same 個人 a second time
- **THEN** the insert fails with a unique violation

#### Scenario: A shared position is refused

- **WHEN** a 同人誌 credits two 個人 at position 1
- **THEN** the second insert fails with a unique violation

#### Scenario: A credited person outside the circle

- **WHEN** a 同人誌 credits a 個人 who is a member of none of its サークル
- **THEN** the credit is accepted

#### Scenario: A credited person cannot be deleted

- **WHEN** a 個人 credited on a 同人誌 is deleted
- **THEN** the delete fails with a foreign key violation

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

### Requirement: A 同人誌 copy's purchase status is undone in one call

A function SHALL take a 個別資料 id and set that copy from `purchased` to `want`
with no purchase date, in one call. It SHALL refuse, writing nothing:

- a copy that is not a 同人誌's, or does not exist;
- a copy that is a line of a 購入;
- a copy in any status but `purchased` or `want`, naming its status.

A copy already `want` with no purchase date SHALL be answered as a repeat,
writing nothing, so a resent call does no harm.

#### Scenario: A purchased 同人誌 copy is put back

- **WHEN** the function is called for a `purchased` 同人誌 copy with a purchase
  date and on no 購入
- **THEN** the copy is `want` with no purchase date, and the answer says it was
  not a repeat

#### Scenario: A repeat changes nothing

- **WHEN** the function is called twice for the same copy
- **THEN** the second call succeeds, says it was a repeat, and leaves the copy's
  modified time as the first call set it

#### Scenario: Refused for a copy on a 購入

- **WHEN** the function is called for a `purchased` 同人誌 copy that is a line
  of a 購入
- **THEN** the call is refused, and the copy and the 購入 are unchanged

#### Scenario: Refused for a copy changed elsewhere

- **WHEN** the function is called for a 同人誌 copy that is `shelved`
- **THEN** the call is refused naming `shelved`, and the copy is unchanged

#### Scenario: Refused for a book copy

- **WHEN** the function is called for a `purchased` copy of a 体現形
- **THEN** the call is refused, and the copy is unchanged
