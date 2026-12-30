# catalog/duplicate-copies: changes from delete-duplicate-copies

## ADDED Requirements

### Requirement: The database decides whether two copies are duplicates

For a 個別資料 of a 体現形, a check SHALL return every other copy that records
the same volume, with what differs between the two. It SHALL write nothing. Two
copies record the same volume when:

- they are copies of one 体現形; or
- their 体現形 have the same キャリア種別 and 版表示, and belong to 巻 with the
  same edition type and the same 巻次 read as a number, in the same language, of
  the same 著作; or
- they agree in all of that except that their 著作 are two whose titles are
  equal once character width, case, spaces and punctuation are ignored, that no
  relationship links, and their 体現形 have the same 出版社.

Within one 著作, two different ISBNs or two different 出版社 SHALL be returned
as differences the owner has to settle. Between two 著作, two different ISBNs
SHALL mean that the copies are not duplicates. Two different 書籍JANコード SHALL
always mean that. A copy of a 同人誌 SHALL have no duplicates.

#### Scenario: Two copies of one 体現形

- **WHEN** a 体現形 has a `want` copy and a `queued` copy, and the first is
  checked
- **THEN** the second is returned, with no difference to settle

#### Scenario: One volume with an ISBN and one without

- **WHEN** a 著作's 巻 4 has two 通常版 体現形 of one 出版社, one with an ISBN
  and one without, each with a `want` copy, and either copy is checked
- **THEN** the other is returned, with no difference to settle

#### Scenario: Two ISBNs in one 著作

- **WHEN** a 著作's 巻 4 has two 通常版 体現形 with different ISBNs, each with a
  `want` copy, and one copy is checked
- **THEN** the other is returned, with the two ISBNs as a difference to settle

#### Scenario: One title under two 著作

- **WHEN** 著作 「SPY×FAMILY」 and 「ＳＰＹ × ＦＡＭＩＬＹ」 each have a 巻 3,
  通常版, of one 出版社, only one with an ISBN, and a copy of one is checked
- **THEN** the copy of the other is returned, marked as under another 著作

#### Scenario: Two ISBNs under two 著作

- **WHEN** two 著作 with equal titles each have a 巻 3 of one 出版社, with
  different ISBNs, and a copy of one is checked
- **THEN** the copy of the other is not returned

#### Scenario: Related 著作 are not duplicates

- **WHEN** a manga 著作 and a novel 著作 with equal titles are linked by
  a 小説化
  relationship, and a copy of one's 巻 1 is checked
- **THEN** no copy of the other is returned

#### Scenario: A special edition is not a duplicate

- **WHEN** a 著作's 巻 8 has a 通常版 and a 特装版 体現形, each with a `want`
  copy, and one copy is checked
- **THEN** the other is not returned

### Requirement: Only an unbought copy is deleted as a duplicate

Deleting a duplicate SHALL name the copy to delete and the copy to keep, and
SHALL check again, in the same transaction, that they record the same volume. It
SHALL be refused, and SHALL write nothing, when:

- the two don't record the same volume;
- the copy to delete is in any status but `pending`, `research`, `queued`,
  `want` or `out of print`, or has a purchase line;
- a difference to settle is not settled by the call;
- either copy's status, or either volume's ISBN, is not what the call says the
  owner saw.

The copy to keep SHALL be allowed any status, and SHALL keep its status, its
purchase and its origin.

#### Scenario: A listed copy of a bought volume

- **WHEN** a `want` copy is deleted as a duplicate of a `purchased` copy that is
  on a 購入
- **THEN** the `want` copy is gone, and the other is still `purchased` with the
  same purchase line and price

#### Scenario: A bought copy is refused

- **WHEN** a `purchased` copy is named as the copy to delete
- **THEN** the call is refused, and both copies are unchanged

#### Scenario: A copy in the cart is refused

- **WHEN** an `in cart` copy is named as the copy to delete
- **THEN** the call is refused, and both copies are unchanged

#### Scenario: Copies of two volumes are refused

- **WHEN** a `want` copy of 巻 3 is named as a duplicate of a copy of 巻 4
- **THEN** the call is refused, and both copies are unchanged

#### Scenario: Two ISBNs without a choice are refused

- **WHEN** the two volumes have different ISBNs, and the call doesn't say which
  is right
- **THEN** the call is refused, and both copies are unchanged

#### Scenario: A copy that changed since the check

- **WHEN** the owner saw both copies as `want`, and the one to delete is
  `queued` by the time the call arrives
- **THEN** the call is refused, and both copies are unchanged

### Requirement: What the deleted copy held is kept

When a duplicate is deleted, in the same transaction:

- the kept copy's volume SHALL take the deleted copy's volume's ISBN when it has
  none, or the ISBN and the 出版社 the owner chose where they differed, unless
  another copy still uses the deleted copy's volume;
- the kept copy's volume SHALL take the other's covers, シリーズ, release date,
  printed 出版者 and links, each only where it has none, on the same condition;
- the deleted copy's note SHALL be added after the kept copy's note, unless it
  is empty or the same;
- each shop add settled as the deleted copy SHALL be settled as the kept copy;
- every ISBN either volume had SHALL be recorded as seen.

#### Scenario: The ISBN moves to the volume that stays

- **WHEN** a copy whose 体現形 has an ISBN is deleted as a duplicate of a copy
  whose 体現形 has none
- **THEN** the kept copy's 体現形 has that ISBN, and looking the ISBN up finds
  the kept copy

#### Scenario: The owner's ISBN stands

- **WHEN** the two volumes have different ISBNs, and the owner chooses the
  deleted copy's
- **THEN** the kept copy's 体現形 has the chosen ISBN, and both ISBNs are
  recorded as seen

#### Scenario: Both notes are kept

- **WHEN** the deleted copy's note is 「帯付き」 and the kept copy's is
  「神保町で探す」
- **THEN** the kept copy's note holds both, its own first

#### Scenario: A cover moves

- **WHEN** only the deleted copy's 体現形 has a main cover
- **THEN** the kept copy's 体現形 has that cover as its main cover

#### Scenario: A barcode add stays settled

- **WHEN** the deleted copy was made by a shop add
- **THEN** the add is still `added`, and names the kept copy

### Requirement: A volume left unused goes with its duplicate

After the copy, its origin SHALL be deleted, and then its 体現形, 巻, 表現形 and
著作, each with its origin and bookkeeping rows, only when it is not the kept
copy's and nothing else refers to it. A row that something else refers to SHALL
stay. The deletion SHALL NOT be undone by a later discovery run or Airtable
load.

#### Scenario: A 著作 made by a barcode add goes

- **WHEN** a shop add made a 著作 with one volume, and its copy is deleted as a
  duplicate of a copy under another 著作
- **THEN** that 著作, its 表現形, 巻 and 体現形 are gone

#### Scenario: A volume with another copy stays

- **WHEN** the deleted copy's 体現形 has a third copy
- **THEN** that 体現形 stays, with its ISBN and its other copy

#### Scenario: A 著作 with other volumes stays

- **WHEN** the deleted copy's 著作 has another volume
- **THEN** the 著作 and its other volume are unchanged

#### Scenario: Discovery doesn't bring it back

- **WHEN** a discovery run finds an NDL record with an ISBN that a deleted
  duplicate had
- **THEN** nothing is created for it

#### Scenario: The Airtable load doesn't bring it back

- **WHEN** a copy loaded from Airtable is deleted as a duplicate, and the
  loaders run again
- **THEN** the copy is not recreated, and the report lists it as deleted

### Requirement: A deleted duplicate is recorded

Each deletion SHALL be recorded under the client's operation id, with the time,
the kept copy, and the values of the copy and of each volume row that was
deleted. Repeating a call with the same operation id SHALL write nothing and
SHALL succeed. A record SHALL NOT be changed or deleted through the API.

#### Scenario: What was deleted can be read

- **WHEN** a `queued` copy with a note is deleted as a duplicate
- **THEN** the record gives its status, note, title, 巻次 and ISBN, and names
  the kept copy

#### Scenario: A replayed deletion

- **WHEN** the same deletion is sent twice with one operation id
- **THEN** both calls succeed, and one deletion is recorded
